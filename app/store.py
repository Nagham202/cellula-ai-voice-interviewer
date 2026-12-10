"""Interview records in SQLite, one JSON document per interview."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic_core import to_jsonable_python

from app.config import settings
from app.schemas import InterviewRecord


def _connect() -> sqlite3.Connection:
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    # isolation_level=None so we control transactions ourselves (see update_fields)
    conn = sqlite3.connect(settings.db_path, timeout=10, isolation_level=None)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS interviews ("
        " id TEXT PRIMARY KEY,"
        " token TEXT UNIQUE NOT NULL,"
        " data TEXT NOT NULL)"
    )
    return conn


def create(record: InterviewRecord) -> None:
    with closing(_connect()) as conn:
        conn.execute(
            "INSERT INTO interviews (id, token, data) VALUES (?, ?, ?)",
            (record.id, record.token, record.model_dump_json()),
        )


def get(interview_id: str) -> InterviewRecord | None:
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT data FROM interviews WHERE id = ?", (interview_id,)
        ).fetchone()
    return InterviewRecord.model_validate_json(row[0]) if row else None


def get_by_token(token: str) -> InterviewRecord | None:
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT data FROM interviews WHERE token = ?", (token,)
        ).fetchone()
    return InterviewRecord.model_validate_json(row[0]) if row else None


def list_all() -> list[InterviewRecord]:
    with closing(_connect()) as conn:
        rows = conn.execute("SELECT data FROM interviews ORDER BY rowid").fetchall()
    return [InterviewRecord.model_validate_json(row[0]) for row in rows]


def update_fields(interview_id: str, changes: dict) -> InterviewRecord:
    """Save only the given fields, on top of the latest saved copy.

    Stages should use this instead of saving the whole record, so one stage
    can't wipe out another stage's newer data with an old copy.
    """
    unknown = set(changes) - set(InterviewRecord.model_fields)
    if unknown:
        raise ValueError(f"Unknown fields: {unknown}")
    if "id" in changes or "token" in changes:
        raise ValueError("id and token can't be changed")

    conn = _connect()
    try:
        # take the write lock before reading, so nobody can save in between
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT data FROM interviews WHERE id = ?", (interview_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"No interview with id {interview_id}")

        data = json.loads(row[0])
        data.update(to_jsonable_python(changes))
        record = InterviewRecord.model_validate(data)

        conn.execute(
            "UPDATE interviews SET data = ? WHERE id = ?",
            (record.model_dump_json(), interview_id),
        )
        conn.execute("COMMIT")
        return record
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
