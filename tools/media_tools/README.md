# Media Tools (`tools.media_tools`)

This Django app hosts local media utilities in `my_toolkit`.

---

## 1. Registered Tools

### Image Resizer
- **Slug**: `image_resizer`
- **URL Path**: `/tools/image_resizer/`
- **Category**: `Media`
- **Description**: Resize and convert JPG, PNG, WebP, BMP, and TIFF images in batches, with aspect-ratio control, quality settings, and ZIP download.

---

## 2. Architecture & Data Flow

- **Manifest**: Declared in [`manifest.py`](manifest.py) and registered in `settings.TOOL_MANIFESTS` via `'tools.media_tools.manifest:TOOLS'`.
- **URLs**: [`urls_resizer.py`](urls_resizer.py) defines the tool's routes; the registry mounts them at `/tools/image_resizer/`.
- **Processing**: [`imaging.py`](imaging.py) uses [Pillow](https://python-pillow.org/) to auto-rotate per EXIF, resize with Lanczos, and re-encode. Metadata is stripped from output.
- **Forms**: [`forms_resizer.py`](forms_resizer.py) validates file count, extensions, sizes, and target dimensions.
- **Views**: [`views_resizer.py`](views_resizer.py) processes uploads into a per-run folder under `data/media/image_resizer/<token>/`, writes a manifest, and serves previews, per-file downloads, and a ZIP.
- **Templates**:
  - `templates/tools/media_tools/resizer_index.html`: upload form and settings.
  - `templates/tools/media_tools/resizer_results.html`: batch summary, previews, and downloads.

---

## 3. Configuration & Limits

- **Dependency**: `pillow` (declared in `pyproject.toml`, installed with `uv sync`).
- **Input formats**: JPEG, PNG, WebP, BMP, TIFF.
- **Output formats**: JPEG, PNG, WebP (or keep the original when it is one of those; BMP/TIFF fall back to PNG).
- **Limits**: 20 files per run, 15 MB per file, target dimensions 1–10000 px.
- **Behavior**: images are fitted inside the target box and never upscaled unless "Allow upscaling" is checked. JPEG/WebP quality defaults to 85.
- **Storage**: no database records. Each run is saved under `data/media/image_resizer/<token>/` and listed in the gallery on the tool page. Batches are kept until you delete them.
- **Gallery**: the index page reads each run's `manifest.json` and shows the newest 12 batches with a thumbnail.

---

## 4. Tests

```bash
uv run python manage.py test tools.media_tools
```

Covers geometry math, format conversion, EXIF rotation, form validation, run creation, gallery listing, file/ZIP downloads, and token validation.
