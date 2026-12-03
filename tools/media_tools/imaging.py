"""Pillow-based resizing and format conversion for the Image Resizer tool."""

import io
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

SUPPORTED_INPUT_FORMATS = {"JPEG", "PNG", "WEBP", "BMP", "TIFF"}

# output_format value -> (Pillow format, file extension)
OUTPUT_FORMATS = {
    "jpeg": ("JPEG", "jpg"),
    "png": ("PNG", "png"),
    "webp": ("WEBP", "webp"),
}

DEFAULT_QUALITY = 85


class ImageResizeError(Exception):
    """Raised when a source image cannot be processed."""


@dataclass
class ResizedImage:
    filename: str
    content: bytes
    width: int
    height: int
    original_size: int
    output_size: int
    format: str


def target_dimensions(
    src_w: int,
    src_h: int,
    target_w: int | None,
    target_h: int | None,
    keep_aspect: bool = True,
    allow_upscale: bool = False,
) -> tuple[int, int]:
    """Fits the source into the target box (or stretches it when keep_aspect is off)."""
    if src_w <= 0 or src_h <= 0:
        raise ValueError("Source dimensions must be positive.")

    if target_w and target_h and not keep_aspect:
        width = target_w if allow_upscale else min(target_w, src_w)
        height = target_h if allow_upscale else min(target_h, src_h)
        return max(1, width), max(1, height)

    if target_w and target_h:
        scale = min(target_w / src_w, target_h / src_h)
    elif target_w:
        scale = target_w / src_w
    elif target_h:
        scale = target_h / src_h
    else:
        raise ValueError("At least one target dimension is required.")

    if not allow_upscale:
        scale = min(scale, 1.0)

    return max(1, round(src_w * scale)), max(1, round(src_h * scale))


def resize_image(
    file_obj,
    target_w: int | None = None,
    target_h: int | None = None,
    output_format: str = "keep",
    quality: int = DEFAULT_QUALITY,
    keep_aspect: bool = True,
    allow_upscale: bool = False,
) -> ResizedImage:
    """Decodes, auto-rotates, resizes, and re-encodes one uploaded image."""
    original_name = getattr(file_obj, "name", "") or "image"
    original_size = getattr(file_obj, "size", 0) or 0

    image, source_format = _open_image(file_obj)
    try:
        width, height = target_dimensions(
            image.width,
            image.height,
            target_w,
            target_h,
            keep_aspect=keep_aspect,
            allow_upscale=allow_upscale,
        )

        if (width, height) != image.size:
            image = image.resize((width, height), Image.Resampling.LANCZOS)

        pillow_format, extension = _resolve_output_format(output_format, source_format)
        image = _prepare_mode(image, pillow_format)

        buffer = io.BytesIO()
        save_kwargs = {"optimize": True}
        if pillow_format in ("JPEG", "WEBP"):
            save_kwargs["quality"] = max(1, min(100, int(quality or DEFAULT_QUALITY)))
        if pillow_format == "JPEG":
            save_kwargs["progressive"] = True
        image.save(buffer, format=pillow_format, **save_kwargs)
        content = buffer.getvalue()
    except (OSError, ValueError) as exc:
        raise ImageResizeError(f"Could not process image: {exc}") from exc
    finally:
        image.close()

    stem = _safe_stem(Path(original_name).stem)
    return ResizedImage(
        filename=f"{stem}.{extension}",
        content=content,
        width=width,
        height=height,
        original_size=original_size,
        output_size=len(content),
        format=pillow_format,
    )


def _open_image(file_obj) -> tuple[Image.Image, str]:
    try:
        with Image.open(file_obj) as opened:
            image_format = (opened.format or "").upper()
            if image_format not in SUPPORTED_INPUT_FORMATS:
                raise ImageResizeError(
                    f"Unsupported image format: {image_format or 'unknown'}. "
                    f"Use {', '.join(sorted(SUPPORTED_INPUT_FORMATS))}."
                )
            opened.load()
            image = ImageOps.exif_transpose(opened)
            if image is opened:
                image = opened.copy()
    except UnidentifiedImageError as exc:
        raise ImageResizeError("File is not a readable image.") from exc
    except Image.DecompressionBombError as exc:
        raise ImageResizeError("Image is too large to process safely.") from exc
    except ImageResizeError:
        raise
    except OSError as exc:
        raise ImageResizeError(f"Could not read image: {exc}") from exc

    return image, image_format


def _resolve_output_format(requested: str, source_format: str) -> tuple[str, str]:
    if requested in OUTPUT_FORMATS:
        return OUTPUT_FORMATS[requested]

    source_key = source_format.lower()
    if source_key in OUTPUT_FORMATS:
        return OUTPUT_FORMATS[source_key]

    return OUTPUT_FORMATS["png"]


def _prepare_mode(image: Image.Image, pillow_format: str) -> Image.Image:
    if pillow_format == "JPEG":
        if image.mode in ("RGBA", "LA", "P"):
            return _flatten_alpha(image)
        if image.mode not in ("RGB", "L"):
            return image.convert("RGB")
        return image

    if pillow_format == "WEBP" and image.mode not in ("RGB", "RGBA"):
        return image.convert("RGBA")

    if image.mode not in ("RGB", "RGBA", "L", "LA", "P"):
        return image.convert("RGBA")

    return image


def _flatten_alpha(image: Image.Image) -> Image.Image:
    """Composites transparency onto white so JPEG output has no black edges."""
    if image.mode in ("LA", "P"):
        image = image.convert("RGBA")
    background = Image.new("RGB", image.size, (255, 255, 255))
    background.paste(image, mask=image.getchannel("A"))
    return background


def _safe_stem(stem: str) -> str:
    cleaned = re.sub(r"[^\w.-]+", "-", stem).strip("-._")[:80]
    return cleaned or "image"
