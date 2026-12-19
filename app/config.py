"""Settings from the environment or .env. Defaults work for tests and CI."""

from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # hide_input_in_errors: a wrong setting must not print a key or password in the error
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    # used for links in emails, so it must be reachable from the candidate's device
    public_base_url: str = "http://localhost:8000"
    # cloudflared's metrics page; when set and the tunnel runs, links use the tunnel's address
    tunnel_metrics_url: str = ""
    # empty: recruiter pages only work on this computer. Set: they also work through the
    # tunnel for anyone who has this password (the browser asks for it)
    team_password: str = ""

    @field_validator("team_password")
    @classmethod
    def password_long_enough(cls, value: str) -> str:
        if value and len(value) < 12:
            raise ValueError("TEAM_PASSWORD must be at least 12 characters, or empty")
        return value

    llm_provider: Literal["fake", "groq", "ollama"] = "fake"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"

    db_path: str = "data/interviews.db"
    media_dir: str = "media"

    # defaults point to a local test mail server, so nothing reaches a real inbox
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "interviews@example.com"

    log_level: str = "INFO"


settings = Settings()
