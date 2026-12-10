"""LLM calls for all agents. LLM_PROVIDER picks fake, groq or ollama.

The fake returns samples/fake_llm/<task>.json.
"""

import json
import logging
from pathlib import Path

from app.config import settings

log = logging.getLogger(__name__)

FAKE_DIR = Path(__file__).parent.parent / "samples" / "fake_llm"


class LLMError(Exception):
    """The LLM replied with something we can't use."""


class LLMUnavailableError(LLMError):
    """The LLM can't be reached. The API turns this into a 503."""


def ask_llm(prompt: str, task: str, system: str = "") -> str:
    provider = settings.llm_provider
    log.info("LLM call: provider=%s task=%s", provider, task)
    if provider == "fake":
        return _ask_fake(task)
    if provider == "groq":
        return _ask_groq(prompt, system)
    return _ask_ollama(prompt, system)


def ask_llm_json(prompt: str, task: str, system: str = ""):
    """Returns parsed JSON. If the reply isn't valid JSON, asks one more time."""
    for attempt in (1, 2):
        reply = ask_llm(prompt, task, system)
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


def _ask_fake(task: str) -> str:
    path = FAKE_DIR / f"{task}.json"
    if not path.exists():
        raise LLMError(f"No fake reply for task '{task}'. Add {path.name} to samples/fake_llm/")
    return path.read_text()


def _ask_groq(prompt: str, system: str) -> str:
    raise LLMUnavailableError("Groq is not connected yet (Day 2). Use LLM_PROVIDER=fake.")


def _ask_ollama(prompt: str, system: str) -> str:
    raise LLMUnavailableError("Ollama is not connected yet (Day 2). Use LLM_PROVIDER=fake.")
