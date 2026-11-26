from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services import jobs as job_svc
from app.services.security_hmac import authenticate_api_client

router = APIRouter(prefix="/integrations/fortline", tags=["fortline-integration"])


@router.post("/events")
async def receive_fortline_event(
    request: Request,
    _client: Any = Depends(authenticate_api_client),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    payload = await request.json()
    return job_svc.handle_inbound_fortline_event(db, payload)
