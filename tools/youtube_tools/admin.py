from django.contrib import admin
from .models import YouTubeTranscript


@admin.register(YouTubeTranscript)
class YouTubeTranscriptAdmin(admin.ModelAdmin):
    list_display = ("video_id", "title", "channel_name", "duration_seconds", "created_at")
    search_fields = ("video_id", "title", "channel_name")
    list_filter = ("created_at",)
