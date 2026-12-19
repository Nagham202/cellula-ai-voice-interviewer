"""Settings the recruiting team can change from the Settings page."""

import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import BaseModel, Field

from app.config import settings


class AutoInvite(BaseModel):
    enabled: bool = False
    min_score: int = Field(default=60, ge=0, le=100)


def _connect() -> sqlite3.Connection:
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, timeout=10)
    conn.execute("CREATE TABLE IF NOT EXISTS team_settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
    return conn


def load_auto_invite() -> AutoInvite:
    with closing(_connect()) as conn:
        row = conn.execute("SELECT value FROM team_settings WHERE name = 'auto_invite'").fetchone()
    return AutoInvite.model_validate_json(row[0]) if row else AutoInvite()


def save_auto_invite(value: AutoInvite) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT OR REPLACE INTO team_settings (name, value) VALUES ('auto_invite', ?)",
            (value.model_dump_json(),),
        )


def should_auto_invite(cv_score, rule: AutoInvite) -> bool:
    return rule.enabled and cv_score is not None and cv_score.score >= rule.min_score
