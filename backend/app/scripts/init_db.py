from alembic import command
from alembic.config import Config

from app.core.config import BACKEND_ROOT


def upgrade() -> None:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    command.upgrade(cfg, "head")


if __name__ == "__main__":
    upgrade()
