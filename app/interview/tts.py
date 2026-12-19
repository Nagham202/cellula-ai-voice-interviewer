"""Text to speech: the interviewer's words become a wav file, with Piper.
TTS_PROVIDER in .env chooses how:
  piper - real voices, made on this computer
  fake  - a short silence, for tests, so no voice files are needed"""
import hashlib
import logging
import wave
from functools import cache
from pathlib import Path

from langsmith import traceable
from piper_tts import PiperVoice
from piper_tts.config import SynthesisConfig
from piper_tts.download_voices import download_voice

from app.config import settings
from app.interview.settings import speech

logger = logging.getLogger(__name__)

VOICE_NAMES = {
    ("en", "female"): "en_US-amy-medium",
    ("en", "male"): "en_US-ryan-medium",
    ("ar", "female"): "ar_JO-kareem-medium",
    ("ar", "male"): "ar_JO-kareem-medium",
}

# A little slower than normal, easier for non-native listeners.
# Ryan speaks faster than Amy, so he needs a bigger value.
SPEEDS = {
    "female": SynthesisConfig(length_scale=1.05),
    "male": SynthesisConfig(length_scale=1.55),
}

# Silence before the first word, so the first word is never cut
# while the speakers or headphones are waking up.
LEADING_SILENCE = 0.4  # seconds


@cache
def load_voice(voice, language="en"):
    """Load a voice the first time it is needed, and keep it for the whole run.
    If its files are not here yet, download them once from Piper's official voices."""
    folder = Path(speech.models_dir)
    name = VOICE_NAMES[(language, voice)]
    model_file = folder / f"{name}.onnx"
    if not model_file.exists():
        logger.info("Downloading the %s voice (%s). This happens only once.", voice, name)
        folder.mkdir(parents=True, exist_ok=True)
        download_voice(name, folder)
    return PiperVoice.load(model_file)


@traceable(run_type="tool", name="text_to_speech")
def speak(text, voice="female", language="en"):
    """Turn text into a wav file and return its path, like media/tts/1a2b3c4d5e6f7a8b.wav.
    The same text, voice and speed reuse the file that was made before."""
    speed = SPEEDS[voice]
    key = hashlib.sha256(
        f"{speech.tts_provider}:{language}:{voice}:{speed.length_scale}:{LEADING_SILENCE}:{text}".encode()
    ).hexdigest()[:16]
    path = Path(settings.media_dir) / "tts" / f"{key}.wav"

    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary name first, so a half-written file is never reused
        temp_path = path.with_suffix(".part")
        if speech.tts_provider == "fake":
            write_silence(temp_path)
        else:
            write_voice(temp_path, text, voice, language)
        temp_path.replace(path)

    # The app serves settings.media_dir at /media, so this is also the file's web address
    return f"media/tts/{key}.wav"


def write_voice(path, text, voice, language="en"):
    piper_voice = load_voice(voice, language)
    sample_rate = piper_voice.config.sample_rate
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setframerate(sample_rate)
        wav_file.setsampwidth(2)  # 16-bit sound
        wav_file.setnchannels(1)  # one channel (mono)
        wav_file.writeframes(bytes(int(sample_rate * LEADING_SILENCE) * 2))
        piper_voice.synthesize_wav(text, wav_file, syn_config=SPEEDS[voice], set_wav_format=False)


def write_silence(path):
    """Half a second of silence: a real wav file, so the page can still play it."""
    sample_rate = 22050
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setframerate(sample_rate)
        wav_file.setsampwidth(2)
        wav_file.setnchannels(1)
        wav_file.writeframes(bytes(sample_rate))  # 2 bytes per sample, so 0.5 seconds