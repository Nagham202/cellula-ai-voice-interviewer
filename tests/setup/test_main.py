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


def test_language_switch_sets_cookie_and_returns_to_local_path():
    test_client = TestClient(app)
    response = test_client.post(
        "/language",
        data={"language": "ar", "next": "/setup/interviews?status=done"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/setup/interviews?status=done"
    assert test_client.get("/setup").text.find("مقابلة جديدة") >= 0


def test_language_switch_rejects_unsupported_language_and_external_redirect():
    test_client = TestClient(app)
    unsupported = test_client.post("/language", data={"language": "fr"})
    external = test_client.post(
        "/language",
        data={"language": "ar", "next": "https://example.com"},
    )
    assert unsupported.status_code == 400
    assert external.status_code == 400
