import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.ratelimit import clear, client_ip, enforce, limit_user
from app.db.session import get_db
from app.models.core import User
from app.repositories.core import UserRepository
from app.schemas.core import (
    LoginRequest,
    RefreshRequest,
    TokenPair,
    UserCreate,
    UserOut,
    UserUpdate,
)
from app.services import auth as auth_svc

router = APIRouter(tags=["auth"])


@router.post("/auth/login", response_model=TokenPair)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    email = body.email.strip().lower()
    enforce(request, "login")
    account_ip = f"{email}|{client_ip(request)}"
    enforce(request, "login_account", subject=account_ip, check_only=True)
    enforce(request, "login_account_global", subject=email, check_only=True)
    try:
        pair = auth_svc.authenticate_user(db, email, body.password)
    except AppError:
        enforce(request, "login_account", subject=account_ip)
        enforce(request, "login_account_global", subject=email)
        raise
    clear("login_account", account_ip)
    return pair


@router.get("/auth/options")
def auth_options() -> dict[str, bool]:
    """Public: tells the sign-in page whether to offer the one-click demo sign-in."""
    return {"demo_login": get_settings().demo_login_enabled}


@router.post("/auth/demo-login", response_model=TokenPair)
def demo_login(request: Request, db: Session = Depends(get_db)) -> TokenPair:
    enforce(request, "demo_login")
    return auth_svc.demo_login(db)


@router.post("/auth/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, request: Request, db: Session = Depends(get_db)) -> TokenPair:
    enforce(request, "refresh")
    return auth_svc.refresh_tokens(db, body.refresh_token)


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(auth_svc.get_current_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.get("/users", response_model=list[UserOut])
def list_users(
    _admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in UserRepository(db).list_all()]


@router.post(
    "/users", response_model=UserOut, status_code=201, dependencies=[Depends(limit_user("admin_action"))]
)
def create_user(
    body: UserCreate,
    admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> UserOut:
    return UserOut.model_validate(auth_svc.create_user(db, body, admin))


@router.patch(
    "/users/{user_id}", response_model=UserOut, dependencies=[Depends(limit_user("admin_action"))]
)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    admin: User = Depends(auth_svc.require_role("admin")),
    db: Session = Depends(get_db),
) -> UserOut:
    return UserOut.model_validate(auth_svc.update_user(db, user_id, body, admin))
