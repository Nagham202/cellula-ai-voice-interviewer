import pytest

from app.interview.settings import speech


@pytest.fixture(autouse=True)
def fake_speech(monkeypatch):
    # interview tests never download voices or call Groq
    monkeypatch.setattr(speech, "stt_provider", "fake")
    monkeypatch.setattr(speech, "tts_provider", "fake")