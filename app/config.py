"""Settings from the environment or .env. Defaults work for tests and CI."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # used for links in emails, so it must be reachable from the candidate's device
    public_base_url: str = "http://localhost:8000"
    # cloudflared's metrics page; when set and the tunnel runs, links use the tunnel's address
    tunnel_metrics_url: str = ""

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
