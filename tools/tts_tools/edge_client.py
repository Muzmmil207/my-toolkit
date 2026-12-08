import asyncio
import re
from typing import Any

# Edge ShortNames look like "en-US-JennyNeural"; ElevenLabs ids never do.
EDGE_VOICE_PATTERN = re.compile(r"^[a-z]{2,}-[A-Z]{2,}-.+Neural$")
DEFAULT_EDGE_VOICE_ID = "en-US-JennyNeural"

# Default curated popular neural voices for instant UI display
DEFAULT_EDGE_VOICES = [
    {"voice_id": "en-US-GuyNeural", "name": "Guy (US, Male)", "locale": "en-US", "gender": "Male"},
    {"voice_id": "en-US-JennyNeural", "name": "Jenny (US, Female)", "locale": "en-US", "gender": "Female"},
    {"voice_id": "en-US-AriaNeural", "name": "Aria (US, Female)", "locale": "en-US", "gender": "Female"},
    {"voice_id": "en-GB-SoniaNeural", "name": "Sonia (UK, Female)", "locale": "en-GB", "gender": "Female"},
    {"voice_id": "en-GB-RyanNeural", "name": "Ryan (UK, Male)", "locale": "en-GB", "gender": "Male"},
    {"voice_id": "en-AU-NatashaNeural", "name": "Natasha (Australia, Female)", "locale": "en-AU", "gender": "Female"},
    {"voice_id": "de-DE-KatjaNeural", "name": "Katja (Germany, Female)", "locale": "de-DE", "gender": "Female"},
    {"voice_id": "fr-FR-DeniseNeural", "name": "Denise (France, Female)", "locale": "fr-FR", "gender": "Female"},
    {"voice_id": "es-ES-AlvaroNeural", "name": "Alvaro (Spain, Male)", "locale": "es-ES", "gender": "Male"},
    {"voice_id": "it-IT-ElsaNeural", "name": "Elsa (Italy, Female)", "locale": "it-IT", "gender": "Female"},
    {"voice_id": "ja-JP-NanamiNeural", "name": "Nanami (Japan, Female)", "locale": "ja-JP", "gender": "Female"},
]


class EdgeTTSError(Exception):
    """Exception raised when Edge-TTS synthesis fails."""
    pass


def get_default_voices() -> list[dict[str, Any]]:
    """Return fallback list of popular Microsoft Edge neural voices."""
    return list(DEFAULT_EDGE_VOICES)


def resolve_voice_id(voice_id: str | None) -> str:
    """Return a usable Edge voice id, falling back to Jenny for non-Edge ids."""
    return voice_id if voice_id and EDGE_VOICE_PATTERN.match(voice_id) else DEFAULT_EDGE_VOICE_ID


async def _async_fetch_voices() -> list[dict[str, Any]]:
    import edge_tts
    voices = await edge_tts.list_voices()
    formatted = []
    for v in voices:
        formatted.append({
            "voice_id": v.get("ShortName"),
            "name": f"{v.get('FriendlyName', v.get('ShortName'))}",
            "locale": v.get("Locale", ""),
            "gender": v.get("Gender", ""),
        })
    return formatted


def fetch_voices() -> list[dict[str, Any]]:
    """Synchronously fetch all available Microsoft Edge neural voices."""
    try:
        return asyncio.run(_async_fetch_voices())
    except Exception:
        return get_default_voices()


async def _async_synthesize(
    text: str,
    voice_id: str,
    rate: str = "+0%",
    pitch: str = "+0Hz",
    volume: str = "+0%",
) -> bytes:
    import edge_tts
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice_id,
        rate=rate,
        pitch=pitch,
        volume=volume,
    )
    chunks = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    if not chunks:
        raise EdgeTTSError("No audio data returned from Edge-TTS service.")
    return b"".join(chunks)


def synthesize_speech(
    text: str,
    voice_id: str = "en-US-JennyNeural",
    rate: str = "+0%",
    pitch: str = "+0Hz",
    volume: str = "+0%",
) -> bytes:
    """
    Synchronously synthesize text to MP3 audio bytes using Microsoft Edge TTS.
    """
    if not text or not text.strip():
        raise ValueError("Text cannot be empty.")

    try:
        return asyncio.run(_async_synthesize(
            text=text,
            voice_id=resolve_voice_id(voice_id),
            rate=rate or "+0%",
            pitch=pitch or "+0Hz",
            volume=volume or "+0%",
        ))
    except Exception as exc:
        raise EdgeTTSError(f"Edge-TTS synthesis error: {exc}") from exc
