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

# Export all tools in this app
TOOLS = [YOUTUBE_TRANSCRIPT]
