import re
import urllib.error
import urllib.request

from django.contrib import messages
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .api_client import TranscriptAPIError, fetch_transcript_from_api
from .downloader import (
    PROGRESS_TOKEN_RE,
    DownloadError,
    delete_stored_file,
    download_video,
    probe_video,
    read_progress,
    resolve_stored_file,
    start_progress,
)
from .export_utils import (
    generate_json_export,
    generate_srt,
    generate_txt,
    generate_vtt,
)
from .forms import (
    TranscriptFetchForm,
    VideoMetadataFetchForm,
    YouTubeDownloadForm,
    YouTubeDownloadSelectForm,
)
from .metadata_api import (
    MetadataAPIError,
    build_metadata_fields,
    fetch_video_metadata,
    get_default_api_key,
)
from .models import YouTubeDownload, YouTubeTranscript, YouTubeVideoMetadata


def sanitize_filename(name: str) -> str:
    """Creates a filesystem- and download-safe filename from a title string."""
    cleaned = re.sub(r'[^\w\s-]', '', name).strip().lower()
    return re.sub(r'[-\s]+', '-', cleaned)[:60] or "youtube-transcript"


def transcript_index(request: HttpRequest) -> HttpResponse:
    """Home view for YouTube Video to Transcript: displays input form and history."""
    recent_transcripts = YouTubeTranscript.objects.all()[:15]
    error_message = None

    if request.method == "POST":
        form = TranscriptFetchForm(request.POST)
        if form.is_valid():
            video_id = form.cleaned_data["video_input"]
            api_key = form.cleaned_data.get("api_key_override")
            force_refresh = form.cleaned_data.get("force_refresh", False)

            # Check if already present and no refresh requested
            existing = YouTubeTranscript.objects.filter(video_id=video_id).first()
            if existing and not force_refresh:
                return redirect("youtube_tools:transcript_detail", pk=existing.pk)

            # Fetch fresh from API
            try:
                data = fetch_transcript_from_api(video_id=video_id, api_key=api_key)

                # Extract metadata
                microformat = data.get("microformat", {}).get("playerMicroformatRenderer", {})
                title = data.get("title") or microformat.get("title", {}).get("simpleText", "") or f"Video {video_id}"
                channel_name = microformat.get("ownerChannelName", "")
                category = microformat.get("category", "")
                publish_date = microformat.get("publishDate", "")
                description = microformat.get("description", {}).get("simpleText", "")

                try:
                    duration_sec = int(microformat.get("lengthSeconds", 0))
                except (ValueError, TypeError):
                    duration_sec = 0

                # Save or update database record
                if existing:
                    existing.title = title
                    existing.channel_name = channel_name
                    existing.category = category
                    existing.duration_seconds = duration_sec
                    existing.publish_date = publish_date
                    existing.description = description
                    existing.raw_data = data
                    existing.save()
                    record = existing
                else:
                    record = YouTubeTranscript.objects.create(
                        video_id=video_id,
                        title=title,
                        channel_name=channel_name,
                        category=category,
                        duration_seconds=duration_sec,
                        publish_date=publish_date,
                        description=description,
                        raw_data=data,
                    )

                return redirect("youtube_tools:transcript_detail", pk=record.pk)

            except TranscriptAPIError as exc:
                error_message = str(exc)
    else:
        form = TranscriptFetchForm(initial={"video_input": request.GET.get("video_input", "")})

    return render(
        request,
        "tools/youtube_tools/index.html",
        {
            "form": form,
            "recent_transcripts": recent_transcripts,
            "error_message": error_message,
        },
    )


def transcript_detail(request: HttpRequest, pk: int) -> HttpResponse:
    """Detailed transcript workspace with timed cues, continuous text, chapters, search, and export options."""
    transcript = get_object_or_404(YouTubeTranscript, pk=pk)
    recent_transcripts = YouTubeTranscript.objects.all()[:15]

    selected_lang = request.GET.get("lang")
    available_languages = transcript.available_languages

    if selected_lang and selected_lang not in available_languages:
        selected_lang = available_languages[0] if available_languages else None

    cues = transcript.get_clean_cues(language_code=selected_lang)
    full_text = transcript.get_full_text(language_code=selected_lang)
    chapters = transcript.chapters

    # Total word count estimation
    word_count = len(full_text.split()) if full_text else 0

    return render(
        request,
        "tools/youtube_tools/transcript_detail.html",
        {
            "transcript": transcript,
            "cues": cues,
            "cue_count": len(cues),
            "full_text": full_text,
            "word_count": word_count,
            "chapters": chapters,
            "available_languages": available_languages,
            "selected_lang": selected_lang or (available_languages[0] if available_languages else "en"),
            "recent_transcripts": recent_transcripts,
        },
    )


def transcript_export(request: HttpRequest, pk: int, export_format: str) -> HttpResponse:
    """Download transcript in requested format (.txt, .srt, .vtt, .json)."""
    transcript = get_object_or_404(YouTubeTranscript, pk=pk)
    selected_lang = request.GET.get("lang")
    base_filename = sanitize_filename(transcript.title or transcript.video_id)

    if export_format == "txt":
        content = generate_txt(transcript, include_timestamps=False, language_code=selected_lang)
        response = HttpResponse(content, content_type="text/plain; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{base_filename}.txt"'
        return response

    elif export_format == "txt_timed":
        content = generate_txt(transcript, include_timestamps=True, language_code=selected_lang)
        response = HttpResponse(content, content_type="text/plain; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{base_filename}-timed.txt"'
        return response

    elif export_format == "srt":
        cues = transcript.get_clean_cues(language_code=selected_lang)
        content = generate_srt(cues)
        response = HttpResponse(content, content_type="application/x-subrip; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{base_filename}.srt"'
        return response

    elif export_format == "vtt":
        cues = transcript.get_clean_cues(language_code=selected_lang)
        content = generate_vtt(cues)
        response = HttpResponse(content, content_type="text/vtt; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{base_filename}.vtt"'
        return response

    elif export_format == "json":
        content = generate_json_export(transcript)
        response = HttpResponse(content, content_type="application/json; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{base_filename}.json"'
        return response

    raise Http404(f"Unsupported export format '{export_format}'")


@require_POST
def transcript_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """Deletes a transcript record from SQLite history."""
    transcript = get_object_or_404(YouTubeTranscript, pk=pk)
    title = transcript.title or transcript.video_id
    transcript.delete()
    messages.success(request, f"Transcript for '{title}' was removed from history.")
    return redirect("youtube_tools:index")


def metadata_index(request: HttpRequest) -> HttpResponse:
    """Input form plus cached metadata history for the YouTube Video Metadata tool."""
    recent_metadata = YouTubeVideoMetadata.objects.all()[:15]
    error_message = None

    if request.method == "POST":
        form = VideoMetadataFetchForm(request.POST)
        if form.is_valid():
            video_id = form.cleaned_data["video_input"]
            api_key = form.cleaned_data.get("api_key_override")
            force_refresh = form.cleaned_data.get("force_refresh", False)

            existing = YouTubeVideoMetadata.objects.filter(video_id=video_id).first()
            if existing and not force_refresh:
                return redirect("youtube_metadata:detail", pk=existing.pk)

            try:
                payload = fetch_video_metadata(video_id=video_id, api_key=api_key)
                fields = build_metadata_fields(payload)

                if existing:
                    for field, value in fields.items():
                        setattr(existing, field, value)
                    existing.save()
                    record = existing
                else:
                    record = YouTubeVideoMetadata.objects.create(**fields)

                return redirect("youtube_metadata:detail", pk=record.pk)

            except MetadataAPIError as exc:
                error_message = str(exc)
    else:
        form = VideoMetadataFetchForm(initial={"video_input": request.GET.get("video_input", "")})

    return render(
        request,
        "tools/youtube_tools/metadata_index.html",
        {
            "form": form,
            "recent_metadata": recent_metadata,
            "error_message": error_message,
            "has_api_key": bool(get_default_api_key()),
        },
    )


def metadata_detail(request: HttpRequest, pk: int) -> HttpResponse:
    """Video metadata workspace: stats, properties, description, tags, and actions."""
    video = get_object_or_404(YouTubeVideoMetadata, pk=pk)
    transcript_url = f"{reverse('youtube_tools:index')}?video_input={video.video_id}"

    return render(
        request,
        "tools/youtube_tools/metadata_detail.html",
        {
            "video": video,
            "transcript_url": transcript_url,
        },
    )


def metadata_thumbnail(request: HttpRequest, pk: int) -> HttpResponse:
    """Streams the best thumbnail as an attachment; cross-origin 'download' is ignored by browsers."""
    video = get_object_or_404(YouTubeVideoMetadata, pk=pk)
    url = video.best_thumbnail_url
    if not url or not url.startswith("https://"):
        raise Http404("No downloadable thumbnail stored for this video.")

    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            content = response.read()
            content_type = response.headers.get("Content-Type", "image/jpeg")
    except (urllib.error.URLError, TimeoutError) as exc:
        return HttpResponse(f"Could not download thumbnail: {exc}", status=502)

    extension = "jpg" if "jpeg" in content_type else content_type.split("/")[-1]
    filename = f"{sanitize_filename(video.title or video.video_id)}-thumbnail.{extension}"
    download = HttpResponse(content, content_type=content_type)
    download["Content-Disposition"] = f'attachment; filename="{filename}"'
    return download


@require_POST
def metadata_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """Removes a cached metadata record from history."""
    video = get_object_or_404(YouTubeVideoMetadata, pk=pk)
    title = video.title or video.video_id
    video.delete()
    messages.success(request, f"Metadata for '{title}' was removed from history.")
    return redirect("youtube_metadata:index")


def downloader_index(request: HttpRequest) -> HttpResponse:
    """Two-step flow: fetch formats for a URL, then download the chosen one."""
    error_message = None
    probe = None
    form = YouTubeDownloadForm(initial={"video_input": request.GET.get("video_input", "")})

    if request.method == "POST":
        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
        if request.POST.get("format_id"):
            select_form = YouTubeDownloadSelectForm(request.POST)
            form = YouTubeDownloadForm(initial={"video_input": request.POST.get("video_input", "")})
            if select_form.is_valid():
                try:
                    mode = select_form.cleaned_data["mode"]
                    needs_audio = select_form.cleaned_data["needs_audio"]
                    tracker = None
                    progress_token = request.POST.get("progress_token", "")
                    if PROGRESS_TOKEN_RE.match(progress_token):
                        tracker = start_progress(progress_token, 2 if mode == "video" and needs_audio else 1)
                    result = download_video(
                        video_id=select_form.cleaned_data["video_input"],
                        format_id=select_form.cleaned_data["format_id"],
                        mode=mode,
                        needs_audio=needs_audio,
                        label=select_form.cleaned_data.get("label") or "",
                        progress=tracker,
                    )
                    record = YouTubeDownload.objects.create(**result)
                    next_url = f"{reverse('youtube_downloader:index')}?new={record.pk}"
                    if is_ajax:
                        return JsonResponse({"redirect": next_url})
                    return redirect(next_url)
                except DownloadError as exc:
                    if is_ajax:
                        return JsonResponse({"error": str(exc)}, status=400)
                    error_message = str(exc)
                    try:
                        probe = probe_video(select_form.cleaned_data["video_input"])
                    except DownloadError:
                        pass
            else:
                error_message = "The selected format is invalid. Fetch the options again."
                if is_ajax:
                    return JsonResponse({"error": error_message}, status=400)
        else:
            form = YouTubeDownloadForm(request.POST)
            if form.is_valid():
                try:
                    probe = probe_video(form.cleaned_data["video_input"])
                except DownloadError as exc:
                    error_message = str(exc)

    new_id = request.GET.get("new", "")
    new_download = None
    if new_id.isdigit():
        new_download = YouTubeDownload.objects.filter(pk=int(new_id)).first()

    return render(
        request,
        "tools/youtube_tools/downloader_index.html",
        {
            "form": form,
            "probe": probe,
            "recent_downloads": YouTubeDownload.objects.all()[:15],
            "new_download": new_download,
            "error_message": error_message,
        },
    )


def downloader_progress(request: HttpRequest, token: str) -> JsonResponse:
    """Polls one in-flight download's progress for the page's progress bar."""
    return JsonResponse(read_progress(token))


def downloader_file(request: HttpRequest, pk: int) -> HttpResponse:
    """Streams a completed download as an attachment."""
    record = get_object_or_404(YouTubeDownload, pk=pk)
    try:
        path = resolve_stored_file(record.file_path)
    except FileNotFoundError:
        raise Http404("The downloaded file is no longer on disk.")

    return FileResponse(open(path, "rb"), as_attachment=True, filename=path.name)


@require_POST
def downloader_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """Deletes the downloaded file from disk and its history record."""
    record = get_object_or_404(YouTubeDownload, pk=pk)
    title = record.title or record.video_id
    delete_stored_file(record.file_path)
    record.delete()
    messages.success(request, f"Download '{title}' was removed.")
    return redirect("youtube_downloader:index")
