import pytest
from pydantic import ValidationError

from app.core.config import Settings

GOOD = dict(
    app_env="production",
    jwt_secret="x" * 40,
    storage_backend="s3",
    rate_limit_enabled=True,
    cors_origins="https://portline.example.com",
    database_url="postgresql+psycopg://u:p@db/portline",
    clamav_host="clamav.internal",
    malware_scan_mode="required",
)


def test_production_accepts_safe_settings() -> None:
    assert Settings(_env_file=None, **GOOD).app_env == "production"  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "override",
    [
        {"jwt_secret": "dev-insecure-secret-change-in-production-32chars"},
        {"demo_login_enabled": True},
        {"storage_backend": "local"},
        {"rate_limit_enabled": False},
        {"cors_origins": "http://localhost:3000"},
        {"database_url": "sqlite:///x.db"},
        {"malware_scan_mode": "disabled"},
        {"clamav_host": ""},
    ],
)
def test_production_rejects_demo_or_unsafe_settings(override: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**GOOD, **override})  # type: ignore[arg-type]


def test_development_is_not_gated() -> None:
    assert Settings(_env_file=None, demo_login_enabled=True).demo_login_enabled is True  # type: ignore[call-arg]
