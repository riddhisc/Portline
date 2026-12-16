from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Portline API"
    database_url: str = "postgresql+psycopg://portline:portline@localhost:5432/portline"
    jwt_secret: str = "dev-insecure-secret-change-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_access_minutes: int = 15
    jwt_refresh_days: int = 7
    cors_origins: str = "http://localhost:8080,http://localhost:3000,http://127.0.0.1:8080"
    storage_dir: str = "./storage/documents"
    storage_backend: str = "local"
    storage_s3_bucket: str = ""
    storage_s3_region: str = ""
    storage_s3_prefix: str = "portline-documents"
    storage_s3_endpoint_url: str = ""
    log_level: str = "INFO"

    # Fortline webhook delivery (outbound events). The API key must equal the key configured in
    # Fortline (PORTLINE_INBOUND_API_KEY). Never hardcode it; it is stored per API client.
    fortline_webhook_url: str = ""
    fortline_webhook_api_key: str = ""
    # For hosts without a shell (free tiers): provision the "fortline" API client entirely from
    # environment variables at startup. Set all three (24+ characters each) or none.
    fortline_client_api_key: str = ""
    fortline_client_inbound_secret: str = ""
    fortline_client_webhook_secret: str = ""

    # Rate limiting (see docs/rate-limiting.md). Off unless RATE_LIMIT_ENABLED=true.
    rate_limit_enabled: bool = False
    # Header that carries the real visitor IP. Render's edge (Cloudflare) sets CF-Connecting-IP and a visitor cannot
    # override it. X-Forwarded-For is deliberately not used: Render appends to whatever the visitor sent.
    client_ip_header: str = "cf-connecting-ip"
    # Optional shared limiter (the Gatekeeper service). Empty means: use only the built-in limiter.
    gatekeeper_url: str = ""
    gatekeeper_api_key: str = ""
    gatekeeper_timeout_seconds: float = 0.8

    # Background outbox worker (delivers queued events without manual calls)
    outbox_worker_enabled: bool = False
    outbox_worker_interval_seconds: int = 5
    outbox_max_attempts: int = 10

    # One-click read-only demo sign-in (POST /auth/demo-login). Off unless DEMO_LOGIN_ENABLED=true.
    demo_login_enabled: bool = False
    demo_login_email: str = "demo@portline.demo"

    seed_admin_email: str = "admin@portline.demo"
    seed_admin_password: str = "AdminDemo!2026"
    seed_ops_email: str = "ops@portline.demo"
    seed_ops_password: str = "OpsDemo!2026"
    seed_viewer_email: str = "viewer@portline.demo"
    seed_viewer_password: str = "ViewerDemo!2026"

    @property
    def rate_limit_active(self) -> bool:
        return self.rate_limit_enabled

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
