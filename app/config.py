import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - only useful before dependencies install
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parents[1]


def _clean_env(name: str) -> str | None:
    value = os.getenv(name)
    if value is None:
        return None

    value = value.strip()
    return value or None


@dataclass(frozen=True)
class Settings:
    admin_password: str | None
    secret_key: str
    secret_key_configured: bool
    supabase_url: str | None
    supabase_key: str | None
    environment: str
    local_data_dir: Path
    request_timeout_seconds: float = 5.0

    @property
    def admin_configured(self) -> bool:
        return bool(self.admin_password)

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


def load_settings() -> Settings:
    if load_dotenv is not None:
        load_dotenv()

    secret_key = _clean_env("SECRET_KEY")
    secret_key_configured = bool(secret_key)

    local_data_dir = Path(_clean_env("LOCAL_DATA_DIR") or ".local_data")
    if not local_data_dir.is_absolute():
        local_data_dir = BASE_DIR / local_data_dir

    return Settings(
        admin_password=_clean_env("ADMIN_PASSWORD"),
        secret_key=secret_key or "dev-only-change-me",
        secret_key_configured=secret_key_configured,
        supabase_url=_clean_env("SUPABASE_URL"),
        supabase_key=_clean_env("SUPABASE_KEY"),
        environment=_clean_env("APP_ENV") or _clean_env("VERCEL_ENV") or "development",
        local_data_dir=local_data_dir,
    )
