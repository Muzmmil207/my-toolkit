# Slug Generator

Turn any text into a clean, URL-safe slug directly in the local toolkit.

## Purpose

The Slug Generator converts prose, titles, or pasted content into a lowercase
slug suitable for URLs, filenames, anchors, and permalinks. It runs entirely on
the local Django server and requires no third-party services.

## Usage

Open `/tools/slug_generator/`, paste or type text, and adjust the options:

| Option | Description |
|---|---|
| **Separator** | Use a hyphen (`-`) or underscore (`_`) between words. |
| **Max length** | Optional cap between 1 and 200 characters. Trailing separators are removed after truncation. |
| **Keep Unicode letters** | Preserves non-Latin scripts (for example `你好`, `Привет`, `العربية`) instead of stripping them. |

The slug updates as you type. Use **Copy** to copy the result, or submit the
form normally when JavaScript is unavailable.

## API

`POST /tools/slug_generator/api/slugify/` accepts either JSON or form-encoded
data and returns JSON:

```json
{
  "text": "Crème Brûlée & 10 Great Ideas!",
  "separator": "-",
  "max_length": 40,
  "allow_unicode": false
}
```

```json
{
  "status": "success",
  "slug": "creme-brulee-10-great-ideas",
  "length": 27
}
```

Validation failures return HTTP 400 with `{"status": "error", "message": "..."}`.

## Behavior and limits

- Text input is capped at 50,000 characters.
- Slugs are always lowercase.
- Accented Latin characters are normalized to ASCII by default
  (`Crème` becomes `creme`).
- Text containing only punctuation or symbols produces no slug and returns a
  clear validation error. Enable **Keep Unicode letters** for non-Latin text.
- The optional length cap accepts values from 1 to 200 characters. When no cap
  is set, the slug length follows the input (up to the 50,000-character text
  limit).

## Dependencies

None beyond Django. Slug normalization uses
`django.utils.text.slugify`.

## Tests

```bash
uv run python manage.py test tools.text_tools
```
