import wave
from types import SimpleNamespace
from pathlib import Path

from app.config import settings
from app.interview import stt
from app.interview.stt import FAKE_TEXT, FAKE_TEXT_AR, has_speech, transcribe
from app.interview.tts import speak


def make_silent_wav(path, seconds=1.0, sample_rate=16000):
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setframerate(sample_rate)
        wav_file.setsampwidth(2)
        wav_file.setnchannels(1)
        wav_file.writeframes(bytes(int(sample_rate * seconds) * 2))


def saved_file(web_path):
    # "media/tts/abc.wav" is saved in settings.media_dir/tts/abc.wav
    return Path(settings.media_dir) / Path(web_path).relative_to("media")


def test_speak_makes_a_wav_file():
    web_path = speak("Hello, and welcome to your interview.", "female")
    assert web_path.startswith("media/tts/") and web_path.endswith(".wav")
    with wave.open(str(saved_file(web_path))) as wav_file:
        assert wav_file.getnframes() > 0


def test_same_text_and_voice_reuse_the_file():
    first = speak("Tell me about a project.", "female")
    again = speak("Tell me about a project.", "female")
    other_voice = speak("Tell me about a project.", "male")
    arabic = speak("Tell me about a project.", "male", "ar")
    other_text = speak("Tell me about a tool.", "female")
    assert first == again
    assert len({first, other_voice, arabic, other_text}) == 4


def test_silence_has_no_speech(tmp_path):
    silent = tmp_path / "silent.wav"
    make_silent_wav(silent)
    assert has_speech(silent) is False


def test_fake_speech_to_text_gives_a_sentence(tmp_path):
    silent = tmp_path / "answer.wav"
    make_silent_wav(silent)
    assert transcribe(silent, "Tell me about a project.") == FAKE_TEXT


def test_fake_speech_to_text_uses_arabic_for_arabic_interviews(tmp_path):
    silent = tmp_path / "answer.wav"
    make_silent_wav(silent)
    assert transcribe(silent, "Tell me about a project.", "ar") == FAKE_TEXT_AR


def test_groq_transcription_uses_saved_interview_language(tmp_path, monkeypatch):
    audio = tmp_path / "answer.webm"
    audio.write_bytes(b"recorded audio")
    captured = {}

    def create(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(text="إجابة")

    monkeypatch.setattr(stt.speech, "stt_provider", "groq")
    monkeypatch.setattr(stt, "has_speech", lambda _path: True)
    monkeypatch.setattr(stt, "groq_client", lambda: SimpleNamespace(
        audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create))
    ))

    assert transcribe(audio, "السؤال", "ar") == "إجابة"
    assert captured["language"] == "ar"