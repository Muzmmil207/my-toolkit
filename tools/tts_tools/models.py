import hashlib
import json
import os
from django.db import models
from django.utils import timezone


def hash_api_key(key: str) -> str:
    """Generate SHA-256 hash of an API key for safe tracking."""
    return hashlib.sha256(key.strip().encode('utf-8')).hexdigest()


def mask_api_key(key: str) -> str:
    """Create a masked preview string for an API key."""
    cleaned = key.strip()
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}...{cleaned[-4:]}"


class ElevenLabsKeyStatus(models.Model):
    """
    Tracks usage quota and reset periods for ElevenLabs API keys
    to enable intelligent multi-key rotation and lockout.
    """
    key_hash = models.CharField(max_length=64, unique=True, db_index=True)
    masked_key = models.CharField(max_length=32)
    tier = models.CharField(max_length=64, blank=True, default="")
    character_count = models.PositiveIntegerField(default=0)
    character_limit = models.PositiveIntegerField(default=10000)
    is_exhausted = models.BooleanField(default=False)
    reset_at = models.DateTimeField(null=True, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-last_checked_at", "-created_at"]
        verbose_name = "ElevenLabs Key Status"
        verbose_name_plural = "ElevenLabs Key Statuses"

    def __str__(self) -> str:
        status = "Exhausted" if self.is_exhausted else "Active"
        return f"{self.masked_key} ({status}: {self.character_count}/{self.character_limit})"

    @property
    def remaining_quota(self) -> int:
        return max(0, self.character_limit - self.character_count)

    def is_currently_eligible(self) -> bool:
        """Key is eligible if not marked exhausted, or if its reset timestamp has passed."""
        if not self.is_exhausted:
            return True
        if self.reset_at and self.reset_at <= timezone.now():
            # Reset period has passed, key is eligible again
            self.is_exhausted = False
            self.save(update_fields=["is_exhausted", "updated_at"])
            return True
        return False

    def mark_exhausted(self, reset_at: timezone.datetime | None = None) -> None:
        """Flag key as exhausted until the given reset timestamp."""
        self.is_exhausted = True
        if reset_at:
            self.reset_at = reset_at
        elif not self.reset_at or self.reset_at <= timezone.now():
            # Default to 30 days if no reset date is known
            self.reset_at = timezone.now() + timezone.timedelta(days=30)
        self.save(update_fields=["is_exhausted", "reset_at", "updated_at"])


class TTSVoicePreset(models.Model):
    """
    Stores user-configured voice presets and default profiles.
    """
    PROVIDER_CHOICES = (
        ("elevenlabs", "ElevenLabs"),
        ("edge_tts", "Edge-TTS"),
    )

    name = models.CharField(max_length=100, help_text="Friendly preset name, e.g. 'Calm Storyteller'")
    provider = models.CharField(max_length=20, choices=PROVIDER_CHOICES, default="elevenlabs")
    voice_id = models.CharField(max_length=100)
    voice_name = models.CharField(max_length=100)
    model_id = models.CharField(max_length=100, blank=True, default="eleven_multilingual_v2")
    settings_json = models.JSONField(default=dict, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_default", "name"]
        verbose_name = "Voice Preset"
        verbose_name_plural = "Voice Presets"

    def __str__(self) -> str:
        default_tag = " [Default]" if self.is_default else ""
        return f"{self.name} ({self.get_provider_display()} - {self.voice_name}){default_tag}"

    def save(self, *args, **kwargs):
        if self.is_default:
            # Clear is_default from any existing presets for the same provider
            TTSVoicePreset.objects.filter(provider=self.provider, is_default=True).exclude(pk=self.pk).update(is_default=False)
        super().save(*args, **kwargs)

    @property
    def settings_json_text(self) -> str:
        """Valid JSON for embedding in an HTML data attribute (Python repr is not JSON)."""
        return json.dumps(self.settings_json or {})

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "provider": self.provider,
            "voice_id": self.voice_id,
            "voice_name": self.voice_name,
            "model_id": self.model_id,
            "settings": self.settings_json or {},
            "is_default": self.is_default,
        }


class TTSGeneration(models.Model):
    """
    Stores history of synthesized text-to-speech audio files.
    """
    title = models.CharField(max_length=200, blank=True)
    text = models.TextField()
    character_count = models.PositiveIntegerField(default=0)
    provider_requested = models.CharField(max_length=20, default="elevenlabs")
    provider_used = models.CharField(max_length=20, default="elevenlabs")
    fallback_occurred = models.BooleanField(default=False)
    keys_used = models.CharField(max_length=255, blank=True)
    voice_id = models.CharField(max_length=100)
    voice_name = models.CharField(max_length=100)
    audio_file = models.FileField(upload_to="tts_tools/audio/")
    duration_seconds = models.FloatField(default=0.0, blank=True)
    file_size_bytes = models.PositiveIntegerField(default=0, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "TTS Generation"
        verbose_name_plural = "TTS Generations"

    def __str__(self) -> str:
        return self.title or f"TTS #{self.id} ({self.created_at.strftime('%Y-%m-%d %H:%M')})"

    def delete(self, *args, **kwargs):
        """Clean up audio file from disk when deleted."""
        audio_path = self.audio_file.path if self.audio_file else None
        super().delete(*args, **kwargs)
        if audio_path and os.path.exists(audio_path):
            try:
                os.remove(audio_path)
            except OSError:
                pass

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title or (self.text[:50] + "..." if len(self.text) > 50 else self.text),
            "text": self.text,
            "character_count": self.character_count,
            "provider_requested": self.provider_requested,
            "provider_used": self.provider_used,
            "fallback_occurred": self.fallback_occurred,
            "keys_used": self.keys_used,
            "voice_name": self.voice_name,
            "audio_url": self.audio_file.url if self.audio_file else "",
            "duration_seconds": self.duration_seconds,
            "file_size_bytes": self.file_size_bytes,
            "created_at": self.created_at.strftime("%b %d, %Y %H:%M"),
        }
