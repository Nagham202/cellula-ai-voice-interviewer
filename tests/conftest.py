import pytest

from app.config import settings
from app.interview.settings import speech


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    # each test gets its own empty database, so tests never touch real data
    monkeypatch.setattr(settings, "db_path", str(tmp_path / "test.db"))
    monkeypatch.setattr(settings, "media_dir", str(tmp_path / "media"))
    monkeypatch.setattr(settings, "llm_provider", "fake")
    # a tunnel or team password in someone's .env must not change what the tests see
    monkeypatch.setattr(settings, "tunnel_metrics_url", "")
    monkeypatch.setattr(settings, "team_password", "")
    # same for a real mail login, or the email tests would expect Gmail
    monkeypatch.setattr(settings, "smtp_user", "")
    monkeypatch.setattr(settings, "smtp_password", "")
    # and fake speech, so no test downloads voices or calls Groq
    monkeypatch.setattr(speech, "stt_provider", "fake")
    monkeypatch.setattr(speech, "tts_provider", "fake")