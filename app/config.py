"""Application settings loaded from environment variables (and local .env)."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Load simple KEY=VALUE lines from .env. Real environment variables win."""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / ".env")


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


class Settings:
    def __init__(self) -> None:
        self.env = os.getenv("APP_ENV", "dev").strip().lower()
        self.db_path = Path(os.getenv("APP_DB_PATH", str(BASE_DIR / "data" / "app.db")))
        self.secret_key = os.getenv("APP_SECRET_KEY", "dev-insecure-secret-change-me")
        self.webhook_secret = os.getenv("WEBHOOK_SECRET", "dev-webhook-secret")
        self.base_url = os.getenv("APP_BASE_URL", "http://localhost:8000").rstrip("/")
        self.token_ttl_hours = _int_env("TOKEN_TTL_HOURS", 24)
        self.ask_timeout_minutes = _int_env("ASK_TIMEOUT_MINUTES", 15)
        self.retention_days = _int_env("RETENTION_DAYS", 7)
        self.rate_limit_per_hour = _int_env("RATE_LIMIT_PER_HOUR", 10)
        self.run_jobs = os.getenv("RUN_JOBS", "1") == "1" and self.env != "test"
        self.job_interval_seconds = _int_env("JOB_INTERVAL_SECONDS", 60)

        # Agentboxd: real email inbox + outbound sending (see app/agentboxd.py).
        self.agentboxd_api_key = os.getenv("AGENTBOXD_API_KEY", "").strip()
        self.agentboxd_inbox_id = os.getenv("AGENTBOXD_INBOX_ID", "").strip()
        self.agentboxd_webhook_secret = os.getenv("AGENTBOXD_WEBHOOK_SECRET", "").strip()
        self.agentboxd_base_url = os.getenv(
            "AGENTBOXD_BASE_URL", "https://api.agentboxd.com"
        ).rstrip("/")
        self.agentboxd_timeout_seconds = _int_env("AGENTBOXD_TIMEOUT_SECONDS", 15)

    @property
    def webhook_secret_is_weak(self) -> bool:
        return self.webhook_secret in ("", "dev-webhook-secret", "change-me-webhook-secret")

    @property
    def agentboxd_send_configured(self) -> bool:
        return bool(self.agentboxd_api_key and self.agentboxd_inbox_id)


settings = Settings()
