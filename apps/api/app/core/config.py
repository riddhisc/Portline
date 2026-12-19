from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Portline API"
    # development (default) | demo | staging | production. Only "production" enables the startup gate below.
    app_env: str = "development"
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

    # Fleet assignment rules, decided by the owner 2026-12-17: truck category must match the shipment's
    # vehicle type; region must match unless the operator uses "force"; load must not exceed capacity
    # (tonnes vs kg, no margin). Each can be switched off with the env var.
    fleet_enforce_truck_type: bool = True
    fleet_enforce_region: bool = True
    fleet_enforce_capacity: bool = True

    # Command idempotency: an in-progress record older than this is treated as a crashed request.
    idempotency_stale_seconds: int = 300

    # Malware scanning of uploads via a ClamAV daemon (clamd). Off unless CLAMAV_HOST is set.
    clamav_host: str = ""
    clamav_port: int = 3310
    clamav_timeout_seconds: float = 10.0
    # required (default): every upload is quarantined until a scanner says it is clean.
    # disabled: development only; documents are stored as "unscanned" and the API says so.
    malware_scan_mode: str = "required"

    # Retention, in days. 0 means keep until someone deletes it. The legal periods have NOT been
    # decided: these must be set from the business/legal retention schedule before real data.
    retention_pod_days: int = 0
    retention_compliance_days: int = 0
    retention_operational_days: int = 0
    # Soft-deleted documents stay recoverable (admin restore) for this many days, then are purged.
    document_recovery_days: int = 30
    # Documents of these kinds are treated as compliance documents for retention purposes.
    compliance_document_kinds: str = "Commercial invoice,Bill of lading,Certificate of origin,Customs document,E-way bill,Shipping bill,Bill of entry"
    pod_document_kinds: str = "Proof of delivery"
    document_maintenance_interval_seconds: int = 3600

    # Maritera's published event contract has no job.cancelled schema. Keep false until Maritera adds one.
    maritera_cancel_event_enabled: bool = False
    # Maritera has no schema yet for truck.arrived_pickup / pickup.completed / truck.in_transit. Off until it does.
    maritera_extended_events_enabled: bool = False

    seed_admin_email: str = "admin@portline.demo"
    seed_admin_password: str = "AdminDemo!2026"
    seed_ops_email: str = "ops@portline.demo"
    seed_ops_password: str = "OpsDemo!2026"
    seed_viewer_email: str = "viewer@portline.demo"
    seed_viewer_password: str = "ViewerDemo!2026"

    @model_validator(mode="after")
    def _production_gate(self) -> "Settings":
        """Refuse to start in production with settings that are only safe for demos."""
        if self.app_env.lower() != "production":
            return self
        problems: list[str] = []
        if self.jwt_secret.startswith("dev-insecure") or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET must be a unique random value of at least 32 characters")
        if self.demo_login_enabled:
            problems.append("DEMO_LOGIN_ENABLED must be false")
        if self.storage_backend.lower() != "s3":
            problems.append("STORAGE_BACKEND must be s3 (local disk is ephemeral on most hosts)")
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL must be PostgreSQL")
        if not (self.fleet_enforce_truck_type and self.fleet_enforce_region and self.fleet_enforce_capacity):
            problems.append("FLEET_ENFORCE_TRUCK_TYPE, FLEET_ENFORCE_REGION and FLEET_ENFORCE_CAPACITY must all be true")
        if self.malware_scan_mode.lower() != "required" or not self.clamav_host:
            problems.append("MALWARE_SCAN_MODE must be required and CLAMAV_HOST must be set")
        if not self.rate_limit_enabled:
            problems.append("RATE_LIMIT_ENABLED must be true")
        if any("localhost" in o or "127.0.0.1" in o for o in self.cors_origin_list):
            problems.append("CORS_ORIGINS must list only your real HTTPS origins")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self

    @property
    def rate_limit_active(self) -> bool:
        return self.rate_limit_enabled

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
