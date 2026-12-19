import hashlib
import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.base import utcnow
from app.models.core import AuditLog, Document, Shipment, User
from app.repositories.core import DocumentRepository, ShipmentRepository
from app.schemas.core import ActionMessage, DocumentAuditOut, DocumentOut
from app.services.audit import log_audit
from app.services.malware import scan_bytes
from app.services.outbox import enqueue_outbox_event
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
        scanStatus=doc.scan_status,
        scannedAt=doc.scanned_at.isoformat() if doc.scanned_at else None,
        retentionClass=doc.retention_class,
        retainUntil=doc.retain_until.isoformat() if doc.retain_until else None,
        deletedAt=doc.deleted_at.isoformat() if doc.deleted_at else None,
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

    doc_id = uuid.uuid4()
    final_key = f"{ref}/{doc_id}_{clean_name}"
    quarantine_key = f"quarantine/{ref}/{doc_id}_{clean_name}"
    # Quarantine first: the object is never at its final, servable location until the scanner says clean.
    quarantine_path = storage.save(quarantine_key, content)

    result = scan_bytes(content)
    if result.verdict == "infected":
        storage.delete(quarantine_path)
        _audit_independent(
            db, actor, "document.infected", str(doc_id),
            {"ref": ref, "kind": kind, "name": clean_name, "sha256": digest, "detail": result.detail},
        )
        raise AppError("malware_detected", "The file was rejected by the malware scanner.", 422)

    status = {"clean": "clean", "disabled": "unscanned"}.get(result.verdict, "pending")
    storage_path = quarantine_path
    if status in ("clean", "unscanned"):
        storage_path = storage.save(final_key, content)
        storage.delete(quarantine_path)

    retention_class, retain_until = _retention_for(kind)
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
        scan_status=status,
        scan_detail=result.detail[:255],
        scanned_at=utcnow() if status != "pending" else None,
        retention_class=retention_class,
        retain_until=retain_until,
    )
    doc_repo.create(doc)
    _announce_pod(db, doc, sh)
    sh.history = [{"t": now_iso(), "e": f"Document added: {kind} ({clean_name}) [{status}]"}] + list(
        sh.history or []
    )
    log_audit(
        db,
        actor,
        "document.upload",
        "document",
        str(doc.id),
        None,
        {"ref": ref, "kind": kind, "name": clean_name, "sha256": digest, "scan": status,
         "retentionClass": retention_class},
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


def _pod_kinds() -> set[str]:
    return _csv(get_settings().pod_document_kinds)


def pod_eligible(doc: Document, sh: Shipment | None) -> bool:
    """A document may produce a pod.uploaded event only when it is a live POD whose scan verdict is 'clean'.

    'unscanned', 'pending' (quarantined), 'infected', 'legacy_unscanned', rejected or deleted files never do.
    """
    return (
        sh is not None
        and doc.shipment_id == sh.id
        and doc.kind in _pod_kinds()
        and doc.scan_status == "clean"
        and doc.deleted_at is None
    )


def _pod_already_announced(db: Session, job_ref: str, doc_id: str) -> bool:
    from app.models.core import OutboxEvent

    rows = db.scalars(
        select(OutboxEvent).where(OutboxEvent.job_ref == job_ref, OutboxEvent.event_type == "pod.uploaded")
    )
    return any((r.payload.get("data") or {}).get("document_id") == doc_id for r in rows)


def _announce_pod(db: Session, doc: Document, sh: Shipment | None) -> bool:
    """Tell Maritera a proof of delivery exists: only for a clean, live POD, and only once per document."""
    if sh is None or not pod_eligible(doc, sh):
        return False
    if _pod_already_announced(db, sh.job_ref, str(doc.id)):
        return False
    enqueue_outbox_event(
        db, "pod.uploaded", sh.job_ref,
        {"document_id": str(doc.id), "filename": doc.name, "content_type": doc.mime, "size_bytes": doc.size},
    )
    return True


def resolve_manual_pod(db: Session, sh: Shipment, document_id: str | None) -> Document:
    """The document a manual pod.uploaded event refers to. Raises 409 unless an eligible (clean, live) POD exists.

    Event data always comes from the stored document, never from the caller's payload.
    """
    docs = list(db.scalars(select(Document).where(Document.shipment_id == sh.id).order_by(Document.added.desc())))
    eligible = [d for d in docs if pod_eligible(d, sh)]
    if document_id:
        chosen = next((d for d in eligible if str(d.id) == str(document_id)), None)
    else:
        chosen = next((d for d in eligible if not _pod_already_announced(db, sh.job_ref, str(d.id))), None)
        if chosen is None and eligible:
            chosen = eligible[0]  # everything eligible is already announced: idempotent no-op
    if chosen is None:
        raise AppError(
            "pod_document_required",
            "A proof-of-delivery event needs an uploaded, virus-scanned (clean) POD document for this job.",
            409,
        )
    return chosen


def _audit_independent(db: Session, actor: User | None, action: str, entity_id: str, after: dict[str, object]) -> None:
    """Write an audit row in its own transaction so it survives the caller rolling back (rejections)."""
    from sqlalchemy.orm import Session as _S

    with _S(bind=db.get_bind()) as s:
        s.add(AuditLog(
            actor_id=actor.id if actor else None,
            actor_email=actor.email if actor else "system",
            action=action, entity="document", entity_id=entity_id, before=None, after=after,
        ))
        s.commit()


def _retention_for(kind: str) -> tuple[str, datetime | None]:
    """Class by document kind; periods are configuration, never assumed. 0 days = no automatic expiry."""
    st = get_settings()
    if kind in _csv(st.pod_document_kinds):
        cls, days = "pod", st.retention_pod_days
    elif kind in _csv(st.compliance_document_kinds):
        cls, days = "compliance", st.retention_compliance_days
    else:
        cls, days = "operational", st.retention_operational_days
    return cls, (utcnow() + timedelta(days=days) if days > 0 else None)


def _aware(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes; treat them as UTC so comparisons never mix kinds."""
    return dt if dt.tzinfo else dt.replace(tzinfo=utcnow().tzinfo)


def _csv(v: str) -> set[str]:
    return {x.strip() for x in v.split(",") if x.strip()}


SERVABLE = {"clean", "unscanned", "legacy_unscanned"}


def get_document_download(
    db: Session, storage: StorageBackend, doc_id: str, actor: User | None = None
) -> tuple[Document, bytes]:
    doc = DocumentRepository(db).get_by_id(doc_id)
    if not doc or doc.deleted_at is not None:
        raise AppError("not_found", "Document not found.", 404)
    sh = ShipmentRepository(db).get_by_ref(doc.ref)
    if sh:
        _require_document_access(sh, actor)
    elif actor is not None and actor.role == "driver":
        raise AppError("forbidden", "This document is not available to the authenticated driver.", 403)
    if doc.scan_status not in SERVABLE:
        raise AppError(
            "document_quarantined",
            "This document is still being scanned and cannot be downloaded yet.",
            423,
        )
    log_audit(db, actor, "document.download", "document", str(doc.id), None, {"ref": doc.ref, "name": doc.name})
    db.commit()
    return doc, storage.read(doc.storage_path)


def delete_document(
    db: Session, storage: StorageBackend, doc_id: str, actor: User | None, reason: str = ""
) -> ActionMessage:
    """Soft delete. The object stays recoverable for DOCUMENT_RECOVERY_DAYS, then maintenance purges it."""
    doc = DocumentRepository(db).get_by_id(doc_id)
    if not doc or doc.deleted_at is not None:
        raise AppError("not_found", "Document not found.", 404)
    if doc.retain_until and _aware(doc.retain_until) > utcnow():
        raise AppError(
            "retention_active",
            f"This document is under retention until {doc.retain_until.date().isoformat()} and cannot be deleted.",
            409,
        )
    doc.deleted_at = utcnow()
    doc.deleted_by = str(actor.id) if actor else "system"
    doc.delete_reason = (reason or "manual delete")[:255]
    sh = ShipmentRepository(db).get_by_ref(doc.ref)
    if sh:
        sh.history = [
            {"t": now_iso(), "e": f"Document removed: {doc.kind} ({doc.name})"}
        ] + list(sh.history or [])
    log_audit(db, actor, "document.delete", "document", str(doc.id),
              {"ref": doc.ref, "kind": doc.kind, "name": doc.name}, {"reason": doc.delete_reason, "recoverable": True})
    db.commit()
    return ActionMessage(ok=True, msg="Document removed.")


def restore_document(db: Session, doc_id: str, actor: User | None) -> ActionMessage:
    doc = DocumentRepository(db).get_by_id(doc_id)
    if not doc:
        raise AppError("not_found", "Document not found.", 404)
    if doc.deleted_at is None:
        raise AppError("not_deleted", "This document is not deleted.", 409)
    window = get_settings().document_recovery_days
    if _aware(doc.deleted_at) + timedelta(days=window) < utcnow():
        raise AppError("recovery_expired", "The recovery window for this document has passed.", 410)
    doc.deleted_at = None
    doc.deleted_by = None
    doc.delete_reason = ""
    log_audit(db, actor, "document.restore", "document", str(doc.id), None, {"ref": doc.ref, "name": doc.name})
    db.commit()
    return ActionMessage(ok=True, msg="Document restored.")


def document_history(db: Session, doc_id: str, actor: User | None) -> list[DocumentAuditOut]:
    doc = DocumentRepository(db).get_by_id(doc_id)
    if not doc:
        raise AppError("not_found", "Document not found.", 404)
    sh = ShipmentRepository(db).get_by_ref(doc.ref)
    if sh:
        _require_document_access(sh, actor)
    rows = db.scalars(
        select(AuditLog).where(AuditLog.entity == "document", AuditLog.entity_id == str(doc.id)).order_by(AuditLog.at)
    )
    return [
        DocumentAuditOut(at=r.at.isoformat(), action=r.action, actor=r.actor_email, detail=r.after or r.before)
        for r in rows
    ]


def run_document_maintenance(db: Session, storage: StorageBackend) -> dict[str, int]:
    """Worker pass: rescan quarantined docs, soft-delete expired ones, purge after the recovery window."""
    stats = {"scanned": 0, "infected": 0, "expired": 0, "purged": 0}
    st = get_settings()
    now = utcnow()
    for doc in list(db.scalars(select(Document).where(Document.scan_status == "pending", Document.deleted_at.is_(None)))):
        try:
            data = storage.read(doc.storage_path)
        except Exception:
            logging.getLogger("portline.documents").exception("cannot read quarantined %s", doc.id)
            continue
        res = scan_bytes(data)
        if res.verdict == "clean" or res.verdict == "disabled":
            final_key = f"{doc.ref}/{doc.id}_{doc.name}"
            new_path = storage.save(final_key, data)
            old = doc.storage_path
            doc.storage_path = new_path
            doc.scan_status = "clean" if res.verdict == "clean" else "unscanned"
            doc.scan_detail, doc.scanned_at = res.detail[:255], now
            log_audit(db, None, "document.scanned", "document", str(doc.id), None, {"verdict": doc.scan_status})
            _announce_pod(db, doc, ShipmentRepository(db).get_by_ref(doc.ref))
            db.commit()
            if old != new_path:
                storage.delete(old)
            stats["scanned"] += 1
        elif res.verdict == "infected":
            storage.delete(doc.storage_path)
            doc.scan_status, doc.scan_detail, doc.scanned_at = "infected", res.detail[:255], now
            doc.deleted_at, doc.deleted_by, doc.delete_reason = now, "system", "infected"
            log_audit(db, None, "document.infected", "document", str(doc.id), None, {"detail": res.detail})
            db.commit()
            stats["infected"] += 1
    for doc in list(db.scalars(select(Document).where(Document.deleted_at.is_(None), Document.retain_until.is_not(None)))):
        if doc.retain_until and _aware(doc.retain_until) <= now:
            doc.deleted_at, doc.deleted_by, doc.delete_reason = now, "system", "retention expired"
            log_audit(db, None, "document.expired", "document", str(doc.id), None, {"retainUntil": doc.retain_until.isoformat()})
            db.commit()
            stats["expired"] += 1
    cutoff = now - timedelta(days=st.document_recovery_days)
    for doc in list(db.scalars(select(Document).where(Document.deleted_at.is_not(None)))):
        if _aware(doc.deleted_at) > cutoff:  # type: ignore[arg-type]
            continue
        path, did, ref, name = doc.storage_path, str(doc.id), doc.ref, doc.name
        log_audit(db, None, "document.purged", "document", did, {"ref": ref, "name": name}, None)
        db.delete(doc)
        db.commit()
        try:
            storage.delete(path)
        except Exception:
            logging.getLogger("portline.documents").exception("orphaned object after purge: %s", path)
        stats["purged"] += 1
    return stats
