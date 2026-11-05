from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

DEFAULT_CORS_ALLOW_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
DEFAULT_APP_NAME = "Public Property Deliberation Eligibility Checker"
# 실행 위치와 무관하게 앱과 Alembic이 같은 DB를 쓰도록 절대경로를 기본값으로 둔다.
DEFAULT_DB_URL = f"sqlite:///{PROJECT_ROOT / 'diagnostic.db'}"
DEFAULT_CATALOG_MUNICIPALITY = "SEOSAN"
DEFAULT_FRONTEND_DIST = str(PROJECT_ROOT / "frontend" / "dist")


def _parse_csv_env(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default

    items = [item.strip() for item in raw.split(",") if item.strip()]
    return items or default


def _parse_bool_env(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


class Settings(BaseModel):
    app_name: str = DEFAULT_APP_NAME
    db_url: str = DEFAULT_DB_URL
    cors_allow_origins: list[str] = Field(default_factory=lambda: list(DEFAULT_CORS_ALLOW_ORIGINS))
    catalog_municipality: str = DEFAULT_CATALOG_MUNICIPALITY
    demo_mode: bool = False
    frontend_dist: str = DEFAULT_FRONTEND_DIST


settings = Settings(
    app_name=os.getenv("APP_NAME", DEFAULT_APP_NAME),
    db_url=os.getenv("DB_URL") or DEFAULT_DB_URL,
    cors_allow_origins=_parse_csv_env("CORS_ALLOW_ORIGINS", DEFAULT_CORS_ALLOW_ORIGINS),
    catalog_municipality=os.getenv("CATALOG_MUNICIPALITY") or DEFAULT_CATALOG_MUNICIPALITY,
    demo_mode=_parse_bool_env("DEMO_MODE"),
    frontend_dist=os.getenv("FRONTEND_DIST") or DEFAULT_FRONTEND_DIST,
)
