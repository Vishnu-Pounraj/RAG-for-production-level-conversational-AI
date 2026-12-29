import logging
import os
import re
from typing import Any

import edge_tts

from . import constant as CONSTANT
from .views import get_groq_client

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 25 * 1024 * 1024  

LANGUAGE_VOICE_MAP = {

    "english": "en-US-AvaMultilingualNeural",
    "tanglish": "en-US-AvaMultilingualNeural",
    "hindi": "hi-IN-SwaraNeural",
    "tamil": "ta-IN-PallaviNeural",
    "telugu": "te-IN-ShrutiNeural",
    "kannada": "kn-IN-SapnaNeural",
    "malayalam": "ml-IN-SobhanaNeural",
    # "spanish": "es-ES-ElviraNeural",
    # "french": "fr-FR-DeniseNeural",
    # "german": "de-DE-KatjaNeural",
    # "arabic": "ar-SA-ZariyahNeural",
    # "portuguese": "pt-BR-FranciscaNeural",
    # "japanese": "ja-JP-NanamiNeural",
    # "chinese": "zh-CN-XiaoxiaoNeural",
}

_NAME_TO_ISO = {
    "english": "en",
    "tanglish": "ta-en",
    "hindi": "hi",
    "tamil": "ta",
    "telugu": "te",
    "kannada": "kn",
    "malayalam": "ml",
    # "spanish": "es",
    # "french": "fr",
    # "german": "de",
    # "arabic": "ar",
    # "portuguese": "pt",
    # "japanese": "ja",
    # "chinese": "zh",
}


def resolve_language_name(language: str | None) -> str:
    cleaned = re.sub(r"[^a-zA-Z\s-]", "", str(language or "")).strip().lower()
    if not cleaned or cleaned in {"auto", "none"}:
        return "English"
    return CONSTANT.SUPPORTED_LANGUAGE_MAP.get(cleaned, "English")


def resolve_voice(language: str | None) -> tuple[str, str]:
    """Return (canonical_language_name, edge_tts_neural_voice)."""
    canonical = resolve_language_name(language)
    voice = LANGUAGE_VOICE_MAP.get(canonical.lower(), LANGUAGE_VOICE_MAP["english"])
    return canonical, voice


def resolve_iso_hint(language: str | None) -> str | None:
    cleaned = re.sub(r"[^a-zA-Z\s-]", "", str(language or "")).strip().lower()
    if not cleaned or cleaned in {"auto", "none"}:
        return None
    canonical = CONSTANT.SUPPORTED_LANGUAGE_MAP.get(cleaned, cleaned)
    return _NAME_TO_ISO.get(canonical.lower())


def clean_text_for_speech(text: str) -> str:
    """Convert Markdown tutor prose into natural speakable text for TTS."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    # Summarize fenced code blocks cleanly instead of reading raw punctuation
    cleaned = re.sub(r"```[\s\S]*?```", " See the code example shown on screen. ", raw)
    # Remove source citation tags and trailing Sources lines
    cleaned = re.sub(r"(?im)^\s*(?:used\s+)?sources?\s*:.*$", "", cleaned)
    cleaned = re.sub(r"\[[^\]]*\bSource-\d+\b[^\]]*\]", "", cleaned)
    # Remove raw URLs and markdown links [label](url) -> label
    cleaned = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"https?://\S+", "", cleaned)
    # Strip markdown formatting tokens while preserving readable text
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"^\s{0,3}#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"[*_~]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:3000]


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str = "voice.webm",
    language_hint: str | None = None,
) -> dict[str, Any]:
    """Transcribe multilingual audio using Groq Whisper (whisper-large-v3-turbo)."""
    if not audio_bytes:
        raise ValueError("Audio file is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise ValueError("Audio file exceeds the 25 MB limit.")

    safe_name = os.path.basename(filename or "voice.webm") or "voice.webm"
    model = (os.getenv("GROQ_STT_MODEL") or "whisper-large-v3-turbo").strip()
    iso_hint = resolve_iso_hint(language_hint)

    kwargs: dict[str, Any] = {
        "file": (safe_name, audio_bytes),
        "model": model,
        "response_format": "verbose_json",
        "temperature": 0.0,
    }
    if iso_hint:
        kwargs["language"] = iso_hint

    client = get_groq_client()
    result = await client.audio.transcriptions.create(**kwargs)
    transcript = str(getattr(result, "text", "") or "").strip()
    raw_lang = str(getattr(result, "language", "") or "").strip().lower()

    canonical_lang = CONSTANT.SUPPORTED_LANGUAGE_MAP.get(raw_lang)
    if not canonical_lang and iso_hint:
        canonical_lang = resolve_language_name(language_hint)
    if not canonical_lang:
        canonical_lang = raw_lang.title() if raw_lang else "English"

    iso_code = _NAME_TO_ISO.get(canonical_lang.lower(), raw_lang[:2] if raw_lang else "en")
    return {
        "text": transcript,
        "language": canonical_lang,
        "language_code": iso_code,
        "model": model,
    }


async def synthesize_speech_bytes(text: str, language: str = "English") -> tuple[bytes, str, str]:
    """Synthesize natural multilingual speech MP3 bytes using edge-tts."""
    speakable = clean_text_for_speech(text)
    if not speakable:
        raise ValueError("No speakable text provided.")

    canonical_lang, voice = resolve_voice(language)
    communicate = edge_tts.Communicate(speakable, voice)
    chunks: list[bytes] = []
    async for event in communicate.stream():
        if event.get("type") == "audio" and event.get("data"):
            chunks.append(event["data"])

    audio_bytes = b"".join(chunks)
    if not audio_bytes:
        raise RuntimeError(f"TTS returned empty audio for voice '{voice}'.")
    return audio_bytes, canonical_lang, voice
