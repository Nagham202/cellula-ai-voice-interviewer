"""Groq and Ollama calls, with httpx.post replaced so nothing goes online."""

import httpx
import pytest

from app import llm
from app.config import settings


class FakePost:
    """Stands in for httpx.post: records what was sent, returns a set reply."""

    def __init__(self, status=200, json=None, error=None):
        self.status, self.json, self.error = status, json, error
        self.calls = []

    def __call__(self, url, json, headers=None, timeout=None):
        self.calls.append({"url": url, "body": json, "headers": headers or {}})
        if self.error:
            raise self.error
        return httpx.Response(self.status, json=self.json, request=httpx.Request("POST", url))


def groq_reply(text):
    return {"choices": [{"message": {"content": text}}]}


def ollama_reply(text):
    return {"message": {"role": "assistant", "content": text}}


@pytest.fixture
def groq(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "groq_model", "test-model")


@pytest.fixture
def ollama(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "ollama_base_url", "http://ollama-test:11434/")
    monkeypatch.setattr(settings, "ollama_model", "test-model")


def test_groq_request_and_reply(groq, monkeypatch):
    post = FakePost(json=groq_reply('{"score": 4}'))
    monkeypatch.setattr(llm.httpx, "post", post)

    assert llm.ask_llm_json("Rate it. Reply in JSON.", task="score", system="Be fair.") == {"score": 4}

    sent = post.calls[0]
    assert sent["url"] == llm.GROQ_URL
    assert sent["headers"]["Authorization"] == "Bearer test-key"
    assert sent["body"]["model"] == "test-model"
    assert sent["body"]["messages"] == [
        {"role": "system", "content": "Be fair."},
        {"role": "user", "content": "Rate it. Reply in JSON."},
    ]
    assert sent["body"]["response_format"] == {"type": "json_object"}


def test_groq_plain_text_has_no_json_mode(groq, monkeypatch):
    post = FakePost(json=groq_reply("Hello"))
    monkeypatch.setattr(llm.httpx, "post", post)

    assert llm.ask_llm("Say hello", task="any") == "Hello"
    assert "response_format" not in post.calls[0]["body"]
    assert post.calls[0]["body"]["messages"] == [{"role": "user", "content": "Say hello"}]


def test_ollama_request_and_reply(ollama, monkeypatch):
    post = FakePost(json=ollama_reply('{"score": 2}'))
    monkeypatch.setattr(llm.httpx, "post", post)

    assert llm.ask_llm_json("Rate it", task="score") == {"score": 2}

    sent = post.calls[0]
    assert sent["url"] == "http://ollama-test:11434/api/chat"
    assert sent["body"]["model"] == "test-model"
    assert sent["body"]["stream"] is False
    assert sent["body"]["format"] == "json"


def test_groq_without_key_fails_before_calling(groq, monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "")
    post = FakePost()
    monkeypatch.setattr(llm.httpx, "post", post)

    with pytest.raises(llm.LLMUnavailableError, match="GROQ_API_KEY"):
        llm.ask_llm("hi", task="any")
    assert post.calls == []


@pytest.mark.parametrize("provider", ["groq", "ollama"])
@pytest.mark.parametrize("error", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow")])
def test_service_down_is_unavailable(provider, error, request, monkeypatch):
    request.getfixturevalue(provider)
    monkeypatch.setattr(llm.httpx, "post", FakePost(error=error))
    with pytest.raises(llm.LLMUnavailableError):
        llm.ask_llm("hi", task="any")


@pytest.mark.parametrize("status, message", [
    (401, "API key"),
    (404, "model"),
    (429, "rate limit"),
    (503, "problems"),
])
def test_groq_error_codes_are_unavailable(groq, monkeypatch, status, message):
    monkeypatch.setattr(llm.httpx, "post", FakePost(status=status, json={"error": {}}))
    with pytest.raises(llm.LLMUnavailableError, match=message):
        llm.ask_llm("hi", task="any")


def test_bad_request_is_llm_error_not_unavailable(groq, monkeypatch):
    monkeypatch.setattr(llm.httpx, "post", FakePost(status=400, json={"error": {"message": "bad"}}))
    with pytest.raises(llm.LLMError) as caught:
        llm.ask_llm("hi", task="any")
    assert not isinstance(caught.value, llm.LLMUnavailableError)


def test_ollama_missing_model_says_how_to_get_it(ollama, monkeypatch):
    monkeypatch.setattr(llm.httpx, "post", FakePost(status=404, json={"error": "model not found"}))
    with pytest.raises(llm.LLMUnavailableError, match="ollama pull test-model"):
        llm.ask_llm("hi", task="any")


def test_groq_json_validate_failed_is_asked_again(groq, monkeypatch):
    replies = iter([
        httpx.Response(400, json={"error": {"code": "json_validate_failed", "failed_generation": "{oops"}}),
        httpx.Response(200, json=groq_reply('{"score": 5}')),
    ])
    monkeypatch.setattr(llm.httpx, "post", lambda *args, **kwargs: next(replies))
    assert llm.ask_llm_json("Reply in JSON", task="score") == {"score": 5}


def test_recruiter_page_shows_friendly_error_when_groq_is_down(groq, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    monkeypatch.setattr(llm.httpx, "post", FakePost(error=httpx.ConnectError("no internet")))
    form = {
        "candidate_name": "Sara Example",
        "candidate_email": "sara@example.com",
        "voice": "female",
        "deadline": "2099-01-01T12:00",
        "job_text": "Python developer",
        "cv_text": "Knows Python",
    }
    response = TestClient(app).post("/setup/interviews", data=form)
    assert response.status_code == 503
    assert "not available right now" in response.text
