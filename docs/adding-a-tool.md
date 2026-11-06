# Adding a Tool to `my_toolkit`

This document defines the strict architectural contract and authoring workflow for adding new tools to `my_toolkit`. Future coding agents and contributors must adhere to this guide.

---

## 1. Core Architecture Principles

`my_toolkit` is a modular, local-first utility suite built on Django.

1. **Django Apps Host Tools**: Tools live inside Django apps under the `tools/` namespace (e.g., `tools/media_tools/` or `tools/pdf_utils/`).
2. **Single-Tool and Multi-Tool Apps**:
   - **Multi-tool apps**: When utilities share a functional domain, underlying third-party dependencies, or models (e.g., an image resizer, converter, and metadata viewer), group them in a single Django app (e.g. `tools/media_tools/`).
   - **Single-tool apps**: When a utility is self-contained or requires dedicated isolation, it can live in its own dedicated app (e.g. `tools/yt_downloader/`).
3. **Independent URL & Identity**: Regardless of whether an app hosts one tool or five, every tool has its own unique `slug` and is mounted at `/tools/<slug>/`.
4. **No Logic in `core`**: The `core/` app provides only the platform shell, homepage discovery, and manifest registry. Do not add tool-specific views, templates, or business logic to `core`.

---

## 2. The 16 Authoring Rules for Coding Agents

1. **Inspect before changing.** Read the `README.md`, this guide (`docs/adding-a-tool.md`), the registry (`core/tool_registry.py`), `templates/base.html`, and existing tools before making changes.
2. **Stay within scope.** Implement only the requested tool. Do not refactor unrelated tools or the platform unless strictly necessary, and clearly explain any shared change.
3. **Decide app placement and isolate tool features.** Determine whether the new tool belongs in an existing tool app under `tools/<app_name>/` or warrants a new Django app. Group related tools when they share a domain or helpers. Keep views, forms, URL configuration, templates, static files, and tests isolated.
4. **Register explicitly.** If a new app was created, add it to `INSTALLED_APPS` in `my_toolkit/settings.py`. Register the tool's manifest in `TOOL_MANIFESTS` (either via the app's `TOOLS` list or as an individual `TOOL_*` constant). Ensure each tool defines a globally unique `slug` and a valid `urlconf`.
5. **Use Django conventions.** Use standard Django views, forms, validation, ORM, migrations, URL routing, templates, and built-in test tools.
6. **Reuse the design system.** Extend `templates/base.html` and use standard Tailwind CSS classes. Preserve a consistent layout, but do not force an unsuitable workflow on a tool.
7. **Choose execution deliberately.** Process locally in the browser or on the Python server according to the tool's needs. Do not assume every tool requires a database or server round-trip.
8. **Persist only when required.** If data needs to survive restarts, define app- or tool-specific models and migrations. Store file contents in `MEDIA_ROOT` via Django's storage APIs—never store large binary blobs in SQLite database columns.
9. **Keep dependencies minimal.** Always check if Python's standard library or Django already fulfills the need. Add a package only when essential, using `uv add <package>`; never install packages globally or silently introduce unneeded libraries.
10. **Handle files safely.** Validate file extensions and actual file content, enforce reasonable upload size limits, generate safe server-side filenames, avoid trusting user-supplied paths, and ensure temporary files are deleted in both success and error branches.
11. **Handle remote URLs safely.** If fetching remote URLs, validate protocols (`http`/`https`), block requests to private/loopback IP addresses (prevent SSRF), enforce timeouts, and sanitize errors so secrets are never logged.
12. **Handle long work appropriately.** Avoid blocking the request/response cycle. For local tools requiring long processing, use streaming responses or background worker threads where necessary; do not add Celery or Redis by default.
13. **Make failures understandable.** Provide clear, actionable validation and error messages in the UI. Never expose raw stack traces or internal secrets to the user.
14. **Test the complete workflow.** Write tests covering normal inputs, invalid inputs, edge cases, and file cleanup. Run `uv run python manage.py test` and verify that all tests pass.
15. **Update documentation.** Document the tool's purpose, inputs, outputs, dependencies, limits, and usage instructions in the relevant app documentation or README.
16. **Report changes precisely.** In the final response, summarize files changed, dependencies added, migrations applied, test commands run, and any known limitations. Never claim a test passed unless you executed it.

---

## 3. Tool Manifest Specification

Each tool is declared as an instance of `ToolManifest` (imported from `core.tool_registry`):

```python
from core.tool_registry import ToolManifest

TOOL = ToolManifest(
    slug="image_resizer",               # URL-safe unique identifier (lowercase, digits, dashes, underscores)
    name="Image Resizer",               # Human-readable title
    description="Resize and optimize JPG, PNG, and WebP images locally.",
    category="Media",                   # Category name for filtering
    keywords=("image", "resize", "convert", "optimize"), # Searchable keywords
    urlconf="tools.media_tools.urls_resizer",            # Python import path to urlconf module
    order=10,                          # Display ordering on homepage (lower appears earlier)
)
```

### Multi-Tool App Manifest (`manifest.py`)
If an app hosts multiple tools, export a list or tuple `TOOLS`:

```python
from core.tool_registry import ToolManifest

IMAGE_RESIZER = ToolManifest(
    slug="image_resizer",
    name="Image Resizer",
    description="Resize images to specific dimensions.",
    category="Media",
    keywords=("image", "resize"),
    urlconf="tools.media_tools.urls_resizer",
    order=10,
)

AUDIO_EXTRACTOR = ToolManifest(
    slug="audio_extractor",
    name="Audio Extractor",
    description="Extract audio track from video files.",
    category="Media",
    keywords=("audio", "video", "mp3"),
    urlconf="tools.media_tools.urls_extractor",
    order=20,
)

# Export all tools from this app
TOOLS = [IMAGE_RESIZER, AUDIO_EXTRACTOR]
```

### Registering in `my_toolkit/settings.py`

In `my_toolkit/settings.py`:

```python
INSTALLED_APPS = [
    ...
    'tools.media_tools',
]

TOOL_MANIFESTS = [
    # Exporting a list of tools from a multi-tool app:
    "tools.media_tools.manifest:TOOLS",
    
    # Or registering an individual ToolManifest constant:
    # "tools.media_tools.manifest:IMAGE_RESIZER",
]
```

---

## 4. Step-by-Step: Adding a New Tool App

### Step 1: Create the App Directory
If adding a new app (e.g. `tools/text_tools/`):

```bash
uv run python manage.py startapp text_tools tools/text_tools
```

Ensure `tools/text_tools/apps.py` configures `name = 'tools.text_tools'`.

### Step 2: Implement Tool Views and URLs
Create `tools/text_tools/urls.py` with standard `urlpatterns`:

```python
# tools/text_tools/urls.py
from django.urls import path
from tools.text_tools import views

urlpatterns = [
    path('', views.index, name='index'),
]
```

### Step 3: Create the Manifest
Create `tools/text_tools/manifest.py`:

```python
from core.tool_registry import ToolManifest

TOOL = ToolManifest(
    slug="json_formatter",
    name="JSON Formatter & Validator",
    description="Format, validate, and inspect JSON payloads locally.",
    category="Text",
    keywords=("json", "format", "prettify", "validate"),
    urlconf="tools.text_tools.urls",
    order=30,
)
```

### Step 4: Register in `settings.py`
Add to `INSTALLED_APPS` and `TOOL_MANIFESTS`:

```python
INSTALLED_APPS = [
    ...
    'tools.text_tools',
]

TOOL_MANIFESTS = [
    ...
    'tools.text_tools.manifest:TOOL',
]
```

### Step 5: Add Templates
Create `tools/text_tools/templates/tools/text_tools/index.html`:

```html
{% extends "base.html" %}

{% block title %}JSON Formatter — my_toolkit{% endblock %}

{% block content %}
<div class="space-y-6">
  <div class="border-b border-slate-200 pb-4">
    <h1 class="text-2xl font-bold text-slate-900">JSON Formatter</h1>
    <p class="text-sm text-slate-600">Format and validate JSON payloads.</p>
  </div>
  <!-- Tool Form / Interface -->
</div>
{% endblock %}
```

### Step 6: Write Tests
Create `tools/text_tools/tests/test_json_formatter.py` and verify:

```bash
uv run python manage.py test tools.text_tools
uv run python manage.py test
```

---

## 5. Adding a Tool to an Existing Multi-Tool App

When a new utility fits an existing app (e.g., adding an SVG cleaner to `tools/media_tools/`):

1. **Create the Tool View**: Add `tools/media_tools/views_svg.py` (or view function in `views.py`).
2. **Create the Tool URLconf**: Add `tools/media_tools/urls_svg.py` with its `urlpatterns`.
3. **Define its Manifest**: In `tools/media_tools/manifest.py`, define the new `ToolManifest` and append it to the `TOOLS` list.
4. **Create Templates**: Under `tools/media_tools/templates/tools/media_tools/svg_cleaner.html`.
5. **Add Tests**: Add test cases to `tools/media_tools/tests/`.
6. **Verify**: Run `uv run python manage.py test` to ensure slug uniqueness, valid routes, and passing assertions.

---

## 6. Reusable Tool Starter Templates

To maintain design consistency with the Stitch Calm Utility design system, four modular starter templates are provided under `templates/tool_starter_templates/`. Future agents should inherit from one of these when building tool UIs:

| Starter Template | Use Case | Example Utilities |
|---|---|---|
| `tool_starter_templates/file_batch_workspace.html` | Drag & drop file uploads, queue management, batch conversions | Image resizers, format converters, audio extractors |
| `tool_starter_templates/text_media_workspace.html` | Multi-line text input, synthesis, waveform player | Text-to-speech, markdown formatters, code generators |
| `tool_starter_templates/url_inspector_workspace.html` | URL input bar, media preview, key-value metadata inspection | YouTube metadata, OpenGraph scrapers, HTTP inspectors |
| `tool_starter_templates/transcript_viewer_workspace.html` | URL / source fetch, dialogue search, timestamped viewer, SRT/VTT export | YouTube transcripts, subtitle converters, podcast captioning |

### Example: Extending a Starter Template

```html
{% extends "tool_starter_templates/file_batch_workspace.html" %}

{% block tool_name %}SVG Optimizer{% endblock %}
{% block tool_name_badge %}SVG Optimizer{% endblock %}
{% block tool_icon %}vector_graphics{% endblock %}
{% block tool_header_title %}SVG Vector Optimizer{% endblock %}
{% block tool_description %}Clean, minify, and strip unused metadata from SVG graphics locally.{% endblock %}

{% block settings_form_fields %}
  <label class="block font-label-sm text-label-sm text-on-surface mb-1">Minification Level</label>
  <select class="w-full h-9 px-3 rounded-lg bg-surface-container-low border border-outline-variant/40">
    <option>Aggressive (Remove all metadata)</option>
    <option>Safe (Preserve viewBox & dimensions)</option>
  </select>
{% endblock %}
```

