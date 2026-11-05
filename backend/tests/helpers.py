from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI

from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parent.parent


def migrate(db_url: str, revision: str = "head") -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.attributes["db_url"] = db_url
    command.upgrade(config, revision)


def make_app(db_url: str) -> FastAPI:
    """운영과 같은 순서로 마이그레이션을 적용한 뒤 앱을 만든다."""
    migrate(db_url)
    return create_app(db_url)
