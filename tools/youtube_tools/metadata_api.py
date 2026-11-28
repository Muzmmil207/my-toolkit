"""YouTube Data API v3 client for the video metadata tool."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any

from django.conf import settings

API_ENDPOINT = "https://www.googleapis.com/youtube/v3/videos"
# 'status' is only populated for videos owned by the authenticated caller, so it is not requested.
API_PARTS = "snippet,contentDetails,statistics"
DEFAULT_TIMEOUT_SECONDS = 20

ISO8601_DURATION_REGEX = re.compile(
    r'^P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$'
)


class MetadataAPIError(Exception):
    """Raised when fetching video metadata fails."""


def parse_iso8601_duration(value: str) -> int:
    """
    Converts a YouTube ISO 8601 duration (e.g. PT1H23M45S) to whole seconds.
    Returns 0 for live/upcoming videos (P0D), empty, or unparseable values.
    """
    if not value:
        return 0

    match = ISO8601_DURATION_REGEX.match(value.strip())
    if not match:
        return 0

    weeks, days, hours, minutes, seconds = match.groups()
    total = (
        int(weeks or 0) * 604800
        + int(days or 0) * 86400
        + int(hours or 0) * 3600
        + int(minutes or 0) * 60
        + float(seconds or 0)
    )
    return int(total)


def get_default_api_key() -> str:
    """Retrieve the configured YouTube Data API key (empty string if unset)."""
    return getattr(settings, "YOUTUBE_DATA_API_KEY", "") or ""


def fetch_video_metadata(video_id: str, api_key: str | None = None) -> dict[str, Any]:
    """Calls videos.list for one video and returns its raw item dict."""
    if not video_id:
        raise MetadataAPIError("A valid YouTube video ID is required.")

    key = (api_key or "").strip() or get_default_api_key()
    if not key:
        raise MetadataAPIError(
            "No YouTube Data API key configured. Add YOUTUBE_DATA_API_KEY to your .env file "
            "(Google Cloud console -> enable YouTube Data API v3 -> create an API key), "
            "or paste a key under Advanced settings."
        )

    query = urllib.parse.urlencode({"part": API_PARTS, "id": video_id, "key": key})
    request = urllib.request.Request(
        f"{API_ENDPOINT}?{query}",
        headers={"User-Agent": "my_toolkit-youtube-tools/1.0"},
    )

    try:
        with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise MetadataAPIError(_describe_http_error(exc)) from exc
    except urllib.error.URLError as exc:
        raise MetadataAPIError(f"Network error connecting to YouTube Data API: {exc.reason}") from exc
    except TimeoutError as exc:
        raise MetadataAPIError("YouTube Data API request timed out. Please try again.") from exc
    except json.JSONDecodeError as exc:
        raise MetadataAPIError("Invalid response format received from YouTube Data API.") from exc

    items = data.get("items") or []
    if not items:
        raise MetadataAPIError(
            f"No video found for ID '{video_id}'. It may be private, deleted, or the ID is wrong."
        )
    return items[0]


def _describe_http_error(exc: urllib.error.HTTPError) -> str:
    """Maps Google API error reasons to actionable messages. Never echoes the URL (it contains the key)."""
    reason = ""
    message = ""
    try:
        payload = json.loads(exc.read().decode("utf-8", errors="replace"))
        error = payload.get("error") or {}
        message = error.get("message") or ""
        errors = error.get("errors") or []
        if errors:
            reason = errors[0].get("reason") or ""
    except Exception:
        pass

    if reason in ("quotaExceeded", "dailyLimitExceeded"):
        return "YouTube Data API quota exceeded for today. Try again later or use a different API key."
    if reason == "keyInvalid":
        return "The YouTube Data API key is invalid. Check YOUTUBE_DATA_API_KEY in your .env file."
    if reason in ("accessNotConfigured", "forbidden"):
        return "YouTube Data API v3 is not enabled for this key's Google Cloud project."

    detail = message or reason or exc.reason
    return f"YouTube Data API request failed (HTTP {exc.code}): {detail}"


def _to_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _parse_published_at(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def build_metadata_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """Maps a videos.list item to YouTubeVideoMetadata field values."""
    snippet = payload.get("snippet") or {}
    details = payload.get("contentDetails") or {}
    stats = payload.get("statistics") or {}

    return {
        "video_id": payload.get("id") or "",
        "title": (snippet.get("title") or "")[:500],
        "channel_title": (snippet.get("channelTitle") or "")[:255],
        "channel_id": (snippet.get("channelId") or "")[:100],
        "published_at": _parse_published_at(snippet.get("publishedAt")),
        "duration_seconds": parse_iso8601_duration(details.get("duration", "")),
        "view_count": _to_int(stats.get("viewCount")),
        "tags": snippet.get("tags") or [],
        "thumbnails": snippet.get("thumbnails") or {},
        "description": snippet.get("description") or "",
        "raw_data": payload,
    }
