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
    log_level: str = "INFO"

    seed_admin_email: str = "admin@portline.demo"
    seed_admin_password: str = "AdminDemo!2026"
    seed_ops_email: str = "ops@portline.demo"
    seed_ops_password: str = "OpsDemo!2026"
    seed_viewer_email: str = "viewer@portline.demo"
    seed_viewer_password: str = "ViewerDemo!2026"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
