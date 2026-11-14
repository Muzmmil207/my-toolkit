# My Toolkit

A private, locally run collection of small personal utilities and developer tools built on Django and Tailwind CSS.

---

## 1. Overview & Purpose

`my_toolkit` is a **local-first personal toolkit**. It provides a single, unified local web interface (`http://127.0.0.1:8000`) for launching utilities, formatters, media converters, and offline helpers.

The project foundation is engineered specifically for modular extensibility:
- Shared navigation, responsive shell, and Tailwind styling.
- Extensible tool registry supporting both **single-tool** and **multi-tool** Django apps.
- Local SQLite database and local media storage for tools that require persistence.
- Zero boilerplate required for simple tools, while offering full Django ORM and template power for complex workflows.

---

## 2. Technology Stack & Dependency Policy

| Component | Technology |
|---|---|
| **Language** | Python 3.12+ |
| **Package & Environment Manager** | `uv` |
| **Backend Framework** | Django 6.1+ |
| **Database** | SQLite (located in `data/db.sqlite3`) |
| **Frontend Styling** | Tailwind CSS v3 (`forms`, `container-queries` plugins, compiled via `pnpm`) |
| **Frontend Assets** | Self-hosted local fonts (Inter, JetBrains Mono) & Material Symbols (offline) |
| **Frontend Scripts** | Vanilla JavaScript |
| **Test Runner** | Django built-in test framework |

### Dependency Policy
- **Minimal Initial Dependencies**: Django is the only application runtime dependency at scaffold time.
- **Strict Per-Tool Additions**: Future utilities must only add external libraries (e.g. Pillow, yt-dlp, beautifulsoup4) when strictly needed for that specific tool, using `uv add <package>`. Never preinstall hypothetical dependencies or global packages.

---

## 3. Prerequisites

- **Python**: 3.12 or newer.
- **`uv`**: Installed on your system ([astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/)).
- **`pnpm` & Node.js**: Installed on your system for compiling Tailwind CSS when updating templates.
- **Offline-First**: The repository commits compiled `static/css/app.css` and local fonts, so the application runs 100% styled offline out of the box with zero runtime internet connection.

---

## 4. Setup & Day-to-Day Commands

All commands use `uv run` so you never need to manually activate `.venv`.

### First-Time Setup

```bash
# 1. Clone repository and navigate to root directory
cd my-toolkit

# 2. Synchronize environment and dependencies
uv sync

# 3. Apply initial database migrations
uv run python manage.py migrate

# 4. Verify system checks
uv run python manage.py check

# 5. Run automated tests
uv run python manage.py test

# 6. Start the local development server (loopback only)
uv run python manage.py runserver 127.0.0.1:8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

### Windows PowerShell Commands

On Windows 11 PowerShell, run:

```powershell
uv sync
uv run python manage.py migrate
uv run python manage.py check
uv run python manage.py test
uv run python manage.py runserver 127.0.0.1:8000
```

#### One-Click Launch (Windows)

Double-click `run.cmd` (or search "my-toolkit" in the Start menu) to start the server and open the app in your browser. A second launch while it's already running just reopens the browser tab. Close the console window or press `Ctrl+C` to stop the server.

### Tailwind CSS Frontend Commands (via `pnpm`)

The repository already comes with pre-compiled CSS and fonts so running `pnpm` is not required to run the app. When modifying HTML templates or creating new tools that introduce Tailwind classes:

```powershell
# 1. Install frontend dependencies (first time only)
pnpm install

# 2. Build and minify CSS bundle for static/css/app.css
pnpm run build

# 3. Or watch templates and auto-recompile CSS on changes
pnpm run watch

# 4. Or run Django development server + Tailwind watch concurrently
pnpm run dev
```

---

## 5. Repository Structure

```text
my-toolkit/                     # Repository & project root
├── manage.py                   # Django CLI entrypoint
├── pyproject.toml              # Project dependencies and metadata
├── uv.lock                     # Committed exact dependency lockfile
├── .python-version             # Python version pin (3.12)
├── .gitignore                  # Ignores .venv, sqlite db, media, temp files, and secrets
├── README.md                   # Project documentation and agent instructions
├── package.json                # Frontend package configuration (Tailwind & dev scripts)
├── pnpm-lock.yaml              # Committed exact pnpm lockfile
├── tailwind.config.js          # Tailwind CSS design system and content paths
├── my_toolkit/                 # Django configuration package (settings & root URLs)
│   ├── __init__.py
│   ├── settings.py             # Configures apps, paths, and TOOL_MANIFESTS
│   ├── urls.py                 # Dynamically mounts core and registered tools
│   ├── asgi.py
│   └── wsgi.py
├── core/                       # Shared platform app (no tool-specific logic)
│   ├── __init__.py
│   ├── apps.py
│   ├── views.py                # Homepage view with search and category filtering
│   ├── urls.py                 # Homepage route
│   ├── tool_registry.py        # Typed ToolManifest and dynamic manifest loader
│   ├── tests.py                # Platform scaffold and registry tests
│   └── templates/
│       └── core/
│           └── home.html       # Homepage with live search & empty-state presentation
├── tools/                      # Namespace package for future tool apps
│   └── __init__.py
├── templates/
│   └── base.html               # Shared base layout with offline styles and navigation
├── static/
│   ├── fonts/                  # Self-hosted woff2 fonts (Inter, JetBrains Mono, Material Symbols)
│   ├── css/
│   │   ├── input.css           # Tailwind source CSS with @font-face and custom rules
│   │   └── app.css             # Compiled, minified CSS bundle
│   └── js/
│       └── app.js              # Client-side instant search & keyboard shortcuts
├── data/                       # Local persistent data (never committed)
│   ├── db.sqlite3              # SQLite database
│   └── media/                  # Persistent uploaded/generated tool files
├── temp/                       # Temporary scratch space for processing (never committed)
└── docs/
    ├── implementation_plan.md  # Architectural plan and scaffold spec
    └── adding-a-tool.md        # Detailed authoring contract for adding tools
```

> **Note on naming**: The outer root directory `my-toolkit` is the repository root; the inner `my_toolkit/` folder is the Django configuration package containing `settings.py` and `urls.py`.

---

## 6. Tool-App Architecture & Multi-Tool Support

Tools are organized inside Django apps under `tools/`. 

### Single-Tool vs. Multi-Tool Apps
- **Multi-Tool App**: If several tools share a common functional domain, libraries, or data models (e.g. `tools/media_tools/` containing an image resizer, an audio extractor, and a format converter), they live together in a single Django app.
- **Single-Tool App**: If a utility is self-contained or requires dedicated isolation, it can live in its own app (e.g. `tools/yt_downloader/`).

### Registration Contract (`TOOL_MANIFESTS`)
Every tool exports a typed `ToolManifest`:
- `slug`: Globally unique URL-safe identifier (e.g. `'image_resizer'`).
- `name`: Display title.
- `description`: Short explanation.
- `category`: Category identifier.
- `keywords`: Searchable tags tuple.
- `urlconf`: Import path to the tool's URL configuration module.
- `order`: Display order on the homepage.

In `my_toolkit/settings.py`, register tools using import strings:
```python
TOOL_MANIFESTS = [
    # Export an iterable/list of tools from a multi-tool app:
    "tools.media_tools.manifest:TOOLS",
    
    # Or export a single ToolManifest constant:
    "tools.standalone_tool.manifest:TOOL",
]
```

The platform's root URL dispatcher dynamically includes each tool's routes under `/tools/<slug>/`.

---

## 7. How to Add a New Tool

For complete details, see [docs/adding-a-tool.md](docs/adding-a-tool.md).

### Quick Summary:
1. **Choose App Placement**:
   - Add to an existing app under `tools/<app_name>/` if it shares a domain.
   - Or create a new app with `uv run python manage.py startapp <app_name> tools/<app_name>`.
2. **Implement View & URLconf**:
   - Create your view function/class and URL patterns in the tool app.
3. **Define Manifest**:
   - In `tools/<app_name>/manifest.py`, define a `ToolManifest` and export it individually (`TOOL`) or in a list (`TOOLS`).
4. **Register**:
   - Ensure the app is in `INSTALLED_APPS` (if new).
   - Add the manifest import string to `TOOL_MANIFESTS` in `my_toolkit/settings.py`.
5. **Add Templates & Tests**:
   - Extend `base.html`.
   - Write tests in `tools/<app_name>/tests/` and verify with `uv run python manage.py test`.

---

## 8. Agent Prompt for Future Coding Tasks

Copy and paste this instruction block when asking a future AI coding assistant to implement a new tool:

```text
You are implementing a new tool in the `my_toolkit` project.
Follow these mandatory instructions:
1. Read `README.md` and `docs/adding-a-tool.md` thoroughly before writing any code.
2. Check whether the requested tool belongs to an existing tool app under `tools/` or requires creating a new Django app.
3. Keep the tool isolated. Do not modify `core/` or unrelated tools.
4. If third-party packages are strictly necessary for this tool, install them using `uv add <package>`. Do not preinstall unused libraries.
5. Define the tool's `ToolManifest` in `manifest.py` and register it in `my_toolkit/settings.py` (`TOOL_MANIFESTS` and `INSTALLED_APPS` if a new app was created).
6. Use standard Django views, forms, templates extending `base.html`, and Tailwind CSS styling.
7. If data persistence is required, use Django models and store files in `data/media/` via Django's storage API. Use `temp/` for temporary scratch processing.
8. Add automated tests covering normal operations, edge cases, and cleanup.
9. Verify that `uv run python manage.py check` and `uv run python manage.py test` pass with zero errors.
10. In your final response, summarize files changed, dependencies added (if any), tests executed, and instructions on how to use the tool.
```

---

## 9. Local Storage & Security Notes

- **Loopback Only**: The server is configured for `127.0.0.1` and `localhost` only. It is not intended for public hosting or multi-user access.
- **Database**: SQLite database is kept at `data/db.sqlite3`.
- **Media**: Persistent uploads and outputs go to `data/media/`.
- **Temporary Files**: Use `settings.TEMP_DIR` (`temp/`) for temporary processing. Both `data/*.sqlite3*`, `data/media/*`, and `temp/*` are excluded from git.
- **Offline Tailwind & Fonts**: The project compiles Tailwind CSS locally into `static/css/app.css` and bundles font files locally in `static/fonts/`. No internet connection is needed to render typography, icons, or design styles.
