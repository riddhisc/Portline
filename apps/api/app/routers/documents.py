import hashlib

from fastapi import APIRouter, Depends, File, Form, Header, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.ratelimit import limit_user
from app.db.session import get_db
from app.models.core import User
from app.schemas.core import ActionMessage, DocumentAuditOut, DocumentOut
from app.services import documents as doc_svc
from app.services.auth import get_current_user, require_role
from app.services.jobs import check_and_store_idempotency
from app.services.rules import clean_filename
from app.services.storage import LocalDiskStorage, S3Storage, StorageBackend

router = APIRouter(tags=["documents"])


def get_storage() -> StorageBackend:
    settings = get_settings()
    if settings.storage_backend.lower() == "s3":
        return S3Storage(settings.storage_s3_bucket, settings.storage_s3_region, settings.storage_s3_prefix, settings.storage_s3_endpoint_url)
    return LocalDiskStorage(settings.storage_dir)


@router.get("/shipments/{ref}/documents", response_model=list[DocumentOut])
def list_shipment_documents(
    ref: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    return doc_svc.list_documents(db, ref, user)


@router.post(
    "/shipments/{ref}/documents",
    response_model=DocumentOut,
    status_code=201,
    dependencies=[Depends(limit_user("upload"))],
)
async def upload_shipment_document(
    ref: str,
    kind: str = Form(...),
    file: UploadFile = File(...),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> DocumentOut:
    content = await file.read()
    fingerprint = f"POST /shipments/{ref}/documents {kind} {file.filename} {hashlib.sha256(content).hexdigest()}"
    return check_and_store_idempotency(
        db,
        idempotency_key,
        fingerprint.encode(),
        lambda: doc_svc.upload_document(
            db=db,
            storage=storage,
            ref=ref,
            kind=kind,
            filename=file.filename or "file",
            content=content,
            actor=user,
        ),
    )


@router.get("/documents/{doc_id}/download")
def download_document(
    doc_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> Response:
    doc, content = doc_svc.get_document_download(db, storage, doc_id, user)
    return Response(
        content=content,
        media_type=doc.mime,
        headers={
            "Content-Disposition": f'attachment; filename="{clean_filename(doc.name).encode("ascii", "replace").decode()}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/documents/{doc_id}", response_model=ActionMessage)
def delete_document(
    doc_id: str,
    reason: str = "",
    user: User = Depends(require_role("admin", "ops")),
    db: Session = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
) -> ActionMessage:
    return doc_svc.delete_document(db, storage, doc_id, user, reason)


@router.post("/documents/{doc_id}/restore", response_model=ActionMessage)
def restore_document(
    doc_id: str,
    user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
) -> ActionMessage:
    return doc_svc.restore_document(db, doc_id, user)


@router.get("/documents/{doc_id}/history", response_model=list[DocumentAuditOut])
def document_history(
    doc_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentAuditOut]:
    return doc_svc.document_history(db, doc_id, user)
