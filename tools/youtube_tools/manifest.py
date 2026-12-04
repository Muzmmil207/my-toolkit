from core.tool_registry import ToolManifest

YOUTUBE_TRANSCRIPT = ToolManifest(
    slug="youtube_transcript",
    name="YouTube Video to Transcript",
    description="Fetch timed captions and transcripts from any YouTube video, search dialogue, and export as TXT, SRT, VTT, or JSON.",
    category="YouTube",
    keywords=("youtube", "transcript", "captions", "subtitles", "video", "text", "srt", "vtt"),
    urlconf="tools.youtube_tools.urls",
    order=20,
)

YOUTUBE_METADATA = ToolManifest(
    slug="youtube_metadata",
    name="YouTube Video Metadata",
    description="Fetch rich YouTube video metadata including title, description, tags, channel, duration, statistics, and high-res thumbnails.",
    category="YouTube",
    keywords=("youtube", "metadata", "video", "tags", "views", "thumbnail", "channel", "api"),
    urlconf="tools.youtube_tools.metadata_urls",
    order=21,
)

YOUTUBE_DOWNLOADER = ToolManifest(
    slug="youtube_downloader",
    name="YouTube Video Downloader",
    description="Download YouTube videos as MP4 or extract audio as MP3, locally, with quality selection and a download history.",
    category="YouTube",
    keywords=("youtube", "download", "video", "audio", "mp4", "mp3", "offline", "yt-dlp"),
    urlconf="tools.youtube_tools.downloader_urls",
    order=22,
)

# Export all tools in this app
TOOLS = [YOUTUBE_TRANSCRIPT, YOUTUBE_METADATA, YOUTUBE_DOWNLOADER]
