"""Probe and download YouTube media locally with yt-dlp."""

import re
import shutil
import threading
from collections.abc import Callable
from pathlib import Path

from django.conf import settings

try:
    import yt_dlp
except ImportError:  # dependency may not be installed yet; the view reports it
    yt_dlp = None

DOWNLOAD_DIR_NAME = "youtube_downloads"
FORMAT_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
PROGRESS_TOKEN_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")

# shortcut: in-process registry, so progress needs the threaded local runserver
_PROGRESS_LIMIT = 50
_progress: dict[str, dict] = {}
_progress_lock = threading.Lock()


class DownloadError(Exception):
    """Raised when a probe or download cannot be completed."""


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


def probe_video(video_id: str) -> dict:
    """Fetch metadata and every downloadable format for one video (no download)."""
    _require_ytdlp()
    if not video_id:
        raise DownloadError("A valid YouTube video ID is required.")

    url = f"https://www.youtube.com/watch?v={video_id}"
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 30,
    }

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.YoutubeDLError as exc:
        raise DownloadError(_clean_error(exc)) from exc
    except OSError as exc:
        raise DownloadError(f"Network error while fetching formats: {exc}") from exc

    if not info:
        raise DownloadError("YouTube returned no information for this video.")

    return _build_probe(info, video_id)


def download_video(
    video_id: str,
    format_id: str,
    mode: str = "video",
    needs_audio: bool = False,
    label: str = "",
    progress: Callable[[dict], None] | None = None,
) -> dict:
    """Download one selected format and return model fields."""
    _require_ytdlp()
    if not video_id:
        raise DownloadError("A valid YouTube video ID is required.")
    if not FORMAT_ID_RE.match(format_id or ""):
        raise DownloadError("The selected format is invalid. Fetch the options again.")
    if mode not in ("video", "audio"):
        raise DownloadError("Choose either video or audio mode.")

    url = f"https://www.youtube.com/watch?v={video_id}"
    selector = f"{format_id}+bestaudio/best" if mode == "video" and needs_audio else format_id

    target_dir = downloads_root() / _unique_token()
    target_dir.mkdir(parents=True, exist_ok=True)

    try:
        with yt_dlp.YoutubeDL(_build_options(target_dir, selector, progress)) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.YoutubeDLError as exc:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise DownloadError(_clean_error(exc)) from exc
    except OSError as exc:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise DownloadError(f"Could not write the downloaded file: {exc}") from exc

    path = _locate_file(info, target_dir)
    if path is None:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise DownloadError("The download finished but no output file was found.")

    thumbnail = _http_url(info.get("thumbnail"))
    page_url = _http_url(info.get("webpage_url"), url)

    root = downloads_root()
    return {
        "video_id": info.get("id") or video_id,
        "title": (info.get("title") or video_id)[:500],
        "channel": (info.get("channel") or info.get("uploader") or "")[:255],
        "duration_seconds": int(info.get("duration") or 0),
        "mode": mode,
        "quality": (label or format_id)[:20],
        "file_path": path.relative_to(root).as_posix(),
        "file_size": path.stat().st_size,
        "thumbnail_url": thumbnail[:500],
        "webpage_url": page_url[:500],
    }


def start_progress(token: str, files_total: int = 1) -> Callable[[dict], None]:
    """Register a download and return the yt-dlp progress hook that updates it."""
    files_total = max(int(files_total), 1)
    with _progress_lock:
        while len(_progress) >= _PROGRESS_LIMIT:
            _progress.pop(next(iter(_progress)))
        _progress[token] = {"status": "starting", "percent": 0.0, "speed": "", "eta": ""}
    finished_files = 0

    def hook(event: dict) -> None:
        nonlocal finished_files
        status = event.get("status")
        if status == "finished":
            finished_files += 1
            if finished_files >= files_total:
                _set_progress(token, status="processing", percent=100.0, speed="", eta="")
            return
        if status != "downloading":
            return
        total = event.get("total_bytes") or event.get("total_bytes_estimate")
        if total:
            fraction = min(1.0, (event.get("downloaded_bytes") or 0) / total)
        elif event.get("fragment_count"):
            fraction = min(1.0, (event.get("fragment_index") or 0) / event["fragment_count"])
        else:
            fraction = 0.0
        _set_progress(
            token,
            status="downloading",
            percent=round((finished_files + fraction) * 100 / files_total, 1),
            speed=_human_speed(event.get("speed")),
            eta=_duration(event["eta"]) if event.get("eta") else "",
        )

    return hook


def read_progress(token: str) -> dict:
    """Snapshot one download's progress; unknown tokens report 'unknown'."""
    with _progress_lock:
        return dict(
            _progress.get(token)
            or {"status": "unknown", "percent": 0.0, "speed": "", "eta": ""}
        )


def _set_progress(token: str, **state) -> None:
    with _progress_lock:
        _progress.setdefault(token, {}).update(state)


def _build_probe(info: dict, video_id: str) -> dict:
    formats = info.get("formats") or []
    duration = int(info.get("duration") or 0)
    best_audio_size = _best_audio_size(formats, duration)
    video_formats: list[dict] = []
    audio_formats: list[dict] = []
    seen_video: set[tuple] = set()
    seen_audio: set[tuple] = set()

    for fmt in formats:
        if not _usable_format(fmt):
            continue

        vcodec = fmt.get("vcodec")
        acodec = fmt.get("acodec")
        has_video = vcodec not in (None, "none")
        has_audio = acodec not in (None, "none")
        if not has_video and not has_audio:
            continue

        size, approx = _format_size(fmt, duration)
        ext = (fmt.get("ext") or "").lower()

        if has_video:
            height = int(fmt.get("height") or 0)
            if not height:
                continue
            key = (height, ext, _codec_name(vcodec))
            if key in seen_video:
                continue
            seen_video.add(key)

            needs_audio = not has_audio
            total = size
            if needs_audio:
                total = size + best_audio_size if size and best_audio_size else None
                approx = True

            detail_parts = [ext.upper(), _codec_name(vcodec)]
            if fmt.get("fps"):
                detail_parts.append(f"{int(fmt['fps'])}fps")
            if (fmt.get("dynamic_range") or "SDR") != "SDR":
                detail_parts.append(fmt["dynamic_range"])
            if needs_audio:
                detail_parts.append("+ audio")

            video_formats.append(
                {
                    "format_id": fmt["format_id"],
                    "mode": "video",
                    "needs_audio": needs_audio,
                    "label": f"{height}p",
                    "detail": " · ".join(detail_parts),
                    "size_display": _human_size(total, approx),
                    "height": height,
                    "tbr": float(fmt.get("tbr") or 0),
                }
            )
            continue

        abr = fmt.get("abr") or fmt.get("tbr") or 0
        key = (ext, round(float(abr)))
        if key in seen_audio:
            continue
        seen_audio.add(key)

        audio_formats.append(
            {
                "format_id": fmt["format_id"],
                "mode": "audio",
                "needs_audio": False,
                "label": f"{int(abr)} kbps {ext.upper()}" if abr else ext.upper(),
                "detail": f"{ext.upper()} · {_codec_name(acodec)}",
                "size_display": _human_size(size, approx),
                "abr": float(abr),
            }
        )

    video_formats.sort(key=lambda item: (item["height"], item["tbr"]), reverse=True)
    audio_formats.sort(key=lambda item: item["abr"], reverse=True)

    canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    return {
        "video_id": info.get("id") or video_id,
        "title": (info.get("title") or video_id)[:500],
        "channel": (info.get("channel") or info.get("uploader") or "")[:255],
        "duration_seconds": duration,
        "duration_display": _duration(duration),
        "thumbnail": _http_url(info.get("thumbnail")),
        "webpage_url": _http_url(info.get("webpage_url"), canonical_url),
        "video_formats": video_formats[:20],
        "audio_formats": audio_formats[:12],
    }


def _build_options(
    target_dir: Path,
    format_selector: str,
    progress: Callable[[dict], None] | None = None,
) -> dict:
    options = {
        "format": format_selector,
        "outtmpl": "%(title).120B [%(id)s].%(ext)s",
        "paths": {"home": str(target_dir), "temp": str(target_dir)},
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "socket_timeout": 30,
        "retries": 2,
    }
    if progress is not None:
        options["progress_hooks"] = [progress]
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


def _best_audio_size(formats: list[dict], duration: int) -> int | None:
    """Largest known/estimated audio-only size, for combined video estimates."""
    sizes = []
    for fmt in formats:
        if not _usable_format(fmt):
            continue
        if fmt.get("vcodec") in (None, "none") and fmt.get("acodec") not in (None, "none"):
            size, _ = _format_size(fmt, duration)
            if size:
                sizes.append(size)
    return max(sizes, default=None)


def _format_size(fmt: dict, duration: int = 0) -> tuple[int | None, bool]:
    if fmt.get("filesize"):
        return int(fmt["filesize"]), False
    if fmt.get("filesize_approx"):
        return int(fmt["filesize_approx"]), True
    bitrate = fmt.get("tbr") or fmt.get("abr")
    if bitrate and duration:
        return int(float(bitrate) * 1000 / 8 * duration), True
    return None, True


def _usable_format(fmt: dict) -> bool:
    note = (fmt.get("format_note") or "").lower()
    if "storyboard" in note or fmt.get("ext") == "mhtml":
        return False
    return bool(fmt.get("format_id"))


def _codec_name(codec: str | None) -> str:
    codec = (codec or "").lower()
    if codec.startswith("avc"):
        return "H.264"
    if codec.startswith("hev") or codec.startswith("hvc"):
        return "HEVC"
    if codec.startswith("av01"):
        return "AV1"
    if codec.startswith("vp9") or codec.startswith("vp09"):
        return "VP9"
    if codec.startswith("vp8"):
        return "VP8"
    if codec.startswith("mp4a") or codec.startswith("aac"):
        return "AAC"
    if codec.startswith("opus"):
        return "Opus"
    if codec.startswith("vorbis"):
        return "Vorbis"
    return codec.upper() or "Unknown"


def _human_speed(speed: float | None) -> str:
    return f"{_human_size(int(speed))}/s" if speed else ""


def _human_size(size: int | None, approx: bool = False) -> str:
    if not size:
        return "Unknown"
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            text = f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
            return f"~{text}" if approx else text
        value /= 1024
    return "Unknown"


def _duration(seconds: int) -> str:
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def _require_ytdlp() -> None:
    if yt_dlp is None:
        raise DownloadError(
            "yt-dlp is not installed. Run 'uv sync' (or 'uv add yt-dlp') and restart the server."
        )


def _http_url(value: str | None, fallback: str = "") -> str:
    value = value or ""
    return value if value.startswith(("https://", "http://")) else fallback


def _clean_error(exc: Exception) -> str:
    message = str(exc).replace("ERROR: ", "").strip()
    return message[:400] or "The download failed. Check the link and try again."


def _unique_token() -> str:
    from uuid import uuid4

    return uuid4().hex
