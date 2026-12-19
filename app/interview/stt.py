"""Speech to text: the candidate's recording becomes text.
STT_PROVIDER in .env chooses where it runs:
  groq  - Whisper on Groq's servers, about one second for each answer
  local - faster-whisper on this computer, private but slow on a small laptop
  fake  - the same sentence every time, for tests and for running with no keys"""
import logging
from functools import cache
from pathlib import Path

import av
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from faster_whisper.vad import get_speech_timestamps
from groq import Groq
from langsmith import traceable

from app.config import settings
from app.interview.settings import speech

logger = logging.getLogger(__name__)

FAKE_TEXT = "I built a small web app with Python and FastAPI, and I wrote tests for it."
FAKE_TEXT_AR = "أنشأت تطبيق ويب صغيرًا باستخدام Python وFastAPI وكتبت اختبارات له."


@cache
def groq_client():
    """Made the first time it is needed, then kept for the whole run."""
    return Groq(api_key=settings.groq_api_key)


@cache
def local_model(language):
    """Loaded the first time it is needed, then kept for the whole run.
    The model is downloaded once into the models folder."""
    model_name = "small.en" if language == "en" else "small"
    return WhisperModel(model_name, device="cpu", compute_type="int8", download_root=speech.models_dir)


def has_speech(audio_path):
    """True if someone speaks in the recording. Whisper tends to invent words
    such as "Thank you." for silence, so we check before sending it."""
    try:
        audio = decode_audio(str(audio_path))
    except av.error.FFmpegError as error:
        # an empty or cut-off upload: treat it as silence, so the interviewer asks again
        logger.warning("Could not read the recording %s: %s", audio_path, error)
        return False
    return len(get_speech_timestamps(audio)) > 0


@traceable(run_type="tool", name="speech_to_text")
def transcribe(audio_path, question=None, language="en"):
    """Turn the candidate's recorded answer into text.
    The question is given as context, so technical words come out right."""
    if speech.stt_provider == "fake":
        return FAKE_TEXT_AR if language == "ar" else FAKE_TEXT
    if not has_speech(audio_path):
        return ""

    if speech.stt_provider == "groq":
        with open(audio_path, "rb") as f:
            result = groq_client().audio.transcriptions.create(
                file=(Path(audio_path).name, f.read()),
                model="whisper-large-v3-turbo",
                language=language,
                prompt=question or "",
                temperature=0,
            )
        return result.text.strip()

    segments, info = local_model(language).transcribe(
        str(audio_path),
        language=language,
        initial_prompt=question,
        vad_filter=True,
        beam_size=1,
    )
    parts = []
    for segment in segments:
        parts.append(segment.text.strip())
    return " ".join(parts)