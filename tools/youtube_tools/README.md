# YouTube Tools (`tools.youtube_tools`)

This Django app provides utilities for YouTube media and data workflows in `my_toolkit`.

---

## 1. Registered Tools

### YouTube Video to Transcript
- **Slug**: `youtube_transcript`
- **URL Path**: `/tools/youtube_transcript/`
- **Category**: `YouTube`
- **Description**: Fetch timed captions and dialogue transcripts from any YouTube video URL or ID. Includes real-time search, chapter navigation, continuous reading view, and multi-format exports.

### YouTube Video Downloader
- **Slug**: `youtube_downloader`
- **URL Path**: `/tools/youtube_downloader/`
- **Category**: `YouTube`
- **Description**: Paste a YouTube URL to fetch the formats YouTube actually offers, then pick a video or audio stream. Each option shows its resolution/bitrate and estimated size. Files are stored in `data/media/youtube_downloads/` and listed in a local history you can re-download or delete.
- **Requirements**: `yt-dlp` (declared in `pyproject.toml`) and `ffmpeg` on `PATH` for merging video-only streams with audio. Run `uv sync` after pulling the project.

---

## 2. Architecture & Data Flow

- **Manifest**: Declared in [`manifest.py`](manifest.py) and registered in `settings.TOOL_MANIFESTS` via `'tools.youtube_tools.manifest:TOOLS'`.
- **API Client**: [`api_client.py`](api_client.py) extracts video IDs from various YouTube URL formats (watch, youtu.be, embed, shorts) and queries `https://www.youtube-transcript.io/api/transcripts` using Python's standard library `urllib.request`.
- **Persistence**: [`models.py`](models.py) defines `YouTubeTranscript`, storing the raw JSON and video metadata locally in SQLite (`data/db.sqlite3`) so transcripts can be revisited without repeated API calls.
- **Exports**: [`export_utils.py`](export_utils.py) converts cues into:
  - SubRip Subtitles (`.srt`)
  - WebVTT Subtitles (`.vtt`)
  - Plain text document (`.txt`)
  - Timed transcript document (`.txt`)
  - Raw JSON payload (`.json`)
- **UI Workspace**:
  - `templates/tools/youtube_tools/index.html`: URL input form, advanced API key override, and recent transcript history.
  - `templates/tools/youtube_tools/transcript_detail.html`: Workspace with Timed Captions view, Clean Text view, Chapter navigation, live in-page dialogue search, and one-click clipboard copying.

---

## 3. Configuration

Configured in `my_toolkit/settings.py`:
```python
YOUTUBE_TRANSCRIPT_API_KEY = os.environ.get(
    'YOUTUBE_TRANSCRIPT_API_KEY',
    'Basic 69f89cafdd7992ce5dcec3de',
)
```
Users can also provide a custom API authorization token directly in the UI per request.
