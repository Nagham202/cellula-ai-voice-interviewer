from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_defaults_use_fake_llm(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    settings = Settings(_env_file=None)  # don't read the local .env
    assert settings.llm_provider == "fake"


def test_environment_variable_overrides_default(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://abc.trycloudflare.com")
    assert Settings(_env_file=None).public_base_url == "https://abc.trycloudflare.com"


def test_unknown_llm_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "chatgpt")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_env_example_lists_every_setting():
    example = Path(".env.example").read_text()
    for name in Settings.model_fields:
        assert f"{name.upper()}=" in example, f"{name.upper()} missing from .env.example"
