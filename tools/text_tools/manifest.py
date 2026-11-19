from core.tool_registry import ToolManifest

SLUG_GENERATOR = ToolManifest(
    slug="slug_generator",
    name="Slug Generator",
    description="Turn any text into a clean, URL-safe slug with configurable separators, length limits, and Unicode support.",
    category="Text",
    keywords=("slug", "slugify", "url", "seo", "permalink", "text", "clean"),
    urlconf="tools.text_tools.urls",
    order=30,
)

# Export all tools in this app
TOOLS = [SLUG_GENERATOR]
