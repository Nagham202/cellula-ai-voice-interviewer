from fastapi.testclient import TestClient

from app.llm import LLMError, LLMUnavailableError
from app.main import app

client = TestClient(app)


@app.get("/_test/llm-down")
def _llm_down():
    raise LLMUnavailableError("Ollama is not running.")


@app.get("/_test/llm-bad-json")
def _llm_bad_json():
    raise LLMError("LLM did not return valid JSON for task 'questions'")


def test_health_is_ok_and_shows_provider():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "llm_provider": "fake"}


def test_llm_down_returns_503_with_clear_message():
    response = client.get("/_test/llm-down")
    assert response.status_code == 503
    assert "not available" in response.json()["detail"]


def test_llm_bad_reply_returns_502():
    response = client.get("/_test/llm-bad-json")
    assert response.status_code == 502
