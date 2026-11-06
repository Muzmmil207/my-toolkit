from core.tool_registry import ToolManifest

PRONUNCIATION_PLAYER = ToolManifest(
    slug="pronunciation_player",
    name="Pronunciation & Shadowing Player",
    description="Improve pronunciation by shadowing audio with synchronous interactive transcript highlighting, speed controls, and auto-pause.",
    category="Audio",
    keywords=("pronunciation", "shadowing", "audio", "srt", "transcript", "player", "speech"),
    urlconf="tools.audio_tools.urls",
    order=10,
)

# Export all tools in this app
TOOLS = [PRONUNCIATION_PLAYER]
