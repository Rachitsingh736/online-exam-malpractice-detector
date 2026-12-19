"""Inspect the Git index without opening credentials or modifying the checkout."""
from __future__ import annotations

from pathlib import Path, PurePosixPath
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_DIRS = {
    ".cursor", ".venv", "venv", "__pycache__", ".pytest_cache", "backup", "backups",
    "node_modules", ".vite", "dist", "test-results", "playwright-report", "coverage",
    "dev_mail", "exports", "uploads", "__macosx", ".vscode", ".idea",
}
PRIVATE_EXTENSIONS = {
    ".db", ".sqlite", ".sqlite3", ".db-journal", ".db-wal", ".db-shm", ".sql", ".dump",
    ".gz", ".rar", ".tar", ".zip", ".7z", ".tgz", ".bak", ".backup", ".log", ".csv",
    ".xlsx", ".pyc", ".joblib", ".pkl", ".pickle", ".pem", ".key", ".pfx", ".p12",
    ".pdf", ".ppt", ".pptx", ".docx", ".webp", ".mp4", ".mov",
}
REQUIRED = {
    ".gitignore", ".env.example", "README.md", "backend/requirements.txt", "backend/alembic.ini",
    "backend/app/main.py", "frontend/package.json", "frontend/package-lock.json", "frontend/src/App.tsx",
    "backend/local/.gitkeep", "backend/data/.gitkeep", "backend/artifacts/.gitkeep",
}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def private(path: str) -> bool:
    if path == ".env.example":
        return False
    p = PurePosixPath(path.lower())
    return (
        bool(PRIVATE_DIRS.intersection(p.parts))
        or bool(PRIVATE_EXTENSIONS.intersection(p.suffixes))
        or p.name.startswith((".env", "._", "screenshot", "screen recording", "credentials."))
        or p.name == ".ds_store"
        or "demo_credentials" in p.name
        or any(marker in p.name for marker in (".sqlite-", ".sqlite3-", ".db-", ".bak-"))
        or (len(p.parts) >= 3 and p.parts[0] == "backend" and p.parts[1] in {"artifacts", "data", "local"}
            and path not in REQUIRED)
    )


def main() -> int:
    if not (ROOT / ".git").exists():
        print("Run this check at the repository root after staging reviewed files.")
        return 2
    paths = set(git("ls-files", "-z").decode("utf-8").rstrip("\0").split("\0")) - {""}
    ignored = set(git("ls-files", "-ci", "--exclude-standard", "-z").decode("utf-8").split("\0")) - {""}
    forbidden = {name for name in paths if private(name)} | ignored
    missing = REQUIRED - paths
    for name in sorted(forbidden):
        print("Review excluded file", repr(name))
    for name in sorted(missing):
        print("Missing required file", repr(name))
    if forbidden or missing:
        return 1
    print(f"Checked {len(paths)} indexed paths. Review staged contents and any existing history separately.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
