import json
from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_http_methods

from . import edge_client
from . import elevenlabs_client
from . import tts_service
from .forms import TTSGenerateForm, TTSPresetForm
from .models import ElevenLabsKeyStatus, TTSGeneration, TTSVoicePreset


def index(request: HttpRequest) -> HttpResponse:
    """Render the Text-to-Speech workbench."""
    key_manager = tts_service.KeyRotationManager()
    configured_keys_count = len(key_manager.configured_keys)
    eligible_keys = key_manager.get_eligible_keys()
    eligible_keys_count = len(eligible_keys)
    eligible_tiers = {rec.tier for _, rec in eligible_keys}
    elevenlabs_tier = "free" if eligible_tiers == {"free"} else ""

    # Fetch recent generations and presets
    generations = TTSGeneration.objects.all()[:40]
    presets = TTSVoicePreset.objects.all()
    default_preset = presets.filter(is_default=True).first()

    # Pre-populate the fallback list for instant rendering; JS replaces it
    # with live Voice Library results.
    eleven_voices = elevenlabs_client.get_default_voices()
    edge_voices = edge_client.get_default_voices()
    first_key = key_manager.configured_keys[0] if key_manager.configured_keys else ""
    eleven_models = elevenlabs_client.fetch_models(first_key)
    default_model_id = elevenlabs_client.pick_default_model(eleven_models)

    form = TTSGenerateForm()

    context = {
        "generations": generations,
        "presets": presets,
        "default_preset": default_preset,
        "configured_keys_count": configured_keys_count,
        "eligible_keys_count": eligible_keys_count,
        "eleven_voices": eleven_voices,
        "edge_voices": edge_voices,
        "eleven_models": eleven_models,
        "default_model_id": default_model_id,
        "default_voice_id": elevenlabs_client.DEFAULT_VOICE_ID,
        "elevenlabs_tier": elevenlabs_tier,
        "form": form,
    }
    return render(request, "tools/tts_tools/index.html", context)


@require_http_methods(["POST"])
def generate_speech(request: HttpRequest) -> JsonResponse:
    """
    AJAX endpoint for speech generation.
    Supports form-encoded POST (with optional file upload) or JSON POST.
    """
    is_json = request.content_type == "application/json"
    if is_json:
        try:
            body = json.loads(request.body.decode("utf-8"))
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "Invalid JSON payload."}, status=400)

        if not isinstance(body, dict):
            return JsonResponse({"status": "error", "message": "Invalid JSON payload."}, status=400)
        if not isinstance(body.get("text", ""), str):
            return JsonResponse({"status": "error", "message": "Text must be a string."}, status=400)

        text = body.get("text", "")
        if not text or not text.strip():
            return JsonResponse({"status": "error", "message": "Text cannot be empty."}, status=400)

        provider = body.get("provider", "elevenlabs")
        voice_id = body.get("voice_id", "")
        voice_name = body.get("voice_name", "")
        model_id = body.get("model_id", "eleven_multilingual_v2")
        settings_dict = body.get("settings", {})
    else:
        form = TTSGenerateForm(request.POST, request.FILES)
        if not form.is_valid():
            # Return first validation error
            errors = form.errors.as_data()
            first_msg = "Validation error"
            for field, errs in errors.items():
                if errs:
                    first_msg = errs[0].message
                    break
            return JsonResponse({"status": "error", "message": first_msg}, status=400)

        text = form.cleaned_data["text"]
        provider = form.cleaned_data["provider"]
        voice_id = form.cleaned_data.get("voice_id", "")
        voice_name = form.cleaned_data.get("voice_name", "")
        model_id = form.cleaned_data.get("model_id", "eleven_multilingual_v2")

        if provider == "elevenlabs":
            settings_dict = {
                "stability": form.cleaned_data.get("stability", 0.5),
                "similarity_boost": form.cleaned_data.get("similarity_boost", 0.75),
                "style": form.cleaned_data.get("style", 0.0),
                "use_speaker_boost": form.cleaned_data.get("use_speaker_boost", True),
            }
        else:
            settings_dict = {
                "rate": form.cleaned_data.get("rate", "+0%"),
                "pitch": form.cleaned_data.get("pitch", "+0Hz"),
                "volume": form.cleaned_data.get("volume", "+0%"),
            }

    if provider not in ("elevenlabs", "edge_tts"):
        return JsonResponse({"status": "error", "message": "Unsupported provider."}, status=400)
    if not isinstance(settings_dict, dict):
        return JsonResponse({"status": "error", "message": "Settings must be an object."}, status=400)

    voice_id = voice_id[:100] if isinstance(voice_id, str) else ""
    voice_name = voice_name[:100] if isinstance(voice_name, str) else ""
    model_id = model_id[:100] if isinstance(model_id, str) else "eleven_multilingual_v2"

    if not text:
        return JsonResponse({"status": "error", "message": "Text cannot be empty."}, status=400)

    try:
        generation, metadata = tts_service.synthesize_and_save(
            text=text,
            provider=provider,
            voice_id=voice_id,
            voice_name=voice_name,
            model_id=model_id,
            settings_dict=settings_dict,
        )

        msg = "Audio generated successfully!"
        if metadata.get("fallback_occurred"):
            msg = "ElevenLabs quota was exhausted. Seamlessly generated via free Microsoft Edge neural voice!"

        return JsonResponse({
            "status": "success",
            "message": msg,
            "generation": generation.to_dict(),
            "metadata": metadata,
        })
    except elevenlabs_client.ElevenLabsError as exc:
        return JsonResponse({"status": "error", "message": str(exc)}, status=502)
    except Exception as exc:
        return JsonResponse({
            "status": "error",
            "message": str(exc),
        }, status=500)


@require_http_methods(["GET"])
def list_voices(request: HttpRequest) -> JsonResponse:
    """Fetch voices for the specified provider."""
    provider = request.GET.get("provider", "elevenlabs")

    if provider == "edge_tts":
        voices = edge_client.fetch_voices()
        return JsonResponse({
            "status": "success",
            "voices": voices,
            "has_more": False,
            "total_count": len(voices),
            "page": 0,
        })

    # Metadata calls do not spend characters, so an exhausted key is still fine.
    key_manager = tts_service.KeyRotationManager()
    api_key = key_manager.configured_keys[0] if key_manager.configured_keys else ""
    source = request.GET.get("source", "library")
    use_cache = request.GET.get("refresh") != "1"

    try:
        if source == "account":
            voices = elevenlabs_client.fetch_voices(api_key=api_key, use_cache=use_cache)
            search = request.GET.get("search", "").strip().lower()
            if search:
                voices = [v for v in voices if search in f"{v['name']} {v['labels']}".lower()]
            return JsonResponse({
                "status": "success",
                "voices": voices,
                "has_more": False,
                "total_count": len(voices),
                "page": 0,
            })

        try:
            page = max(0, int(request.GET.get("page", "0")))
        except ValueError:
            page = 0

        result = elevenlabs_client.fetch_shared_voices(
            api_key=api_key,
            search=request.GET.get("search", ""),
            page=page,
            use_cache=use_cache,
        )
    except elevenlabs_client.ElevenLabsError as exc:
        return JsonResponse({"status": "error", "message": str(exc)}, status=502)

    return JsonResponse({"status": "success", **result})


@require_http_methods(["POST"])
def manage_preset(request: HttpRequest) -> JsonResponse:
    """Create or update a voice preset."""
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"status": "error", "message": "Invalid JSON."}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({"status": "error", "message": "Invalid JSON."}, status=400)
    if not all(isinstance(data.get(k, ""), str) for k in ("name", "voice_id", "voice_name", "model_id")):
        return JsonResponse({"status": "error", "message": "Invalid field types."}, status=400)

    preset_id = data.get("id")
    name = data.get("name", "").strip()
    provider = data.get("provider", "elevenlabs")
    voice_id = data.get("voice_id", "").strip()
    voice_name = data.get("voice_name", "").strip()
    model_id = data.get("model_id", "eleven_multilingual_v2")
    settings_json = data.get("settings", {})
    is_default = bool(data.get("is_default", False))

    if provider not in ("elevenlabs", "edge_tts"):
        return JsonResponse({"status": "error", "message": "Unsupported provider."}, status=400)
    if not isinstance(settings_json, dict):
        return JsonResponse({"status": "error", "message": "Settings must be an object."}, status=400)
    if not name:
        return JsonResponse({"status": "error", "message": "Preset name is required."}, status=400)
    if not voice_id:
        return JsonResponse({"status": "error", "message": "Voice selection is required."}, status=400)

    if preset_id:
        preset = get_object_or_404(TTSVoicePreset, pk=preset_id)
        preset.name = name
        preset.provider = provider
        preset.voice_id = voice_id
        preset.voice_name = voice_name
        preset.model_id = model_id
        preset.settings_json = settings_json
        preset.is_default = is_default
        preset.save()
    else:
        preset = TTSVoicePreset.objects.create(
            name=name,
            provider=provider,
            voice_id=voice_id,
            voice_name=voice_name,
            model_id=model_id,
            settings_json=settings_json,
            is_default=is_default,
        )

    return JsonResponse({
        "status": "success",
        "preset": preset.to_dict(),
        "message": f"Preset '{preset.name}' saved successfully!",
    })


@require_http_methods(["POST", "DELETE"])
def delete_preset(request: HttpRequest, pk: int) -> JsonResponse:
    """Delete a voice preset."""
    preset = get_object_or_404(TTSVoicePreset, pk=pk)
    name = preset.name
    preset.delete()
    return JsonResponse({
        "status": "success",
        "message": f"Preset '{name}' deleted.",
    })


@require_http_methods(["POST", "DELETE"])
def delete_generation(request: HttpRequest, pk: int) -> JsonResponse:
    """Delete a generated audio record and remove audio file from disk."""
    generation = get_object_or_404(TTSGeneration, pk=pk)
    generation.delete()
    return JsonResponse({
        "status": "success",
        "message": "Generation removed.",
    })
