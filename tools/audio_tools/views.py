from django.contrib import messages
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.views.decorators.http import require_POST

from .forms import MAX_AUDIO_SIZE_BYTES, MAX_SRT_SIZE_BYTES, SaveLessonForm
from .models import SavedLesson

# Extra 1MB allows for multipart boundaries and form fields.
MAX_UPLOAD_BYTES = MAX_AUDIO_SIZE_BYTES + MAX_SRT_SIZE_BYTES + (1024 * 1024)


def player_view(request: HttpRequest) -> HttpResponse:
    """
    Main interactive Pronunciation & Shadowing Player view.
    Provides continuous synchronized transcript reading, audio controls,
    and access to saved and sample lessons.
    """
    saved_lessons = SavedLesson.objects.all()
    sample_audio_url = static("audio_tools/sample/sample_speech.wav")
    sample_srt_url = static("audio_tools/sample/sample_speech.srt")

    context = {
        "saved_lessons": saved_lessons,
        "sample_audio_url": sample_audio_url,
        "sample_srt_url": sample_srt_url,
    }
    return render(request, "tools/audio_tools/player.html", context)


@require_POST
def save_lesson_view(request: HttpRequest) -> HttpResponse:
    """
    Saves an uploaded audio and SRT pair into the toolkit database.
    Supports both AJAX JSON responses and standard form redirect.
    """
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")

    # Reject oversized uploads before Django parses the multipart body.
    content_length = request.META.get("CONTENT_LENGTH") or "0"
    if content_length.isdigit() and int(content_length) > MAX_UPLOAD_BYTES:
        message = f"Upload is too large. Maximum is {MAX_UPLOAD_BYTES // (1024 * 1024)}MB."
        if is_ajax:
            return JsonResponse({"success": False, "errors": {"__all__": [message]}}, status=413)
        return HttpResponse(message, status=413)

    form = SaveLessonForm(request.POST, request.FILES)

    if form.is_valid():
        lesson = form.save()
        if is_ajax:
            return JsonResponse({
                "success": True,
                "lesson": lesson.to_dict(),
                "message": f"Lesson '{lesson.title}' saved successfully."
            })
        messages.success(request, f"Lesson '{lesson.title}' saved successfully.")
        return redirect("pronunciation_player:player")

    if is_ajax:
        return JsonResponse({
            "success": False,
            "errors": form.errors.get_json_data()
        }, status=400)

    # For standard form submit errors, re-render player with errors
    saved_lessons = SavedLesson.objects.all()
    return render(
        request,
        "tools/audio_tools/player.html",
        {
            "saved_lessons": saved_lessons,
            "form": form,
            "sample_audio_url": static("audio_tools/sample/sample_speech.wav"),
            "sample_srt_url": static("audio_tools/sample/sample_speech.srt"),
        },
        status=400
    )


def load_lesson_view(request: HttpRequest, lesson_id: int) -> JsonResponse:
    """
    Returns metadata and file URLs for a saved lesson.
    If ?content=1 is passed, also returns the raw SRT text content.
    """
    lesson = SavedLesson.objects.filter(id=lesson_id).first()
    if lesson is None:
        return JsonResponse({"success": False, "error": "Lesson not found."}, status=404)

    data = lesson.to_dict()

    if request.GET.get("content") == "1" and lesson.srt_file:
        try:
            with lesson.srt_file.open("rb") as f:
                raw = f.read()
            try:
                data["srt_content"] = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                data["srt_content"] = raw.decode("latin-1", errors="replace")
        except Exception:
            data["srt_content"] = ""

    return JsonResponse({"success": True, "lesson": data})


@require_POST
def delete_lesson_view(request: HttpRequest, lesson_id: int) -> HttpResponse:
    """
    Deletes a saved lesson and its files from disk.
    """
    lesson = get_object_or_404(SavedLesson, id=lesson_id)
    title = lesson.title
    lesson.delete()

    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", "")
    if is_ajax:
        return JsonResponse({"success": True, "id": lesson_id, "message": f"Deleted '{title}'"})

    messages.success(request, f"Deleted lesson '{title}'.")
    return redirect("pronunciation_player:player")
