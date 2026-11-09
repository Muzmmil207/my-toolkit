import json
import re
import urllib.error
import urllib.request
from typing import Any

from django.conf import settings

# Matches standard YouTube URLs (watch, embed, v, shorts, youtu.be)
YOUTUBE_URL_REGEX = re.compile(
    r'(?:https?://)?(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=|embed/|v/|shorts/)|youtu\.be/)([a-zA-Z0-9_-]{11})',
    re.IGNORECASE,
)
RAW_VIDEO_ID_REGEX = re.compile(r'^[a-zA-Z0-9_-]{11}$')

API_ENDPOINT = "https://www.youtube-transcript.io/api/transcripts"
DEFAULT_TIMEOUT_SECONDS = 25


class TranscriptAPIError(Exception):
    """Custom exception raised when fetching transcripts fails."""
    pass


def extract_video_id(input_value: str) -> str | None:
    """
    Extracts an 11-character YouTube video ID from a URL or raw ID string.
    Returns None if no valid ID could be identified.
    """
    if not input_value:
        return None

    cleaned = input_value.strip()

    # Direct 11-character ID check
    if RAW_VIDEO_ID_REGEX.match(cleaned):
        return cleaned

    # URL match check
    match = YOUTUBE_URL_REGEX.search(cleaned)
    if match:
        return match.group(1)

    return None


def get_default_api_key() -> str:
    """Retrieve default API authorization key from Django settings."""
    key = getattr(settings, "YOUTUBE_TRANSCRIPT_API_KEY", "Basic 69f89cafdd7992ce5dcec3de")
    if key and not key.startswith("Basic ") and not key.startswith("Bearer "):
        return f"Basic {key}"
    return key


def fetch_transcript_from_api(video_id: str, api_key: str | None = None) -> dict[str, Any]:
    """
    Calls youtube-transcript.io API to fetch video metadata, chapters, and captions.
    Uses standard library urllib.request.
    """
    if not video_id:
        raise TranscriptAPIError("A valid YouTube video ID is required.")

    auth_header = (api_key.strip() if api_key and api_key.strip() else get_default_api_key())
    if auth_header and not auth_header.startswith("Basic ") and not auth_header.startswith("Bearer "):
        auth_header = f"Basic {auth_header}"

    payload = json.dumps({"ids": [video_id]}).encode("utf-8")

    req = urllib.request.Request(
        API_ENDPOINT,
        data=payload,
        headers={
            "Authorization": auth_header,
            "Content-Type": "application/json",
            "User-Agent": "my_toolkit-youtube-tools/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
            status_code = response.getcode()
            response_body = response.read().decode("utf-8")

            if status_code != 200:
                raise TranscriptAPIError(
                    f"API returned status code {status_code}: {response_body[:200]}"
                )

            data = json.loads(response_body)

    except urllib.error.HTTPError as exc:
        try:
            error_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            error_body = ""
        raise TranscriptAPIError(
            f"API request failed with HTTP {exc.code} ({exc.reason}): {error_body[:200]}"
        ) from exc
    except urllib.error.URLError as exc:
        raise TranscriptAPIError(f"Network error connecting to transcript service: {exc.reason}") from exc
    except TimeoutError as exc:
        raise TranscriptAPIError("Connection to transcript service timed out. Please try again.") from exc
    except json.JSONDecodeError as exc:
        raise TranscriptAPIError("Invalid response format received from transcript service.") from exc
    except Exception as exc:
        raise TranscriptAPIError(f"Unexpected error while fetching transcript: {exc}") from exc

    # Response is expected to be a list containing video items
    if not isinstance(data, list) or len(data) == 0:
        raise TranscriptAPIError("No transcript data returned for this video.")

    video_data = data[0]

    # Verify playabilityStatus if available
    playability = video_data.get("playabilityStatus", {})
    if playability.get("status") and playability.get("status") != "OK":
        reason = playability.get("reason", "Video is not playable or has no transcript available.")
        raise TranscriptAPIError(f"Video unavailable: {reason}")

    # Check that tracks exist or text is present
    tracks = video_data.get("tracks", [])
    text = video_data.get("text", "")
    if not tracks and not text:
        raise TranscriptAPIError("No captions or transcript tracks available for this video.")

    return video_data
