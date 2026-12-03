import json
import re
import shutil
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import redirect, render

from .forms_resizer import ImageResizeForm
from .imaging import ImageResizeError, resize_image

TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")
MANIFEST_NAME = "manifest.json"
GALLERY_LIMIT = 12
CONTENT_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


def index(request):
    """Upload form plus a gallery of saved batches."""
    if request.method == "POST":
        form = ImageResizeForm(request.POST, request.FILES)
        if form.is_valid():
            token, failures = _process_run(form)
            if token:
                return redirect("image_tools:detail", token=token)
            form.add_error(None, _failure_summary(failures))
    else:
        form = ImageResizeForm()

    return render(
        request,
        "tools/media_tools/resizer_index.html",
        {"form": form, "gallery": _gallery()},
    )


def detail(request, token):
    """Results page for one processed batch."""
    run_dir = _run_dir(token)
    manifest = _load_manifest(run_dir)
    results = manifest["results"]

    cards = [
        {
            **entry,
            "original_size_display": _human_size(entry["original_size"]),
            "output_size_display": _human_size(entry["output_size"]),
        }
        for entry in results
    ]

    total_original = sum(entry["original_size"] for entry in results)
    total_output = sum(entry["output_size"] for entry in results)
    saved_bytes = max(total_original - total_output, 0)

    return render(
        request,
        "tools/media_tools/resizer_results.html",
        {
            "token": token,
            "cards": cards,
            "failures": manifest.get("failures") or [],
            "count": len(cards),
            "total_original_display": _human_size(total_original),
            "total_output_display": _human_size(total_output),
            "saved_display": _human_size(saved_bytes),
            "saved_percent": round(saved_bytes / total_original * 100) if total_original else 0,
        },
    )


def download_file(request, token, index):
    """Serves one resized file inline (preview) or as an attachment (?download=1)."""
    run_dir = _run_dir(token)
    results = _load_manifest(run_dir)["results"]
    if index < 0 or index >= len(results):
        raise Http404("File not found.")

    entry = results[index]
    path = (run_dir / entry["stored_name"]).resolve()
    if path.parent != run_dir.resolve() or not path.is_file():
        raise Http404("File not found.")

    download = request.GET.get("download") == "1"
    return FileResponse(
        open(path, "rb"),
        content_type=CONTENT_TYPES.get(entry["format"], "application/octet-stream"),
        as_attachment=download,
        filename=entry["filename"],
    )


def download_zip(request, token):
    """Builds a ZIP of the batch on disk and streams it as an attachment."""
    run_dir = _run_dir(token)
    results = _load_manifest(run_dir)["results"]
    if not results:
        raise Http404("Nothing to download.")

    zip_path = run_dir / "resized-images.zip"
    used_names: set[str] = set()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry in results:
            source = run_dir / entry["stored_name"]
            if source.is_file():
                archive.write(source, arcname=_unique_name(entry["filename"], used_names))

    return FileResponse(
        open(zip_path, "rb"),
        content_type="application/zip",
        as_attachment=True,
        filename=f"resized-images-{token[:8]}.zip",
    )


def _process_run(form: ImageResizeForm) -> tuple[str | None, list[dict]]:
    """Writes outputs and a manifest into a new run folder. Returns None if nothing succeeded."""
    token = uuid.uuid4().hex
    run_dir = _runs_root() / token
    run_dir.mkdir(parents=True, exist_ok=True)

    cleaned = form.cleaned_data
    results: list[dict] = []
    failures: list[dict] = []

    for position, upload in enumerate(cleaned["images"]):
        try:
            resized = resize_image(
                upload,
                target_w=cleaned.get("width"),
                target_h=cleaned.get("height"),
                output_format=cleaned["output_format"],
                quality=cleaned["quality"],
                keep_aspect=cleaned.get("keep_aspect", True),
                allow_upscale=cleaned.get("allow_upscale", False),
            )
        except ImageResizeError as exc:
            failures.append({"name": upload.name, "error": str(exc)})
            continue

        stored_name = f"{position:02d}-{resized.filename}"
        (run_dir / stored_name).write_bytes(resized.content)
        results.append(
            {
                "index": len(results),
                "original_name": upload.name,
                "filename": resized.filename,
                "stored_name": stored_name,
                "width": resized.width,
                "height": resized.height,
                "original_size": resized.original_size,
                "output_size": resized.output_size,
                "format": resized.format,
            }
        )

    if not results:
        shutil.rmtree(run_dir, ignore_errors=True)
        return None, failures

    manifest = {"results": results, "failures": failures}
    (run_dir / MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
    return token, failures


def _failure_summary(failures: list[dict]) -> str:
    if not failures:
        return "None of the uploaded files could be processed."
    details = "; ".join(f"{item['name']}: {item['error']}" for item in failures)
    return f"None of the uploaded files could be processed. {details}"


def _runs_root() -> Path:
    root = Path(settings.MEDIA_ROOT) / "image_resizer"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _gallery(limit: int = GALLERY_LIMIT) -> list[dict]:
    """Newest saved batches first, read from their manifests."""
    entries = []
    for run_dir in _runs_root().iterdir():
        if not run_dir.is_dir() or not TOKEN_RE.match(run_dir.name):
            continue
        try:
            manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
            results = manifest.get("results") or []
            if not results:
                continue
            entries.append(
                {
                    "token": run_dir.name,
                    "created": run_dir.stat().st_mtime,
                    "created_display": datetime.fromtimestamp(run_dir.stat().st_mtime).strftime("%b %d, %Y %H:%M"),
                    "count": len(results),
                    "preview_index": results[0].get("index", 0),
                    "filename": results[0].get("filename", ""),
                    "output_size_display": _human_size(sum(r.get("output_size", 0) for r in results)),
                }
            )
        except (OSError, json.JSONDecodeError, AttributeError):
            continue

    entries.sort(key=lambda entry: entry["created"], reverse=True)
    return entries[:limit]


def _run_dir(token: str) -> Path:
    if not TOKEN_RE.match(token):
        raise Http404("Run not found.")
    run_dir = _runs_root() / token
    if not run_dir.is_dir():
        raise Http404("Run not found or expired.")
    return run_dir


def _load_manifest(run_dir: Path) -> dict:
    try:
        manifest = json.loads((run_dir / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise Http404("Run manifest is missing.")
    if not isinstance(manifest, dict) or not isinstance(manifest.get("results"), list):
        raise Http404("Run manifest is invalid.")
    return manifest


def _unique_name(name: str, used: set[str]) -> str:
    stem, dot, extension = name.rpartition(".")
    candidate = name
    counter = 2
    while candidate in used:
        candidate = f"{stem}-{counter}.{extension}" if dot else f"{name}-{counter}"
        counter += 1
    used.add(candidate)
    return candidate


def _human_size(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size} B"
