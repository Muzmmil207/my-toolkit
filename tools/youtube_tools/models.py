from django.db import models
from django.urls import reverse


def format_seconds_to_timestamp(seconds: float) -> str:
    """Format seconds into HH:MM:SS or MM:SS string."""
    total_seconds = int(seconds)
    secs = total_seconds % 60
    total_minutes = total_seconds // 60
    mins = total_minutes % 60
    hours = total_minutes // 60
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


class YouTubeTranscript(models.Model):
    """
    Stores a fetched YouTube transcript and its metadata in SQLite
    for offline viewing, searching, and exporting.
    """
    video_id = models.CharField(max_length=32, db_index=True)
    title = models.CharField(max_length=500, blank=True)
    channel_name = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=100, blank=True)
    duration_seconds = models.PositiveIntegerField(default=0)
    publish_date = models.CharField(max_length=50, blank=True)
    description = models.TextField(blank=True)
    raw_data = models.JSONField(
        default=dict,
        help_text="Full JSON payload received from the transcript API",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "YouTube Transcript"
        verbose_name_plural = "YouTube Transcripts"

    def __str__(self) -> str:
        return self.title or self.video_id

    def get_absolute_url(self) -> str:
        return reverse("youtube_tools:transcript_detail", kwargs={"pk": self.pk})

    @property
    def formatted_duration(self) -> str:
        return format_seconds_to_timestamp(self.duration_seconds)

    @property
    def available_languages(self) -> list[str]:
        """Returns list of language codes available in raw_data."""
        languages = self.raw_data.get("availableLanguages", [])
        if languages:
            return languages
        tracks = self.raw_data.get("tracks", [])
        return [t.get("language", "en") for t in tracks if t.get("language")]

    @property
    def chapters(self) -> list[dict]:
        """Returns list of chapters with formatted start timestamps."""
        raw_chapters = self.raw_data.get("chapters", [])
        results = []
        for ch in raw_chapters:
            start = ch.get("start_time", 0)
            try:
                start_sec = float(start)
            except (ValueError, TypeError):
                start_sec = 0.0
            results.append({
                "title": ch.get("title", ""),
                "start_time": start_sec,
                "start_formatted": format_seconds_to_timestamp(start_sec),
            })
        return results

    def get_track(self, language_code: str | None = None) -> dict | None:
        """Finds track matching language_code, or falls back to first track."""
        tracks = self.raw_data.get("tracks", [])
        if not tracks:
            return None
        if language_code:
            for track in tracks:
                if track.get("language", "").lower() == language_code.lower():
                    return track
        return tracks[0]

    def get_clean_cues(self, language_code: str | None = None) -> list[dict]:
        """
        Extracts dialogue cues with start, duration, end, and formatted timestamp.
        Filters out whitespace-only items.
        """
        track = self.get_track(language_code)
        if not track:
            return []

        cues = track.get("transcript", [])
        clean_cues = []
        for cue in cues:
            text = (cue.get("text") or "").strip()
            if not text:
                continue

            try:
                start = float(cue.get("start", 0))
            except (ValueError, TypeError):
                start = 0.0

            try:
                dur = float(cue.get("dur", 0))
            except (ValueError, TypeError):
                dur = 0.0

            end = start + dur
            clean_cues.append({
                "start": start,
                "dur": dur,
                "end": end,
                "start_formatted": format_seconds_to_timestamp(start),
                "text": text,
            })
        return clean_cues

    def get_full_text(self, language_code: str | None = None) -> str:
        """Returns the full transcript as readable paragraphs."""
        # Check if top-level 'text' exists in raw_data
        top_text = (self.raw_data.get("text") or "").strip()
        if top_text and not language_code:
            return top_text

        cues = self.get_clean_cues(language_code)
        if cues:
            return " ".join(c["text"] for c in cues)
        return top_text


class YouTubeVideoMetadata(models.Model):
    """
    Caches one YouTube Data API v3 videos.list item in SQLite for history
    and offline re-viewing. Detailed fields are read from raw_data.
    """
    video_id = models.CharField(max_length=32, unique=True)
    title = models.CharField(max_length=500, blank=True)
    channel_title = models.CharField(max_length=255, blank=True)
    channel_id = models.CharField(max_length=100, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(default=0)
    view_count = models.BigIntegerField(default=0)
    tags = models.JSONField(default=list, blank=True)
    thumbnails = models.JSONField(default=dict, blank=True)
    description = models.TextField(blank=True)
    raw_data = models.JSONField(
        default=dict,
        blank=True,
        help_text="Full videos.list item returned by the YouTube Data API",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "YouTube Video Metadata"
        verbose_name_plural = "YouTube Video Metadata"

    def __str__(self) -> str:
        return self.title or self.video_id

    def get_absolute_url(self) -> str:
        return reverse("youtube_metadata:detail", kwargs={"pk": self.pk})

    @property
    def formatted_duration(self) -> str:
        return format_seconds_to_timestamp(self.duration_seconds)

    @property
    def tags_comma_separated(self) -> str:
        return ", ".join(self.tags or [])

    @property
    def best_thumbnail_url(self) -> str:
        thumbnails = self.thumbnails or {}
        for size in ("maxres", "standard", "high", "medium", "default"):
            url = (thumbnails.get(size) or {}).get("url")
            if url:
                return url
        return ""

    @property
    def formatted_views(self) -> str:
        return f"{self.view_count:,}"

    def _stat(self, name: str) -> int:
        try:
            return int((self.raw_data.get("statistics") or {}).get(name) or 0)
        except (TypeError, ValueError):
            return 0

    @property
    def like_count(self) -> int:
        return self._stat("likeCount")

    @property
    def comment_count(self) -> int:
        return self._stat("commentCount")

    @property
    def formatted_likes(self) -> str:
        return f"{self.like_count:,}"

    @property
    def formatted_comments(self) -> str:
        return f"{self.comment_count:,}"

    @property
    def definition(self) -> str:
        return ((self.raw_data.get("contentDetails") or {}).get("definition") or "").upper()

    @property
    def dimension(self) -> str:
        return ((self.raw_data.get("contentDetails") or {}).get("dimension") or "").upper()

    @property
    def has_captions(self) -> bool:
        return (self.raw_data.get("contentDetails") or {}).get("caption") == "true"


class YouTubeDownload(models.Model):
    """One completed local download, kept for re-downloading and deletion."""

    MODE_CHOICES = [("video", "Video"), ("audio", "Audio")]

    video_id = models.CharField(max_length=32, db_index=True)
    title = models.CharField(max_length=500, blank=True)
    channel = models.CharField(max_length=255, blank=True)
    duration_seconds = models.PositiveIntegerField(default=0)
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, default="video")
    quality = models.CharField(max_length=20, blank=True)
    file_path = models.CharField(max_length=500, help_text="Relative to the downloads folder")
    file_size = models.PositiveBigIntegerField(default=0)
    thumbnail_url = models.URLField(max_length=500, blank=True)
    webpage_url = models.URLField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "YouTube Download"
        verbose_name_plural = "YouTube Downloads"

    def __str__(self) -> str:
        return self.title or self.video_id

    @property
    def formatted_duration(self) -> str:
        return format_seconds_to_timestamp(self.duration_seconds)

    @property
    def formatted_size(self) -> str:
        size = float(self.file_size)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024 or unit == "GB":
                return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} GB"

    @property
    def is_audio(self) -> bool:
        return self.mode == "audio"
