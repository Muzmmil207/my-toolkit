from django.contrib import admin
from .models import ElevenLabsKeyStatus, TTSGeneration, TTSVoicePreset


@admin.register(ElevenLabsKeyStatus)
class ElevenLabsKeyStatusAdmin(admin.ModelAdmin):
    list_display = ("masked_key", "tier", "character_count", "character_limit", "is_exhausted", "reset_at", "last_checked_at")
    list_filter = ("is_exhausted", "tier")
    search_fields = ("masked_key", "key_hash")
    readonly_fields = ("key_hash", "created_at", "updated_at")


@admin.register(TTSVoicePreset)
class TTSVoicePresetAdmin(admin.ModelAdmin):
    list_display = ("name", "provider", "voice_name", "model_id", "is_default", "updated_at")
    list_filter = ("provider", "is_default")
    search_fields = ("name", "voice_name", "voice_id")


@admin.register(TTSGeneration)
class TTSGenerationAdmin(admin.ModelAdmin):
    list_display = ("title", "provider_used", "voice_name", "character_count", "duration_seconds", "fallback_occurred", "created_at")
    list_filter = ("provider_used", "fallback_occurred", "created_at")
    search_fields = ("title", "text", "voice_name")
    readonly_fields = ("created_at",)
