from core.tool_registry import ToolManifest

IMAGE_RESIZER = ToolManifest(
    slug="image_resizer",
    name="Image Resizer",
    description="Resize and convert JPG, PNG, WebP, BMP, and TIFF images locally, in batches, with aspect-ratio control and ZIP download.",
    category="Media",
    keywords=("image", "resize", "convert", "jpeg", "png", "webp", "thumbnail", "compress"),
    urlconf="tools.media_tools.urls_resizer",
    order=40,
)

# Export all tools in this app
TOOLS = [IMAGE_RESIZER]
