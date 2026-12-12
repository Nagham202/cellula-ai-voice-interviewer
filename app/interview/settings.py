"""Speech settings for the interview stage, from the environment or .env.
The team's shared settings (LLM, database, media folder) stay in app/config.py."""
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class SpeechSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # groq: fast, needs GROQ_API_KEY. local: faster-whisper on this computer, private but slow.
    # fake: the same sentence every time, so the app runs with no keys, like LLM_PROVIDER=fake.
    stt_provider: Literal["fake", "groq", "local"] = "fake"

    # piper: real voices. fake: a short silence, for tests.
    tts_provider: Literal["piper", "fake"] = "piper"

    # Piper voices and the local Whisper model are downloaded here the first time.
    # data/ is never committed, and in Docker it is kept on a volume.
    models_dir: str = "data/speech_models"


speech = SpeechSettings()