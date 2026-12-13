"""The optional tunnel: which pages work from outside, and which address links use."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app import tunnel
from app.config import settings
from app.main import app

THROUGH_TUNNEL = {"cf-ray": "8f1a2b3c4d5e6f70-FRA"}


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    monkeypatch.setattr(tunnel, "_cache", {"url": None, "checked_at": 0.0})


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.parametrize("path", ["/setup", "/setup/interviews/a1b2c3", "/docs", "/openapi.json", "/review"])
def test_recruiter_pages_are_blocked_through_the_tunnel(client, path):
    response = client.get(path, headers=THROUGH_TUNNEL)
    assert response.status_code == 403


def test_creating_an_interview_is_blocked_through_the_tunnel(client):
    response = client.post("/setup/interviews", data={"candidate_name": "x"}, headers=THROUGH_TUNNEL)
    assert response.status_code == 403


@pytest.mark.parametrize("path", ["/health", "/interview/some-token", "/static/setup/style.css"])
def test_candidate_parts_work_through_the_tunnel(client, path):
    assert client.get(path, headers=THROUGH_TUNNEL).status_code == 200


def test_recruiter_pages_still_work_locally(client):
    assert client.get("/setup").status_code == 200


def fake_metrics(monkeypatch, hostname=None, error=None):
    calls = []

    def get(url, timeout=None):
        calls.append(url)
        if error:
            raise error
        return httpx.Response(200, json={"hostname": hostname}, request=httpx.Request("GET", url))

    monkeypatch.setattr(tunnel.httpx, "get", get)
    return calls


def test_links_use_the_tunnel_address(monkeypatch):
    monkeypatch.setattr(settings, "tunnel_metrics_url", "http://tunnel:2000")
    calls = fake_metrics(monkeypatch, hostname="calm-river-sky.trycloudflare.com")

    assert tunnel.public_base_url() == "https://calm-river-sky.trycloudflare.com"
    assert calls == ["http://tunnel:2000/quicktunnel"]


def test_no_tunnel_falls_back_to_public_base_url(monkeypatch):
    monkeypatch.setattr(settings, "tunnel_metrics_url", "http://tunnel:2000")
    monkeypatch.setattr(settings, "public_base_url", "http://localhost:8000/")
    fake_metrics(monkeypatch, error=httpx.ConnectError("no tunnel"))

    assert tunnel.public_base_url() == "http://localhost:8000"


def test_without_the_setting_the_tunnel_is_never_asked(monkeypatch):
    monkeypatch.setattr(settings, "tunnel_metrics_url", "")
    calls = fake_metrics(monkeypatch, hostname="x.trycloudflare.com")

    assert tunnel.public_base_url() == settings.public_base_url.rstrip("/")
    assert calls == []


def test_address_is_asked_again_after_a_while(monkeypatch):
    # a restarted tunnel has a new address, so an old one must not stick
    monkeypatch.setattr(settings, "tunnel_metrics_url", "http://tunnel:2000")
    clock = [1000.0]
    monkeypatch.setattr(tunnel.time, "monotonic", lambda: clock[0])

    calls = fake_metrics(monkeypatch, hostname="first.trycloudflare.com")
    assert tunnel.public_base_url() == "https://first.trycloudflare.com"
    clock[0] += 5
    assert tunnel.public_base_url() == "https://first.trycloudflare.com"
    assert len(calls) == 1

    fake_metrics(monkeypatch, hostname="second.trycloudflare.com")
    clock[0] += tunnel.CHECK_AGAIN_AFTER
    assert tunnel.public_base_url() == "https://second.trycloudflare.com"


def test_invitation_link_uses_the_tunnel(monkeypatch, client):
    from app import store
    from app.schemas import InterviewRecord
    from tests.setup.test_samples import load

    monkeypatch.setattr(settings, "tunnel_metrics_url", "http://tunnel:2000")
    fake_metrics(monkeypatch, hostname="calm-river-sky.trycloudflare.com")
    record = InterviewRecord.model_validate(load("setup"))
    store.create(record)

    page = client.get(f"/setup/interviews/{record.id}")
    assert f"https://calm-river-sky.trycloudflare.com/interview/{record.token}" in page.text
