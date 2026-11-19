import json

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods, require_POST

from .forms import SlugForm


def _first_form_error(form: SlugForm) -> str:
    for errors in form.errors.values():
        if errors:
            return str(errors[0])
    return "Invalid input."


@require_http_methods(["GET", "POST"])
def index(request: HttpRequest) -> HttpResponse:
    """Render the Slug Generator and handle non-JavaScript form submissions."""
    form = SlugForm(request.POST or None)
    result = None

    if request.method == "POST" and form.is_valid():
        result = form.cleaned_data["slug"]

    return render(
        request,
        "tools/text_tools/slug_generator.html",
        {
            "form": form,
            "result": result,
        },
    )


@require_POST
def slugify_api(request: HttpRequest) -> JsonResponse:
    """
    Convert text to a slug and return JSON.

    Accepts either a JSON object or a standard form-encoded POST body.
    """
    if request.content_type == "application/json":
        try:
            payload = json.loads(request.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse(
                {"status": "error", "message": "Invalid JSON payload."},
                status=400,
            )

        if not isinstance(payload, dict):
            return JsonResponse(
                {"status": "error", "message": "Invalid JSON payload."},
                status=400,
            )
        if "text" in payload and not isinstance(payload["text"], str):
            return JsonResponse(
                {"status": "error", "message": "Text must be a string."},
                status=400,
            )

        data = payload
    else:
        data = request.POST

    form = SlugForm(data)
    if not form.is_valid():
        return JsonResponse(
            {"status": "error", "message": _first_form_error(form)},
            status=400,
        )

    slug = form.cleaned_data["slug"]
    return JsonResponse(
        {
            "status": "success",
            "slug": slug,
            "length": len(slug),
        }
    )
