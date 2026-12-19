from __future__ import annotations

import os
import sys
from tempfile import TemporaryDirectory
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))
_scratch = TemporaryDirectory(prefix="exam-tests-")
TEST_ROOT = Path(_scratch.name)
os.environ["ENVIRONMENT"] = "test"
os.environ["COOKIE_SECURE"] = "false"
os.environ["DATA_DIR"] = str(TEST_ROOT / "data")
os.environ["DATABASE_URL"] = "sqlite:///" + str(TEST_ROOT / "test.db")
os.environ["SECRET_KEY"] = "test-secret"
os.environ["ML_ALLOW_DISK_ARTIFACTS"] = "0"
os.environ["ARTIFACTS_DIR"] = str(TEST_ROOT / "artifacts")
os.environ["EMAIL_PROVIDER"] = "test"
os.environ["AZURE_COMMUNICATION_CONNECTION_STRING"] = ""
os.environ["AZURE_EMAIL_SENDER"] = ""
os.environ["FRONTEND_BASE_URL"] = "http://127.0.0.1:5173"

from collections.abc import Generator  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import User  # noqa: E402
from app.models.enums import UserRole  # noqa: E402


@pytest.fixture(autouse=True)
def _db() -> Generator[None, None, None]:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    def override():
        yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def teacher(db: Session) -> User:
    user = User(
        full_name="Teacher",
        email="teacher@example.com",
        password_hash=hash_password("Password123!"),
        role=UserRole.TEACHER.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def student_a(db: Session) -> User:
    user = User(
        full_name="Student A",
        email="studenta@example.com",
        password_hash=hash_password("Password123!"),
        role=UserRole.STUDENT.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def student_b(db: Session) -> User:
    user = User(
        full_name="Student B",
        email="studentb@example.com",
        password_hash=hash_password("Password123!"),
        role=UserRole.STUDENT.value,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def login(client: TestClient, email: str, password: str = "Password123!") -> TestClient:
    client.get("/api/auth/csrf")
    csrf = client.cookies.get("csrf_token")
    res = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": csrf or ""},
    )
    assert res.status_code == 200, res.text
    return client


@pytest.fixture
def unchanged_legacy_mail_log():
    """Check for writes without reading any historical invitation links."""
    path = BACKEND_ROOT / "dev_mail" / "outbox.log"

    def snapshot():
        if not path.exists():
            return None
        info = path.stat()
        return info.st_ino, info.st_mtime_ns, info.st_size

    before = snapshot()
    yield
    assert snapshot() == before
