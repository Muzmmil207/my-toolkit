from core.tool_registry import ToolManifest

TEXT_TO_SPEECH = ToolManifest(
    slug="text_to_speech",
    name="Text-to-Speech Studio",
    description="Synthesize high-fidelity speech from text using ElevenLabs with multi-key rotation and Microsoft Edge neural voices.",
    category="Audio",
    keywords=("tts", "text to speech", "elevenlabs", "voice", "audio", "speech", "edge-tts", "narrator"),
    urlconf="tools.tts_tools.urls",
    order=15,
)

# Export all tools in this app
TOOLS = [TEXT_TO_SPEECH]
