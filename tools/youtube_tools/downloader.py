"""Local YouTube video/audio downloader built on yt-dlp."""

import shutil
from pathlib import Path

from django.conf import settings

try:
    import yt_dlp
except ImportError:  # dependency may not be installed yet; the view reports it
    yt_dlp = None

from .api_client import extract_video_id

DOWNLOAD_DIR_NAME = "youtube_downloads"
VIDEO_HEIGHTS = {"360": 360, "480": 480, "720": 720, "1080": 1080}
DEFAULT_QUALITY = "720"


class DownloadError(Exception):
    """Raised when a download cannot be completed."""


def downloads_root() -> Path:
    """Absolute path to the folder that holds all downloaded media."""
    root = (Path(settings.MEDIA_ROOT) / DOWNLOAD_DIR_NAME).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_stored_file(file_path: str) -> Path:
    """Resolve a stored relative path, refusing anything outside the downloads folder."""
    root = downloads_root()
    path = (root / file_path).resolve()
    if root not in path.parents or not path.is_file():
        raise FileNotFoundError(file_path)
    return path


def delete_stored_file(file_path: str) -> None:
    """Remove the file and its per-download folder, never the downloads root itself."""
    root = downloads_root()
    path = (root / file_path).resolve()
    if root in path.parents:
        shutil.rmtree(path.parent, ignore_errors=True)


def download_video(video_id: str, mode: str = "video", quality: str = DEFAULT_QUALITY) -> dict:
    """Download one YouTube video (MP4) or its audio (MP3) and return model fields."""
    if yt_dlp is None:
        raise DownloadError(
            "yt-dlp is not installed. Run 'uv sync' (or 'uv add yt-dlp') and restart the server."
        )

    if not video_id:
        raise DownloadError("A valid YouTube video ID is required.")
    if mode not in ("video", "audio"):
        raise DownloadError("Choose either video or audio mode.")
    if mode == "video" and quality not in VIDEO_HEIGHTS and quality != "best":
        quality = DEFAULT_QUALITY

    target_dir = downloads_root() / _unique_token()
    target_dir.mkdir(parents=True, exist_ok=True)
    url = f"https://www.youtube.com/watch?v={video_id}"

    try:
        with yt_dlp.YoutubeDL(_build_options(target_dir, mode, quality)) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as exc:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise DownloadError(_clean_error(exc)) from exc
    except OSError as exc:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise DownloadError(f"Could not write the downloaded file: {exc}") from exc

    path = _locate_file(info, target_dir)
    if path is None:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise DownloadError("The download finished but no output file was found.")

    thumbnail = info.get("thumbnail") or ""
    if not thumbnail.startswith(("https://", "http://")):
        thumbnail = ""

    root = downloads_root()
    return {
        "video_id": info.get("id") or video_id,
        "title": (info.get("title") or video_id)[:500],
        "channel": (info.get("channel") or info.get("uploader") or "")[:255],
        "duration_seconds": int(info.get("duration") or 0),
        "mode": mode,
        "quality": quality if mode == "video" else "192 kbps",
        "file_path": path.relative_to(root).as_posix(),
        "file_size": path.stat().st_size,
        "thumbnail_url": thumbnail[:500],
        "webpage_url": (info.get("webpage_url") or url)[:500],
    }


def _build_options(target_dir: Path, mode: str, quality: str) -> dict:
    options = {
        "outtmpl": "%(title).120B [%(id)s].%(ext)s",
        "paths": {"home": str(target_dir), "temp": str(target_dir)},
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "socket_timeout": 30,
        "retries": 2,
    }

    if mode == "audio":
        options["format"] = "bestaudio/best"
        options["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]
        return options

    height = VIDEO_HEIGHTS.get(quality)
    if height:
        options["format"] = (
            f"bv*[height<={height}]+ba/b[height<={height}]/b"
        )
    else:
        options["format"] = "bv*+ba/b"
    options["merge_output_format"] = "mp4"
    return options


def _locate_file(info: dict, target_dir: Path) -> Path | None:
    """Prefer yt-dlp's reported path, then fall back to the newest file on disk."""
    for entry in info.get("requested_downloads") or []:
        candidate = entry.get("filepath")
        if candidate:
            candidate = Path(candidate).resolve()
            if target_dir.resolve() in candidate.parents and candidate.is_file():
                return candidate

    files = [
        path
        for path in target_dir.iterdir()
        if path.is_file() and path.suffix.lower() not in (".part", ".ytdl")
    ]
    return max(files, key=lambda path: path.stat().st_mtime, default=None)


def _clean_error(exc: Exception) -> str:
    message = str(exc).replace("ERROR: ", "").strip()
    return message[:400] or "The download failed. Check the link and try again."


def _unique_token() -> str:
    from uuid import uuid4

    return uuid4().hex
