"""The recruiter's list of interviews."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import store
from app.main import app
from app.schemas import InterviewRecord
from app.setup.listing import attention, list_rows
from tests.setup.test_samples import load

NOW = datetime(2030, 6, 1, 12, 0)


def make(id, name, status="invited", days_left=3, job="Junior Python Backend Developer\nmore text", save=False):
    record = InterviewRecord.model_validate(load("setup")).model_copy(update={
        "id": id, "token": f"token-{id}", "candidate_name": name,
        "candidate_email": f"{name.split()[0].lower()}@example.com",
        "status": status, "job_text": job, "deadline": NOW + timedelta(days=days_left),
    })
    if save:
        store.create(record.model_copy(update={"deadline": datetime.now() + timedelta(days=days_left)}))
    return record


@pytest.fixture
def client():
    return TestClient(app)


def test_newest_first_with_counts():
    records = [make("a", "Sara Example"), make("b", "Omar Sample", "done"), make("c", "Lina Test", "in_progress")]
    rows, counts = list_rows(records, now=NOW)
    assert [r["name"] for r in rows] == ["Lina Test", "Omar Sample", "Sara Example"]
    assert counts == {"all": 3, "invited": 1, "in_progress": 1, "done": 1, "sent": 0}
    assert rows[0]["job"] == "Junior Python Backend Developer"


def test_filter_by_status_keeps_all_counts():
    records = [make("a", "Sara Example"), make("b", "Omar Sample", "done")]
    rows, counts = list_rows(records, status="done", now=NOW)
    assert [r["name"] for r in rows] == ["Omar Sample"]
    assert counts["all"] == 2


def test_unknown_status_shows_everything():
    rows, _ = list_rows([make("a", "Sara Example")], status="nonsense", now=NOW)
    assert len(rows) == 1


@pytest.mark.parametrize("query, expected", [
    ("sara", ["Sara Example"]),
    ("OMAR@example", ["Omar Sample"]),
    ("data analyst", ["Omar Sample"]),
    ("sara analyst", []),  # every word must match
    ("", ["Omar Sample", "Sara Example"]),
])
def test_search_name_email_and_job(query, expected):
    records = [make("a", "Sara Example"), make("b", "Omar Sample", job="Data Analyst")]
    rows, _ = list_rows(records, query=query, now=NOW)
    assert [r["name"] for r in rows] == expected


@pytest.mark.parametrize("status, days_left, expected", [
    ("invited", 2, None),
    ("invited", -1, "Link expired"),
    ("in_progress", -1, "Not finished"),
    ("in_progress", 1, None),
    ("done", -1, None),
    ("sent", -5, None),
])
def test_what_needs_attention(status, days_left, expected):
    assert attention(make("a", "Sara Example", status, days_left), NOW) == expected


def test_page_lists_saved_interviews(client):
    make("a1a1a1", "Sara Example", save=True)
    make("b2b2b2", "Omar Sample", "done", save=True)
    page = client.get("/setup/interviews")
    assert page.status_code == 200
    assert "Sara Example" in page.text and "Omar Sample" in page.text
    assert 'href="/setup/interviews/a1a1a1"' in page.text


def test_page_filters_and_searches(client):
    make("a1a1a1", "Sara Example", save=True)
    make("b2b2b2", "Omar Sample", "done", save=True)
    assert "Sara Example" not in client.get("/setup/interviews?status=done").text
    assert "Omar Sample" not in client.get("/setup/interviews?q=sara").text


def test_empty_list_invites_to_create_one(client):
    assert "No interviews yet" in client.get("/setup/interviews").text


def test_no_match_message(client):
    make("a1a1a1", "Sara Example", save=True)
    assert "Nothing matches" in client.get("/setup/interviews?q=nobody").text


def test_every_recruiter_page_links_to_the_list(client):
    record = make("a1a1a1", "Sara Example", save=True)
    for path in ["/setup", f"/setup/interviews/{record.id}", f"/setup/interviews/{record.id}/edit"]:
        assert 'href="/setup/interviews"' in client.get(path).text
