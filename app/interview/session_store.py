"""The interview stage's own table: the conversation and how far the interview got.

The shared record (app/store.py) keeps only what the team needs from this stage:
questions, answers and status. What only the Interviewer needs is kept here,
so this stage never changes another stage's data."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from app.config import settings


def connect():
    """Open the same database file as the shared store, and make our table if it is not there yet."""
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    # isolation_level=None: every command is saved right away (autocommit)
    conn = sqlite3.connect(settings.db_path, timeout=10, isolation_level=None)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS interview_sessions ("
        " interview_id TEXT PRIMARY KEY,"
        " data TEXT NOT NULL)"
    )
    return conn


def load_session(interview_id):
    """Return this interview's conversation and progress as a dict,
    or None if the interview has not started yet."""
    with closing(connect()) as conn:
        row = conn.execute(
            "SELECT data FROM interview_sessions WHERE interview_id = ?", (interview_id,)
        ).fetchone()
    if row is None:
        return None
    return json.loads(row[0])


def save_session(interview_id, session):
    """Save this interview's conversation and progress, replacing the old copy."""
    with closing(connect()) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO interview_sessions (interview_id, data) VALUES (?, ?)",
            (interview_id, json.dumps(session)),
        )