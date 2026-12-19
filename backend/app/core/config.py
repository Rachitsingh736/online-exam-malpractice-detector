from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def resolve_database_url(url: str) -> str:
    """Pin relative SQLite files to the backend directory, independent of the shell cwd."""
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        return url
    raw = url[len(prefix) :]
    if raw in {":memory:", ""} or raw.startswith(":memory:"):
        return url
    path = Path(raw)
    if not path.is_absolute():
        path = (BACKEND_ROOT / path).resolve()
    return prefix + path.as_posix()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BACKEND_ROOT / ".env"), extra="ignore", hide_input_in_errors=True)

    app_name: str = "Online Exam Malpractice Detector"
    environment: str = "development"
    secret_key: str = ""
    database_url: str = "sqlite:///exam_fresh.db"
    session_cookie_name: str = "exam_session"
    csrf_cookie_name: str = "csrf_token"
    session_ttl_hours: int = 8
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    cookie_secure: bool = False
    idle_threshold_seconds: int = 60
    rapid_answer_seconds: int = 10
    event_batch_max: int = 40
    login_max_attempts: int = 8
    login_window_seconds: int = 300
    artifacts_dir: str = "artifacts"
    data_dir: str = "data"
    feature_version: str = "v1"
    evidence_min_elapsed_seconds: float = 15.0
    evidence_min_event_count: int = 5
    evidence_min_visit_ratio: float = 0.5
    event_collapse_ms: int = 400
    email_provider: str = "development"
    azure_communication_connection_string: str = ""
    azure_email_sender: str = ""
    frontend_base_url: str = "http://127.0.0.1:5173"
    email_poll_timeout_seconds: float = 8.0
    email_resend_max: int = 5
    email_resend_window_seconds: int = 3600

    @model_validator(mode="after")
    def pin_sqlite_path(self) -> "Settings":
        self.environment = self.environment.strip().lower()
        self.email_provider = self.email_provider.strip().lower()
        if self.environment not in {"development", "test", "staging", "production"}:
            raise ValueError("Choose development, test, staging or production for ENVIRONMENT")
        if self.email_provider not in {"development", "test", "azure"}:
            raise ValueError("Unknown email provider")
        if self.environment in {"staging", "production"}:
            from urllib.parse import urlsplit
            links = [urlsplit(url) for url in [self.frontend_base_url, *self.cors_origin_list]]
            if not self.cookie_secure or not self.cors_origin_list or any(
                link.scheme != "https" or not link.hostname or link.hostname in {"localhost", "127.0.0.1", "::1", "*"}
                or link.username is not None for link in links
            ):
                raise ValueError("Use secure cookies and explicit public HTTPS origins outside local development")
            if len(self.secret_key.strip()) < 32:
                raise ValueError("Set a private SECRET_KEY of at least 32 characters")
            if self.email_provider != "azure" or not self.azure_communication_connection_string or not self.azure_email_sender:
                raise ValueError("Configure the Azure mail provider before starting an external environment")
        self.database_url = resolve_database_url(self.database_url)
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def artifacts_path(self) -> Path:
        path = Path(self.artifacts_dir)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return path

    @property
    def data_path(self) -> Path:
        path = Path(self.data_dir)
        if not path.is_absolute():
            path = BACKEND_ROOT / path
        return path


settings = Settings()
