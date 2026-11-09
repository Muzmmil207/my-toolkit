import json
import urllib.error
import urllib.request
from typing import Any


ELEVENLABS_API_BASE = "https://api.elevenlabs.io/v1"
DEFAULT_TIMEOUT_SECONDS = 30

# High-quality standard ElevenLabs premade voices for instant offline/initial fallback
DEFAULT_ELEVENLABS_VOICES = [
    {"voice_id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel", "category": "premade", "labels": "Calm, Young American"},
    {"voice_id": "AZnzlk1XvdvUeBnXmlld", "name": "Domi", "category": "premade", "labels": "Empathic, Young American"},
    {"voice_id": "EXAVITQu4vr4xnSDxMaL", "name": "Bella", "category": "premade", "labels": "Soft, American"},
    {"voice_id": "ErXwobaYiN019PkySvjV", "name": "Antoni", "category": "premade", "labels": "Modulated, Well-rounded"},
    {"voice_id": "MF3mGyEYCl7XYWbV9V6O", "name": "Elli", "category": "premade", "labels": "Emotional, Young"},
    {"voice_id": "TxGEqnHWrfWFTfGW9XjX", "name": "Josh", "category": "premade", "labels": "Deep, Conversational"},
    {"voice_id": "VR6AewLTigWG4xSOukaG", "name": "Arnold", "category": "premade", "labels": "Crisp, Narrator"},
    {"voice_id": "pNInz6obpgDQGcFmaJgB", "name": "Adam", "category": "premade", "labels": "Warm, Deep American"},
    {"voice_id": "yoZ06aMxZJJ28mfd3POQ", "name": "Sam", "category": "premade", "labels": "Dynamic, Raspy"},
]


class ElevenLabsError(Exception):
    """Base exception for ElevenLabs API errors."""
    pass


class ElevenLabsQuotaExceededError(ElevenLabsError):
    """Raised when an API key has reached its monthly quota limit."""
    pass


class ElevenLabsAuthError(ElevenLabsError):
    """Raised when an API key is invalid or unauthorized."""
    pass


def get_default_voices() -> list[dict[str, Any]]:
    """Return fallback list of popular standard ElevenLabs voices."""
    return list(DEFAULT_ELEVENLABS_VOICES)


def fetch_subscription_info(api_key: str) -> dict[str, Any]:
    """
    Fetch user subscription details to inspect character counts, limits,
    and the next billing cycle reset timestamp.
    """
    if not api_key or not api_key.strip():
        raise ElevenLabsAuthError("No API key provided")

    url = f"{ELEVENLABS_API_BASE}/user/subscription"
    req = urllib.request.Request(
        url,
        headers={
            "xi-api-key": api_key.strip(),
            "User-Agent": "my_toolkit/1.0",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
            return {
                "tier": data.get("tier", "unknown"),
                "character_count": int(data.get("character_count", 0)),
                "character_limit": int(data.get("character_limit", 10000)),
                "next_reset_unix": data.get("next_character_count_reset_unix"),
                "status": data.get("status", "active"),
            }
    except urllib.error.HTTPError as exc:
        status_code = exc.code
        body = exc.read().decode("utf-8", errors="replace")
        try:
            error_data = json.loads(body)
            detail = error_data.get("detail", {})
            message = detail.get("message", body) if isinstance(detail, dict) else str(detail)
            status_tag = detail.get("status", "") if isinstance(detail, dict) else ""
        except Exception:
            message = body
            status_tag = ""

        if status_code == 401:
            raise ElevenLabsAuthError(f"Invalid ElevenLabs API key: {message}")
        if status_code == 429 or status_tag == "quota_exceeded" or "quota" in message.lower():
            raise ElevenLabsQuotaExceededError(f"ElevenLabs quota exceeded: {message}")
        raise ElevenLabsError(f"HTTP {status_code}: {message}")
    except urllib.error.URLError as exc:
        raise ElevenLabsError(f"Connection error: {exc.reason}")


def fetch_voices(api_key: str) -> list[dict[str, Any]]:
    """Fetch available voices for this account."""
    if not api_key or not api_key.strip():
        return get_default_voices()

    url = f"{ELEVENLABS_API_BASE}/voices"
    req = urllib.request.Request(
        url,
        headers={
            "xi-api-key": api_key.strip(),
            "User-Agent": "my_toolkit/1.0",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
            voices = []
            for v in data.get("voices", []):
                labels_dict = v.get("labels") or {}
                labels_str = ", ".join(f"{k}: {val}" for k, val in labels_dict.items() if val)
                voices.append({
                    "voice_id": v.get("voice_id"),
                    "name": v.get("name"),
                    "category": v.get("category", "premade"),
                    "labels": labels_str,
                })
            return voices or get_default_voices()
    except Exception:
        # Fall back to default voices on any network error or permission issue
        return get_default_voices()


def synthesize_speech(
    text: str,
    voice_id: str,
    api_key: str,
    model_id: str = "eleven_multilingual_v2",
    settings: dict[str, Any] | None = None,
) -> bytes:
    """
    Synthesize text into MP3 audio bytes using ElevenLabs API.
    Raises ElevenLabsQuotaExceededError if monthly quota was hit.
    """
    if not api_key or not api_key.strip():
        raise ElevenLabsAuthError("No ElevenLabs API key provided.")

    if not text or not text.strip():
        raise ValueError("Text cannot be empty.")

    settings = settings or {}
    voice_settings = {
        "stability": float(settings.get("stability", 0.5)),
        "similarity_boost": float(settings.get("similarity_boost", 0.75)),
        "style": float(settings.get("style", 0.0)),
        "use_speaker_boost": bool(settings.get("use_speaker_boost", True)),
    }

    payload = {
        "text": text,
        "model_id": model_id or "eleven_multilingual_v2",
        "voice_settings": voice_settings,
    }

    url = f"{ELEVENLABS_API_BASE}/text-to-speech/{voice_id}?output_format=mp3_44100_128"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "xi-api-key": api_key.strip(),
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
            "User-Agent": "my_toolkit/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        status_code = exc.code
        body = exc.read().decode("utf-8", errors="replace")
        try:
            error_data = json.loads(body)
            detail = error_data.get("detail", {})
            message = detail.get("message", body) if isinstance(detail, dict) else str(detail)
            status_tag = detail.get("status", "") if isinstance(detail, dict) else ""
        except Exception:
            message = body
            status_tag = ""

        if status_code == 401:
            if "quota" in message.lower() or status_tag == "quota_exceeded":
                raise ElevenLabsQuotaExceededError(f"ElevenLabs quota exceeded: {message}")
            raise ElevenLabsAuthError(f"ElevenLabs authentication failed: {message}")
        if status_code == 429 or status_tag == "quota_exceeded" or "quota" in message.lower():
            raise ElevenLabsQuotaExceededError(f"ElevenLabs quota exceeded: {message}")
        raise ElevenLabsError(f"ElevenLabs API error (HTTP {status_code}): {message}")
    except urllib.error.URLError as exc:
        raise ElevenLabsError(f"Failed to connect to ElevenLabs API: {exc.reason}")
