from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ENV_FILE = _BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # PostgreSQL connection pieces (set these in .env)
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "asset_tracking"
    db_user: str = "postgres"
    db_password: str = "postgres"

    secret_key: str = "dev-secret-key"
    access_token_expire_minutes: int = 480
    admin_email: str = "admin@company.com"
    admin_password: str = "admin123"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    algorithm: str = "HS256"
    # When true, inserts sample employees/assets on first empty DB
    seed_demo_data: bool = False

    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    otp_expire_minutes: int = 10
    otp_resend_seconds: int = 60
    upload_dir: str = str(_BACKEND_DIR / "uploads")
    max_upload_bytes: int = 10 * 1024 * 1024

    @property
    def smtp_from_address(self) -> str:
        return self.smtp_from.strip() or self.smtp_user

    @property
    def database_url(self) -> str:
        user = quote_plus(self.db_user)
        password = quote_plus(self.db_password)
        return (
            f"postgresql+psycopg2://{user}:{password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
