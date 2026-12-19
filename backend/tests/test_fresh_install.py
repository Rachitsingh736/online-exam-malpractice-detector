import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def test_fresh_database_bootstrap_and_exam_path(tmp_path):
    env = os.environ.copy()
    env["FRESH_DB"] = str(tmp_path / "fresh.db")
    preserved = tmp_path / "preserved.db"
    with sqlite3.connect(preserved) as connection:
        connection.executescript("""
            CREATE TABLE alembic_version (version_num TEXT);
            INSERT INTO alembic_version VALUES ('0013');
            CREATE TABLE users (role TEXT, email TEXT);
            INSERT INTO users VALUES ('ADMIN', 'other.admin@example.com');
        """)
    env["PRESERVED_DB"] = str(preserved)
    completed = subprocess.run(
        [sys.executable, str(BACKEND / "tests" / "fresh_install_check.py")],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + "\n" + completed.stderr
    assert "fresh install verified" in completed.stdout
    assert "preserved database unchanged" in completed.stdout
