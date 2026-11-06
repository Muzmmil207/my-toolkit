import os
from django.db import models


class SavedLesson(models.Model):
    """
    Stores an audio file and its accompanying SRT subtitle transcript
    for repeated pronunciation and shadowing practice.
    """
    title = models.CharField(max_length=200, help_text="A friendly name for this lesson")
    audio_file = models.FileField(upload_to="audio_tools/audio/")
    srt_file = models.FileField(upload_to="audio_tools/transcripts/")
    duration_seconds = models.FloatField(default=0.0, blank=True, help_text="Total audio duration in seconds if known")
    cue_count = models.PositiveIntegerField(default=0, blank=True, help_text="Total number of subtitle cues")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Saved Lesson"
        verbose_name_plural = "Saved Lessons"

    def __str__(self) -> str:
        return self.title

    def delete(self, *args, **kwargs):
        """Clean up media files from disk when lesson is deleted."""
        audio_path = self.audio_file.path if self.audio_file else None
        srt_path = self.srt_file.path if self.srt_file else None
        super().delete(*args, **kwargs)
        if audio_path and os.path.exists(audio_path):
            try:
                os.remove(audio_path)
            except OSError:
                pass
        if srt_path and os.path.exists(srt_path):
            try:
                os.remove(srt_path)
            except OSError:
                pass

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "audio_url": self.audio_file.url if self.audio_file else "",
            "srt_url": self.srt_file.url if self.srt_file else "",
            "cue_count": self.cue_count,
            "duration_seconds": self.duration_seconds,
            "created_at": self.created_at.strftime("%b %d, %Y %H:%M"),
        }
