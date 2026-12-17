import hashlib
import logging
import uuid

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.core import Document, Shipment, User
from app.repositories.core import DocumentRepository, ShipmentRepository
from app.schemas.core import ActionMessage, DocumentOut
from app.services.audit import log_audit
from app.services.malware import scan_upload
from app.services.rules import (
    ALLOWED_EXT,
    DOC_KINDS,
    MAX_DOC_BYTES,
    MAX_DOCS_PER_SHIPMENT,
    clean_filename,
    now_iso,
    sniff_magic_bytes,
)
from app.services.storage import StorageBackend


def _require_document_access(sh: Shipment, actor: User | None, *, write: bool = False) -> None:
    if actor and actor.role == "driver":
        if write and not sh.truck:
            raise AppError("forbidden", "This shipment is not assigned to the authenticated driver.", 403)
        if not sh.truck or not sh.truck.driver or sh.truck.driver.user_id != actor.id:
            raise AppError("forbidden", "This shipment is not assigned to the authenticated driver.", 403)


def serialize_document(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=str(doc.id),
        ref=doc.ref,
        kind=doc.kind,
        name=doc.name,
        size=doc.size,
        mime=doc.mime,
        sha256=doc.sha256,
        added=doc.added,
    )


def list_documents(db: Session, ref: str, actor: User | None = None) -> list[DocumentOut]:
    sh = ShipmentRepository(db).get_by_ref(ref)
    if not sh:
        raise AppError("not_found", f"Shipment {ref} not found.", 404)
    _require_document_access(sh, actor)
    return [serialize_document(d) for d in DocumentRepository(db).list_by_ref(ref)]


def upload_document(
    db: Session,
    storage: StorageBackend,
    ref: str,
    kind: str,
    filename: str,
    content: bytes,
    actor: User | None,
) -> DocumentOut:
    if actor and actor.role not in {"admin", "ops", "driver"}:
        raise AppError("forbidden", "Insufficient permissions to upload documents.", 403)
    sh = ShipmentRepository(db).get_by_ref(ref)
    if not sh:
        raise AppError("not_found", f"Shipment {ref} not found.", 404)
    _require_document_access(sh, actor, write=True)
    if kind not in DOC_KINDS:
        raise AppError("invalid_doc_kind", "Choose a document type.", 422)

    clean_name = clean_filename(filename)
    ext = clean_name.rsplit(".", 1)[-1].lower() if "." in clean_name else ""
    if ext not in ALLOWED_EXT:
        raise AppError(
            "invalid_file_type",
            "This file type is not allowed. Use PDF, PNG, JPG, WEBP, TXT, CSV, XLSX or DOCX.",
            422,
        )
    if len(content) == 0:
        raise AppError("empty_file", "The file is empty.", 422)
    if len(content) > MAX_DOC_BYTES:
        raise AppError("file_too_large", "The file is larger than 10 MB.", 422)

    doc_repo = DocumentRepository(db)
    existing = doc_repo.list_by_ref(ref)
    if len(existing) >= MAX_DOCS_PER_SHIPMENT:
        raise AppError(
            "doc_limit_reached",
            f"This shipment already has {MAX_DOCS_PER_SHIPMENT} documents.",
            422,
        )

    digest = hashlib.sha256(content).hexdigest()
    if any(
        (d.sha256 == digest and d.kind == kind)
        or (d.name == clean_name and d.size == len(content) and d.kind == kind)
        for d in existing
    ):
        raise AppError("duplicate_document", f"This file is already attached as {kind}.", 409)

    if not sniff_magic_bytes(content[:1024], ext):
        raise AppError(
            "content_mismatch",
            f"The file contents do not match a .{ext} file, so it was rejected.",
            422,
        )

    scan_upload(content)

    doc_id = uuid.uuid4()
    storage_key = f"{ref}/{doc_id}_{clean_name}"
    storage_path = storage.save(storage_key, content)

    doc = Document(
        id=doc_id,
        shipment_id=sh.id,
        ref=ref,
        kind=kind,
        name=clean_name,
        size=len(content),
        mime=ALLOWED_EXT[ext],
        sha256=digest,
        storage_path=storage_path,
        uploaded_by=actor.id if actor else None,
        added=now_iso(),
    )
    doc_repo.create(doc)
    sh.history = [{"t": now_iso(), "e": f"Document added: {kind} ({clean_name})"}] + list(
        sh.history or []
    )
    log_audit(
        db,
        actor,
        "document.upload",
        "document",
        str(doc.id),
        None,
        {"ref": ref, "kind": kind, "name": clean_name, "sha256": digest},
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        # Best-effort compensation keeps an object that has no database record from accumulating.
        storage.delete(storage_path)
        raise
    db.refresh(doc)
    return serialize_document(doc)


def get_document_download(
    db: Session, storage: StorageBackend, doc_id: str, actor: User | None = None
) -> tuple[Document, bytes]:
    doc = DocumentRepository(db).get_by_id(doc_id)
    if not doc:
        raise AppError("not_found", "Document not found.", 404)
    sh = ShipmentRepository(db).get_by_ref(doc.ref)
    if sh:
        _require_document_access(sh, actor)
    elif actor is not None and actor.role == "driver":
        raise AppError("forbidden", "This document is not available to the authenticated driver.", 403)
    return doc, storage.read(doc.storage_path)


def delete_document(
    db: Session, storage: StorageBackend, doc_id: str, actor: User | None
) -> ActionMessage:
    doc_repo = DocumentRepository(db)
    doc = doc_repo.get_by_id(doc_id)
    if not doc:
        raise AppError("not_found", "Document not found.", 404)
    sh = ShipmentRepository(db).get_by_ref(doc.ref)
    if sh:
        sh.history = [
            {"t": now_iso(), "e": f"Document removed: {doc.kind} ({doc.name})"}
        ] + list(sh.history or [])
    storage_path = doc.storage_path
    log_audit(
        db,
        actor,
        "document.delete",
        "document",
        str(doc.id),
        {"ref": doc.ref, "kind": doc.kind, "name": doc.name},
        None,
    )
    doc_repo.delete(doc)
    db.commit()
    try:
        storage.delete(storage_path)
    except Exception:  # the record is gone; an orphaned object is reported, never user-visible
        logging.getLogger("portline.documents").exception("orphaned object after delete: %s", storage_path)
    return ActionMessage(ok=True, msg="Document removed.")
