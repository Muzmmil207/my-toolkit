# `my_toolkit` — Implementation Plan

## 1. Objective

Set up the foundation for **`my_toolkit`**, a private, locally run collection of small utilities. The project will use Django so individual tools and tool apps can store structured results and files when their requirements call for persistence.

**This assignment is a scaffold only.** The coding agent must prepare the project, establish the conventions and shared foundations needed to add tools later, and write an agent-friendly `README.md`. It must not implement any actual utility (image conversion, text-to-speech, YouTube tools, or otherwise).

The foundation must make it straightforward to add tools with different workflows and processing needs—whether standalone or grouped within multi-tool apps—while keeping their code, templates, models, and tests isolated.

## 2. Scope and non-goals

### In scope

- Create a working Django project named `my_toolkit`.
- Use `uv` to create and manage the Python development environment.
- Keep dependencies minimal: Django is the only initial runtime dependency.
- Use Django templates, ordinary HTML, lightweight vanilla JavaScript, and the Tailwind CDN script specified below.
- Establish a modular convention for Django tool apps, allowing an app to host one or multiple related tools.
- Configure local SQLite persistence and local media/temp directories.
- Create a simple, polished empty-state homepage and a shared base layout.
- Create a comprehensive `README.md` explaining project setup and how future coding agents must add tools.
- Add basic project checks and tests for the scaffold itself.

### Explicitly out of scope

- Do not build any real tools or demo tools.
- Do not add sample utility functionality just to demonstrate the architecture.
- Do not add authentication, user accounts, teams, billing, cloud storage, or deployment infrastructure.
- Do not add Django REST Framework, FastAPI, Celery, Redis, HTMX, Alpine.js, React, Vue, Node.js, a frontend build pipeline, or a CSS build pipeline.
- Do not install tool-specific libraries such as Pillow, FFmpeg wrappers, `yt-dlp`, speech/TTS libraries, HTTP clients, or scraping packages.
- Do not add a database server. SQLite is sufficient for the local application.
- Do not implement a generic result/history model before a real tool demonstrates that it needs one.

If a future tool needs an additional dependency, that dependency must be evaluated and added specifically for that tool—not preinstalled for hypothetical future use.

## 3. Technology decisions

| Area | Decision |
|---|---|
| Project name | `my_toolkit` |
| Backend | Django (latest stable release supported by the selected Python version) |
| Python environment and dependency management | `uv` |
| Initial Python baseline | Python 3.12 or newer, subject to the selected Django release's support matrix |
| Database | SQLite, using Django ORM and migrations |
| HTML rendering | Django templates |
| Styling | The user-provided Tailwind Play CDN script |
| Browser interaction | Vanilla JavaScript and native browser APIs |
| File persistence | Local filesystem, with Django storage settings |
| Automated tests | Django's built-in test framework |

### Dependencies

Django must be the only initial application dependency. Use Python's standard library and Django's built-in features wherever practical. Do not install a separate test runner, formatter, linter, environment-variable loader, API framework, or frontend package as part of this setup.

Use `uv add django` to add Django to `pyproject.toml`, let `uv` resolve a compatible stable release, and commit the generated `uv.lock`. Do not manually edit the lockfile.

### Tailwind CSS

Use the exact script supplied by the user once in the shared base template's `<head>`:

```html
<script src="https://cdn.tailwindcss.com?plugins=forms,container-queries"></script>
```

Do not install npm, Node.js, Tailwind CLI, PostCSS, or a frontend bundler. The Play CDN requires an internet connection and is intended for development use; this is acceptable for this local-first project. Keep custom project CSS in a normal static CSS file so it can be moved to a compiled/local Tailwind setup later without redesigning templates.

## 4. Project structure

Create a structure along these lines (minor Django-generated differences are acceptable, but preserve the separation of responsibilities):

```text
my_toolkit/
├── manage.py
├── pyproject.toml
├── uv.lock
├── .python-version
├── .gitignore
├── README.md
├── my_toolkit/                 # Django project configuration package
│   ├── __init__.py
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
├── core/                       # Shared platform app; no tool-specific logic
│   ├── __init__.py
│   ├── apps.py
│   ├── views.py
│   ├── urls.py
│   ├── tool_registry.py
│   ├── tests.py
│   └── templates/
│       └── core/
│           └── home.html
├── tools/                      # Namespace/package for future tool apps (single- or multi-tool)
│   └── __init__.py
├── templates/
│   └── base.html
├── static/
│   ├── css/
│   │   └── app.css
│   └── js/
│       └── app.js
├── data/                       # Local database and persistent uploaded/generated files
├── temp/                       # Temporary processing files; never committed
└── docs/
    └── adding-a-tool.md        # Detailed tool-authoring contract, linked from README
```

The root `my_toolkit/` directory is the repository/project root; the inner `my_toolkit/` directory is the Django settings package. Keep these names intentional and explain the distinction in the README.

The `tools` package is a namespace for future Django apps. An app may host a single utility or group multiple related tools. Do not create a fake tool app or placeholder tool. The initial tool registry must be empty and the homepage must show a helpful empty state.

## 5. Django foundation

### Project and apps

- Create the Django project package as `my_toolkit`.
- Create one shared Django app named `core` for the homepage, shared platform views, and tool registry.
- Keep tool-specific functionality out of `core`.
- Keep Django's standard built-in apps and middleware where appropriate; do not add third-party Django apps.
- Configure templates and static files centrally.
- Keep the development experience straightforward: `uv run python manage.py runserver` should start the site.

### Local-only defaults

- Bind the documented development server to `127.0.0.1`; do not expose it on the local network by default.
- Set local development settings suitable for running the project on the user's own machine.
- Keep `DEBUG` and development-only secret settings clearly marked as local-development settings. Do not describe the project as production-ready.
- Configure `ALLOWED_HOSTS` for local development hosts only.
- Retain Django's CSRF protection for POST requests.
- Do not introduce authentication screens or require a login to use the local toolkit.

### Database and file locations

- Use SQLite through Django's built-in database backend.
- Store the SQLite database under `data/` (for example, `data/db.sqlite3`).
- Configure `MEDIA_ROOT` to a persistent local directory under `data/` (for example, `data/media/`).
- Configure a separate temporary processing directory under `temp/`.
- Create required directories automatically when the application starts or when settings are initialized; do not require the user to create them manually.
- Add database, media, temporary, cache, and virtual-environment files to `.gitignore` as appropriate. Keep only safe placeholder files such as `.gitkeep` if empty directories must appear in version control.
- Use Django models and migrations for structured tool data. Store file contents on disk and store paths/metadata in the database rather than putting large file blobs directly into model fields.
- Do not create a universal `ToolResult` model at scaffold time. Individual tool apps must define models that match their own data and retention needs.

## 6. Extensible tool architecture

### Django tool apps and multi-tool support

Every future utility lives within a Django app under `tools/`, using a descriptive snake_case package name (for example, `tools/media_tools/` or `tools/text_utilities/`).

**A single Django app may host a single utility or multiple related tools:**

- **Multi-tool apps:** When tools share a common functional domain, third-party libraries, data models, or service helpers (for example, an image resizer, format converter, and optimizer grouped into `tools/image_tools/`), they should live together in the same Django app.
- **Single-tool apps:** When a utility is self-contained or requires distinct architectural isolation, it can live in its own dedicated Django app (for example, `tools/yt_downloader/`).

Whether an app hosts one tool or several:

- Each tool has its own unique `slug` and metadata in the manifest.
- Each tool defines its own views, URL patterns (or dedicated `urlconf` module), input forms, templates, and tests.
- Tools within the same app may share database models, migrations, and service helpers where appropriate.
- Tools must not put their implementation in `core`, modify another app's internals, or create cross-app dependencies.

### Expected structure for future tool apps

```text
tools/
├── multi_tool_app/              # Django app hosting multiple related tools
│   ├── __init__.py
│   ├── apps.py
│   ├── manifest.py              # Exports TOOLS = [TOOL_A, TOOL_B] (or individual manifests)
│   ├── models.py                # Shared models for tools within this app (if needed)
│   ├── services.py              # Shared business/processing logic (or services/ package)
│   ├── migrations/
│   ├── urls/                    # Tool URLconfs (or urls_tool_a.py / urls_tool_b.py)
│   │   ├── __init__.py
│   │   ├── tool_a.py
│   │   └── tool_b.py
│   ├── views/                   # Tool views (or views_tool_a.py / views_tool_b.py)
│   │   ├── __init__.py
│   │   ├── tool_a.py
│   │   └── tool_b.py
│   ├── forms/                   # Tool-specific forms
│   │   ├── tool_a.py
│   │   └── tool_b.py
│   ├── templates/
│   │   └── tools/
│   │       └── multi_tool_app/
│   │           ├── tool_a/
│   │           └── tool_b/
│   ├── static/
│   │   └── tools/
│   │       └── multi_tool_app/
│   └── tests/
│       ├── __init__.py
│       ├── test_tool_a.py
│       └── test_tool_b.py
└── single_tool_app/             # Simpler layout for a standalone single-tool app
    ├── __init__.py
    ├── apps.py
    ├── manifest.py              # Exports TOOL = ToolManifest(...)
    ├── urls.py
    ├── views.py
    ├── forms.py
    ├── models.py
    ├── services.py
    ├── admin.py
    ├── migrations/
    ├── templates/
    │   └── tools/
    │       └── single_tool_app/
    ├── static/
    │   └── tools/
    │       └── single_tool_app/
    └── tests/
        ├── __init__.py
        └── test_tool.py
```

Do not create empty files that are not needed by a particular tool. The structure is a convention, not a requirement to add unnecessary layers to every small utility.

### Tool manifest and registry

Create a small, explicit registry in `core/tool_registry.py`. Define a typed tool metadata structure using Python's standard library (for example, a frozen dataclass) with at least:

- `slug`: stable URL-safe identifier (globally unique across all tools).
- `name`: human-readable tool name.
- `description`: short explanation of the tool.
- `category`: category identifier.
- `keywords`: searchable terms.
- `urlconf`: the tool's Django URL configuration module (e.g., `"tools.media_tools.urls.tool_a"` or `"tools.example_tool.urls"`).
- `order`: optional display ordering.

Use an explicit list of manifest import paths in Django settings (initially empty). An app is added to `INSTALLED_APPS`, and its tool manifests are registered in `TOOL_MANIFESTS`. To cleanly support apps that define single or multiple tools, the registry accepts both individual `ToolManifest` instances and collections/iterables of `ToolManifest` instances:

- Django setting: `TOOL_MANIFESTS = []` (a list of import strings).
- Manifest import string format: `"tools.<app_name>.manifest:<ATTRIBUTE>"`.
  - For a single-tool app: `"tools.example_tool.manifest:TOOL"` (pointing to a `ToolManifest` instance).
  - For a multi-tool app: `"tools.media_tools.manifest:TOOLS"` (pointing to a list or tuple of `ToolManifest` instances), or multiple individual entries pointing to specific tool manifest constants (e.g., `"tools.media_tools.manifest:IMAGE_RESIZER"`).
- Each tool's manifest specifies its own `ToolManifest` instance with its unique `slug` and dedicated `urlconf`.
- The shared registry imports each configured path using Python's standard-library `importlib`. If the imported object is an iterable (list/tuple), the registry unpacks and registers each `ToolManifest`; if it is a single `ToolManifest`, it registers it directly.

A future tool app must be added to `INSTALLED_APPS` (if not already present) and its tool manifest(s) added to `TOOL_MANIFESTS`. The root URL configuration should include registered tools under `/tools/<slug>/` and the homepage should consume the same registry. The registry should validate required metadata, reject duplicate slugs across all apps and tools, reject invalid URL configuration references, and expose a stable ordered list.

Keep registration explicit and documented. Do not implement filesystem scanning, plugin execution, runtime code loading, or a complex plugin framework. Adding a tool should be predictable and reviewable.

The project's root URL configuration should include each registered tool's URL configuration beneath a consistent prefix:

```text
/tools/<tool-slug>/
```

The shared homepage should display tools from the registry, not from a hardcoded list. With no tools registered, it should render a designed empty state rather than an error or a fake example card.

### Shared platform responsibilities

`core` and shared templates may provide reusable platform behavior such as:

- Homepage and tool discovery.
- Search/filtering over manifest metadata.
- Category navigation based on registered tools.
- Recently used and favorite tool UI only when it can be implemented without adding unnecessary persistence or dependencies; otherwise document it as a later enhancement.
- Shared page shell, navigation, typography, spacing, buttons, form styles, alerts, and responsive behavior.
- Shared helpers for safe file handling only when there is a genuinely common requirement.

Do not force every tool into a universal input/output form. The platform provides consistent visual conventions; each tool is free to implement the interaction pattern appropriate to its task.

## 7. User interface foundation

Create a clean, responsive base experience with:

- A shared base template containing document metadata, the Tailwind CDN script, static CSS/JS references, and common layout regions.
- A restrained header/navigation area with the project name `my_toolkit`.
- A main content container with a clear responsive width and spacing system.
- A homepage that introduces the toolkit, offers a search field or a clearly prepared search area, and displays registered tools from the registry.
- A polished empty state explaining that no tools have been added yet.
- Consistent focus states, keyboard navigation, readable contrast, semantic HTML, and responsive behavior.
- Minimal custom CSS in `static/css/app.css`; avoid introducing a large design framework.

Do not spend time designing an elaborate dashboard before any tools exist. The goal is a well-finished shell that future tool pages can share.

## 8. Tool authoring rules for future coding agents

Document these rules in both `README.md` and `docs/adding-a-tool.md` so future agents can follow them without needing the original conversation.

1. **Inspect before changing.** Read the README, this tool-authoring guide, the registry, the shared base template, and an existing tool before making changes. If no tool exists yet, follow the documented structure.
2. **Stay within scope.** Implement only the requested tool. Do not refactor unrelated tools or the platform unless required, and explain any necessary shared change.
3. **Decide app placement and isolate tool features.** Determine whether the new tool belongs in an existing tool app under `tools/<app_name>/` (e.g., adding an image tool to an existing `image_tools` app) or warrants a new Django app. Group related tools in the same app when they share a domain, models, or service helpers. Regardless of placement, keep each tool's views, forms, URL configuration, templates, static files, and tests isolated and namespaced. Never put tool implementation in `core` or create cross-app dependencies.
4. **Register explicitly.** If a new Django app was created, add it to `INSTALLED_APPS`. Register the tool's manifest in `TOOL_MANIFESTS` (either by exporting it through the app's `TOOLS` list or as an individual manifest constant). Ensure each tool defines a globally unique `slug` and a valid `urlconf`. Follow the existing registry contract rather than inventing a second one.
5. **Use Django conventions.** Use Django views, forms, validation, ORM, migrations, URL routing, templates, and built-in test tools where appropriate.
6. **Reuse the design system.** Extend the shared shell and components where helpful. Preserve a consistent experience, but do not force an unsuitable generic workflow on a tool.
7. **Choose execution deliberately.** Process locally in the browser or on the Python server according to the tool's requirements. Explain the choice. Do not assume every tool needs a server request or a database.
8. **Persist only when required.** If results need to survive a restart, define app- or tool-specific models and migrations. Store files through Django's storage configuration; keep large file contents out of SQLite records.
9. **Keep dependencies minimal.** Check whether Python's standard library or Django already provides the required capability. Add a package only when necessary for the requested tool, using `uv add <package>`; never install packages globally or silently add unrelated dependencies.
10. **Handle files safely.** Validate file extensions and actual content where practical, enforce reasonable size limits, use generated server-side filenames, avoid trusting user-supplied paths, and clean up temporary files on success and failure.
11. **Handle remote URLs safely.** If a tool fetches a URL, validate the scheme and destination, defend against server-side request forgery and redirects to private/local addresses, use timeouts, and do not expose secrets in errors or logs.
12. **Handle long work appropriately.** Avoid blocking the request loop with expensive CPU or blocking I/O. For a local first version, use a straightforward worker thread/process or streaming approach only when needed; do not add Celery or Redis by default.
13. **Make failures understandable.** Provide actionable validation and processing errors. Do not expose stack traces or secrets in the UI.
14. **Test the complete workflow.** Add tests for normal inputs, invalid inputs, edge cases, and persistence/cleanup where relevant. Run the Django test suite and system checks.
15. **Update documentation.** Add or update the tool's README/documentation with purpose, inputs, outputs, dependencies, execution mode, persistence behavior, limits, and how to use it.
16. **Report changes precisely.** In the final agent response, summarize files changed, dependencies added (if any), migrations, checks/tests run, and any known limitations. Never claim a test passed unless it was run.

## 9. `uv` setup and expected commands

The coding agent must use `uv` for the environment. Do not use `pip install` as the project dependency-management workflow.

Expected setup flow (adapt only if the installed `uv` version requires a small syntax adjustment):

```bash
uv init --bare --python 3.12 --pin-python
uv add django
uv sync
```

Then create the Django project files in the repository root using Django's `startproject` command, avoiding an extra nested repository directory:

```bash
uv run django-admin startproject my_toolkit .
uv run python manage.py startapp core
```

The agent should then configure the project, create templates/static directories, add the core app and registry, and write the README and tool-authoring guide.

The expected day-to-day commands are:

```bash
# Install/synchronize exactly the dependencies declared by the project
uv sync

# Create/update database schema
uv run python manage.py migrate

# Run project checks
uv run python manage.py check

# Run tests
uv run python manage.py test

# Start the local server (loopback only)
uv run python manage.py runserver 127.0.0.1:8000
```

Document Windows PowerShell commands where they differ. Prefer `uv run ...` so the user does not need to manually activate `.venv`.

Commit `pyproject.toml`, `uv.lock`, and `.python-version`. Do not commit `.venv/`, SQLite database files, uploaded/generated media, temporary files, or environment secrets.

## 10. README.md requirements

The README is a core deliverable, not an afterthought. Write it for both the project owner and future coding agents.

It must contain:

1. Project name and concise purpose.
2. Clear statement that this is a local-first personal toolkit.
3. Technology stack and dependency policy.
4. Prerequisites, including Python and `uv`.
5. First-time setup instructions using `uv`.
6. Commands to migrate, check, test, and run the server.
7. Explanation of the repository structure and the difference between the root directory and Django configuration package.
8. Explanation of the tool-app architecture (explaining how an app can host single or multiple tools) and manifest registry.
9. A step-by-step **How to add a new tool** section (addressing both adding a tool to an existing app and creating a new tool app).
10. A copyable instruction block/prompt that the owner can give a future coding agent. The prompt must tell the agent to read the README and `docs/adding-a-tool.md`, implement only the requested tool, preserve the architecture/design system, install only necessary dependencies with `uv`, add tests, and report verification results.
11. Notes about SQLite, persistent media, temporary files, migrations, and local-only operation.
12. Known limitations of the Tailwind Play CDN (internet required; development use).

The README must describe the actual files and commands created by the agent. Do not leave generic placeholder instructions or claim features that have not been implemented.

## 11. Verification and acceptance criteria

The scaffold is complete only when all of the following are true:

- [ ] The repository/project is named `my_toolkit` and the Django configuration package is also named `my_toolkit`.
- [ ] `uv` manages the virtual environment and lockfile.
- [ ] Django is the only initial third-party runtime dependency.
- [ ] No actual utility or sample tool has been implemented.
- [ ] The Django development server starts successfully on `127.0.0.1:8000`.
- [ ] The homepage loads and displays a deliberate empty state when no tools are registered.
- [ ] The homepage and URL configuration read tool metadata from the central registry; they do not contain hardcoded sample tools.
- [ ] The registry validates tool metadata and duplicate slugs across all apps and tools.
- [ ] The registry supports registering multiple tools from a single app (both via a list/iterable of manifests and individual manifest imports).
- [ ] SQLite, media, and temporary paths are configured under the project directory and their directories are created as needed.
- [ ] The base template uses the exact Tailwind CDN script supplied in this plan.
- [ ] The project has a working `README.md` and `docs/adding-a-tool.md` with a copyable future-agent prompt.
- [ ] `.gitignore` excludes virtual environments, database/media/temp artifacts, bytecode, and secrets.
- [ ] `uv run python manage.py check` passes.
- [ ] `uv run python manage.py test` passes.
- [ ] `uv.lock` and `.python-version` are present.

At the end, the coding agent must provide a concise completion report listing the scaffold created, the dependency installed, the commands actually run and their results, and anything not completed. It must not start building a tool.

## 12. Reference documentation

Use official documentation when implementing the scaffold; do not copy outdated commands from third-party tutorials.

- Django download and supported releases: <https://www.djangoproject.com/download/>
- Django installation FAQ and Python compatibility: <https://docs.djangoproject.com/en/stable/faq/install/>
- Django project and application structure: <https://docs.djangoproject.com/en/stable/intro/tutorial01/>
- uv project workflow: <https://docs.astral.sh/uv/guides/projects/>
- uv project initialization: <https://docs.astral.sh/uv/concepts/projects/init/>
- Tailwind v3 Play CDN documentation: <https://v3.tailwindcss.com/docs/installation/play-cdn>

Resolve the latest stable Django version compatible with the chosen Python interpreter when running `uv add django`; do not install a prerelease.
