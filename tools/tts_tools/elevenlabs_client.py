import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from django.core.cache import cache


ELEVENLABS_API_ORIGIN = "https://api.elevenlabs.io"
ELEVENLABS_API_BASE = f"{ELEVENLABS_API_ORIGIN}/v1"
DEFAULT_TIMEOUT_SECONDS = 30
LIST_TIMEOUT_SECONDS = 15
MODEL_TIMEOUT_SECONDS = 5
VOICE_CACHE_TTL = 60 * 60
MODEL_CACHE_TTL = 60 * 60 * 24

# Aidan - Social Media Influencer. Library voices are usable directly by paid keys.
DEFAULT_VOICE_ID = "EOVAuWqgSZN2Oel78Psj"
DEFAULT_VOICE_NAME = "Aidan"
DEFAULT_VOICE = {
    "voice_id": DEFAULT_VOICE_ID,
    "name": DEFAULT_VOICE_NAME,
    "category": "library",
    "labels": "Social Media Influencer",
}

# Offline/no-key fallback only. Live voices come from the ElevenLabs Voice Library.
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

# Used only when GET /v1/models is unavailable. Verified live: v4 is TTS-capable.
FALLBACK_MODELS = [
    {"model_id": "eleven_v4", "name": "Eleven v4"},
    {"model_id": "eleven_v4_turbo", "name": "Eleven v4 Turbo"},
    {"model_id": "eleven_v3", "name": "Eleven v3"},
    {"model_id": "eleven_flash_v2_5", "name": "Eleven Flash v2.5"},
    {"model_id": "eleven_multilingual_v2", "name": "Eleven Multilingual v2"},
]

MODEL_PREFERENCE = (
    "eleven_v4",
    "eleven_v4_turbo",
    "eleven_v3",
    "eleven_flash_v2_5",
    "eleven_multilingual_v2",
)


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
    """Return the offline fallback list, with Aidan first."""
    return [dict(DEFAULT_VOICE), *(dict(v) for v in DEFAULT_ELEVENLABS_VOICES)]


def get_fallback_models() -> list[dict[str, Any]]:
    """Return a small current model list for when the API is unreachable."""
    return [dict(m) for m in FALLBACK_MODELS]


def pick_default_model(models: list[dict[str, Any]]) -> str:
    """Return the newest text-to-speech model present, else the first one."""
    available = {m.get("model_id") for m in models}
    for model_id in MODEL_PREFERENCE:
        if model_id in available:
            return model_id
    return models[0]["model_id"] if models else "eleven_multilingual_v2"


def _parse_error_message(body: str) -> tuple[str, str]:
    """Extract a human-readable message and status tag from an error body."""
    try:
        data = json.loads(body)
    except Exception:
        return body, ""

    detail = data.get("detail", data) if isinstance(data, dict) else data
    if isinstance(detail, dict):
        return str(detail.get("message") or detail.get("status") or detail), str(detail.get("status", ""))
    if isinstance(detail, list):
        messages = []
        for item in detail:
            messages.append(str(item.get("msg") if isinstance(item, dict) else item))
        return "; ".join(messages), ""
    return str(detail), ""


def _get_json(
    path: str,
    api_key: str = "",
    params: dict[str, Any] | None = None,
    timeout: int = LIST_TIMEOUT_SECONDS,
) -> Any:
    """GET a JSON document from the ElevenLabs API, raising typed errors."""
    url = f"{ELEVENLABS_API_ORIGIN}{path}"
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"

    headers = {"User-Agent": "my_toolkit/1.0"}
    if api_key and api_key.strip():
        headers["xi-api-key"] = api_key.strip()

    req = urllib.request.Request(url, headers=headers, method="GET")

    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            try:
                return json.loads(response.read().decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                raise ElevenLabsError(f"Invalid JSON from ElevenLabs API: {exc}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        message, status_tag = _parse_error_message(body)
        if exc.code == 401:
            raise ElevenLabsAuthError(f"ElevenLabs authentication failed: {message}")
        if exc.code == 429 or status_tag == "quota_exceeded" or "quota" in message.lower():
            raise ElevenLabsQuotaExceededError(f"ElevenLabs quota exceeded: {message}")
        raise ElevenLabsError(f"ElevenLabs API error (HTTP {exc.code}): {message}")
    except urllib.error.URLError as exc:
        raise ElevenLabsError(f"Failed to connect to ElevenLabs API: {exc.reason}")


def _normalize_library_voice(voice: dict[str, Any]) -> dict[str, Any]:
    parts = [
        voice.get("accent"),
        voice.get("gender"),
        voice.get("age"),
        voice.get("use_case"),
        voice.get("descriptive"),
    ]
    labels = ", ".join(dict.fromkeys(p.strip() for p in parts if isinstance(p, str) and p.strip()))
    return {
        "voice_id": voice.get("voice_id"),
        "name": voice.get("name") or "Unnamed voice",
        "category": voice.get("category", "library"),
        "labels": labels,
    }


def _normalize_owned_voice(voice: dict[str, Any]) -> dict[str, Any]:
    labels_dict = voice.get("labels") or {}
    labels = ", ".join(str(value) for value in labels_dict.values() if value)
    return {
        "voice_id": voice.get("voice_id"),
        "name": voice.get("name") or "Unnamed voice",
        "category": voice.get("category", "premade"),
        "labels": labels,
    }


def fetch_shared_voices(
    api_key: str,
    search: str = "",
    page: int = 0,
    page_size: int = 100,
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    Browse the public ElevenLabs Voice Library.

    Browsing works for free keys, but synthesizing a Library voice via the API
    requires a paid plan (ElevenLabs returns HTTP 402 on TTS).
    """
    key = (api_key or "").strip()
    if not key:
        raise ElevenLabsAuthError("No ElevenLabs API key configured. Add ELEVENLABS_API_KEYS to .env.")

    search = (search or "").strip()
    page = max(0, int(page))
    page_size = min(max(1, int(page_size)), 100)

    cache_key = "elevenlabs:shared:" + hashlib.sha1(f"{page}|{page_size}|{search}".encode()).hexdigest()
    if use_cache:
        cached = cache.get(cache_key)
        if cached:
            return cached

    params: dict[str, Any] = {
        "page_size": page_size,
        "page": page,
        "sort": "usage_character_count_1y",
    }
    if search:
        params["search"] = search

    data = _get_json("/v1/shared-voices", key, params)
    voices = [
        _normalize_library_voice(voice)
        for voice in data.get("voices", [])
        if voice.get("voice_id")
    ]

    # Keep Aidan reachable even when he is outside the current library page.
    if page == 0 and not search and not any(v["voice_id"] == DEFAULT_VOICE_ID for v in voices):
        voices.insert(0, dict(DEFAULT_VOICE))

    result = {
        "voices": voices,
        "has_more": bool(data.get("has_more")),
        "total_count": data.get("total_count"),
        "page": page,
    }
    if use_cache:
        cache.set(cache_key, result, VOICE_CACHE_TTL)
    return result


def fetch_voices(api_key: str, use_cache: bool = True) -> list[dict[str, Any]]:
    """Fetch the voices available to this account (defaults, saved, cloned)."""
    key = (api_key or "").strip()
    if not key:
        raise ElevenLabsAuthError("No ElevenLabs API key configured. Add ELEVENLABS_API_KEYS to .env.")

    cache_key = "elevenlabs:account:" + hashlib.sha1(key.encode()).hexdigest()
    if use_cache:
        cached = cache.get(cache_key)
        if cached:
            return cached

    # shortcut: /v1/voices stops working above 500 workspace voices; switch to
    # /v2/voices next_page_token pagination when that is needed.
    data = _get_json("/v1/voices", key)
    voices = [
        _normalize_owned_voice(voice)
        for voice in data.get("voices", [])
        if voice.get("voice_id")
    ]

    result = voices or get_default_voices()
    if use_cache:
        cache.set(cache_key, result, VOICE_CACHE_TTL)
    return result


def fetch_models(api_key: str = "") -> list[dict[str, Any]]:
    """Fetch text-to-speech models, newest first, with a static fallback."""
    key = (api_key or "").strip()
    cached = cache.get("elevenlabs:models")
    if cached:
        return cached

    # No key means no ElevenLabs generation; keep page loads network-free.
    if not key:
        return get_fallback_models()

    try:
        data = _get_json("/v1/models", key, timeout=MODEL_TIMEOUT_SECONDS)
        models = [
            {
                "model_id": model["model_id"],
                "name": model.get("name") or model["model_id"],
            }
            for model in data
            if model.get("model_id")
            and model.get("can_do_text_to_speech")
            and not model.get("requires_alpha_access")
        ]
    except ElevenLabsError:
        return get_fallback_models()

    if not models:
        return get_fallback_models()

    order = {model_id: index for index, model_id in enumerate(MODEL_PREFERENCE)}
    models.sort(key=lambda model: (order.get(model["model_id"], len(order)), model["name"]))
    cache.set("elevenlabs:models", models, MODEL_CACHE_TTL)
    return models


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
