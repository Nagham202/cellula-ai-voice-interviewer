"""LLM calls for all agents. LLM_PROVIDER picks fake, groq or ollama.

The fake returns samples/fake_llm/<task>.json.
"""

import json
import logging
import time
from pathlib import Path

import httpx

from app.config import settings

log = logging.getLogger(__name__)

FAKE_DIR = Path(__file__).parent.parent / "samples" / "fake_llm"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
TEMPERATURE = 0.4
GROQ_TIMEOUT = 30
OLLAMA_TIMEOUT = 120  # the first call is slow while the model loads into memory


class LLMError(Exception):
    """The LLM replied with something we can't use."""


class LLMUnavailableError(LLMError):
    """The LLM can't be reached. The API turns this into a 503."""


def ask_llm(prompt: str, task: str, system: str = "", json_mode: bool = False) -> str:
    provider = settings.llm_provider
    start = time.monotonic()
    if provider == "fake":
        reply = _ask_fake(task, system)
    elif provider == "groq":
        reply = _ask_groq(prompt, system, json_mode)
    else:
        reply = _ask_ollama(prompt, system, json_mode)
    log.info("LLM call: provider=%s task=%s took %.1fs", provider, task, time.monotonic() - start)
    return reply


def ask_llm_json(prompt: str, task: str, system: str = ""):
    """Returns parsed JSON. If the reply isn't valid JSON, asks one more time."""
    for attempt in (1, 2):
        reply = ask_llm(prompt, task, system, True)
        try:
            return json.loads(_strip_code_fence(reply))
        except json.JSONDecodeError:
            log.warning("Broken JSON from LLM (task=%s, attempt %d)", task, attempt)
            prompt += "\n\nYour last reply was not valid JSON. Reply with JSON only."
    raise LLMError(f"LLM did not return valid JSON for task '{task}'")


def _strip_code_fence(text: str) -> str:
    # models often wrap JSON in ```json ... ```
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


def _ask_fake(task: str, system: str = "") -> str:
    language_suffix = "_ar" if "<output_language>ar</output_language>" in system else ""
    localized_path = FAKE_DIR / f"{task}{language_suffix}.json"
    if language_suffix and not localized_path.exists():
        raise LLMError(f"No Arabic fake reply for task '{task}'. Add {localized_path.name} to samples/fake_llm/")
    path = localized_path if language_suffix else FAKE_DIR / f"{task}.json"
    if not path.exists():
        raise LLMError(f"No fake reply for task '{task}'. Add {path.name} to samples/fake_llm/")
    return path.read_text(encoding="utf-8")


def _messages(prompt: str, system: str) -> list[dict]:
    messages = [{"role": "system", "content": system}] if system else []
    return messages + [{"role": "user", "content": prompt}]


def _ask_groq(prompt: str, system: str, json_mode: bool) -> str:
    if not settings.groq_api_key:
        raise LLMUnavailableError("GROQ_API_KEY is empty. Add your key to .env.")
    body = {
        "model": settings.groq_model,
        "messages": _messages(prompt, system),
        "temperature": TEMPERATURE,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    response = _post(GROQ_URL, body, GROQ_TIMEOUT, "Groq",
                     headers={"Authorization": f"Bearer {settings.groq_api_key}"})
    if response.status_code == 400 and "json_validate_failed" in response.text:
        # the model wrote broken JSON and Groq refused to pass it on.
        # Return it anyway so ask_llm_json retries as usual.
        return response.json().get("error", {}).get("failed_generation", "")
    _check_status(response, "Groq")
    return response.json()["choices"][0]["message"]["content"] or ""


def _ask_ollama(prompt: str, system: str, json_mode: bool) -> str:
    body = {
        "model": settings.ollama_model,
        "messages": _messages(prompt, system),
        "stream": False,
        # the default context is too short for a job description plus a CV
        "options": {"temperature": TEMPERATURE, "num_ctx": 8192},
    }
    if json_mode:
        body["format"] = "json"

    url = settings.ollama_base_url.rstrip("/") + "/api/chat"
    response = _post(url, body, OLLAMA_TIMEOUT, "Ollama")
    if response.status_code == 404:
        raise LLMUnavailableError(
            f"Ollama has no model '{settings.ollama_model}'. Run: ollama pull {settings.ollama_model}"
        )
    _check_status(response, "Ollama")
    return response.json()["message"]["content"]


def _post(url: str, body: dict, timeout: float, name: str, headers: dict | None = None) -> httpx.Response:
    try:
        return httpx.post(url, json=body, headers=headers, timeout=timeout)
    except httpx.TimeoutException:
        raise LLMUnavailableError(f"{name} took longer than {timeout}s to answer")
    except httpx.HTTPError as e:
        raise LLMUnavailableError(f"Can't reach {name}: {e}")


def _check_status(response: httpx.Response, name: str) -> None:
    code = response.status_code
    if code == 200:
        return
    if code == 401:
        raise LLMUnavailableError(f"{name} rejected the API key. Check it in .env.")
    if code == 404:
        raise LLMUnavailableError(f"{name} doesn't know this model. Check the model name in .env.")
    if code == 429:
        raise LLMUnavailableError(f"{name} rate limit reached. Wait a minute and try again.")
    if code >= 500:
        raise LLMUnavailableError(f"{name} is having problems (HTTP {code})")
    # any other 4xx means our request itself is wrong
    raise LLMError(f"{name} refused the request (HTTP {code}): {response.text[:300]}")
