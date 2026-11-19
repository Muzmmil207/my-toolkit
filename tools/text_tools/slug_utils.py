"""Slug generation helpers for the Slug Generator tool."""

from __future__ import annotations

from django.utils.text import slugify

# Separators exposed by the UI. The keys are the actual separator characters.
SEPARATORS: dict[str, str] = {
    "-": "Hyphen (-)",
    "_": "Underscore (_)",
}

MIN_MAX_LENGTH = 1
MAX_MAX_LENGTH = 200
MAX_TEXT_LENGTH = 50_000


def generate_slug(
    text: str,
    *,
    separator: str = "-",
    max_length: int | None = None,
    allow_unicode: bool = False,
) -> str:
    """
    Convert arbitrary text into a URL-safe slug.

    ``django.utils.text.slugify`` handles Unicode normalization, punctuation
    removal, whitespace collapsing, and lowercasing. This wrapper adds the
    configurable separator and optional length cap used by the tool.

    Returns an empty string when the input contains no letters or numbers.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if separator not in SEPARATORS:
        raise ValueError(f"Unsupported separator: {separator!r}")
    if max_length is not None:
        if not isinstance(max_length, int) or isinstance(max_length, bool):
            raise ValueError("max_length must be an integer or None")
        if not MIN_MAX_LENGTH <= max_length <= MAX_MAX_LENGTH:
            raise ValueError(
                f"max_length must be between {MIN_MAX_LENGTH} and {MAX_MAX_LENGTH}"
            )

    slug = slugify(text, allow_unicode=allow_unicode)

    if separator != "-":
        slug = slug.replace("-", separator)

    if max_length is not None and len(slug) > max_length:
        # Avoid leaving a dangling separator after truncation.
        slug = slug[:max_length].rstrip("-_")

    return slug
