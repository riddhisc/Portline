import uuid
from collections.abc import Callable
from datetime import timedelta

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.db.session import get_db
from app.models.core import User
from app.repositories.core import UserRepository
from app.schemas.core import TokenPair, UserCreate, UserUpdate
from app.services.audit import log_audit

_bearer = HTTPBearer(auto_error=False)


def authenticate_user(db: Session, email: str, password: str) -> TokenPair:
    user = UserRepository(db).get_by_email(email.strip().lower())
    if not user or not user.active or not verify_password(password, user.password_hash):
        raise AppError("invalid_credentials", "Invalid email or password.", status_code=401)
    return _issue_pair(user)


def refresh_tokens(db: Session, refresh_token: str) -> TokenPair:
    try:
        payload = decode_token(refresh_token)
    except jwt.PyJWTError as exc:
        raise AppError("invalid_token", "Refresh token is invalid or expired.", 401) from exc
    if payload.get("type") != "refresh":
        raise AppError("invalid_token", "Expected a refresh token.", 401)
    user = UserRepository(db).get_by_id(uuid.UUID(str(payload["sub"])))
    if not user or not user.active:
        raise AppError("invalid_token", "User is inactive or missing.", 401)
    return _issue_pair(user)


def _issue_pair(user: User) -> TokenPair:
    settings = get_settings()
    access = create_token(
        subject=str(user.id),
        role=user.role,
        token_type="access",
        expires_delta=timedelta(minutes=settings.jwt_access_minutes),
    )
    refresh = create_token(
        subject=str(user.id),
        role=user.role,
        token_type="refresh",
        expires_delta=timedelta(days=settings.jwt_refresh_days),
    )
    return TokenPair(access_token=access, refresh_token=refresh)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise AppError("unauthorized", "Authentication required.", status_code=401)
    try:
        payload = decode_token(creds.credentials)
    except jwt.PyJWTError as exc:
        raise AppError("invalid_token", "Access token is invalid or expired.", 401) from exc
    if payload.get("type") != "access":
        raise AppError("invalid_token", "Expected an access token.", 401)
    user = UserRepository(db).get_by_id(uuid.UUID(str(payload["sub"])))
    if not user or not user.active:
        raise AppError("unauthorized", "User is inactive or missing.", 401)
    return user


def require_role(*roles: str) -> Callable[[User], User]:
    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise AppError("forbidden", "Insufficient permissions.", status_code=403)
        return user

    return _dep


def create_user(db: Session, body: UserCreate, actor: User | None) -> User:
    repo = UserRepository(db)
    email = body.email.lower().strip()
    if repo.get_by_email(email):
        raise AppError("duplicate_email", f"User {email} already exists.", status_code=409)
    user = User(
        email=email,
        password_hash=hash_password(body.password),
        role=body.role,
        active=body.active,
    )
    repo.create(user)
    log_audit(
        db,
        actor,
        "user.create",
        "user",
        str(user.id),
        before=None,
        after={"email": user.email, "role": user.role, "active": user.active},
    )
    db.commit()
    db.refresh(user)
    return user


def update_user(db: Session, user_id: uuid.UUID, body: UserUpdate, actor: User) -> User:
    repo = UserRepository(db)
    user = repo.get_by_id(user_id)
    if not user:
        raise AppError("not_found", "User not found.", status_code=404)
    before = {"role": user.role, "active": user.active}
    if body.role is not None:
        user.role = body.role
    if body.active is not None:
        user.active = body.active
    after = {"role": user.role, "active": user.active}
    log_audit(db, actor, "user.update", "user", str(user.id), before=before, after=after)
    db.commit()
    db.refresh(user)
    return user
