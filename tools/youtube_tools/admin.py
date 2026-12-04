from django.contrib import admin
from .models import YouTubeDownload, YouTubeTranscript, YouTubeVideoMetadata


@admin.register(YouTubeTranscript)
class YouTubeTranscriptAdmin(admin.ModelAdmin):
    list_display = ("video_id", "title", "channel_name", "duration_seconds", "created_at")
    search_fields = ("video_id", "title", "channel_name")
    list_filter = ("created_at",)


@admin.register(YouTubeVideoMetadata)
class YouTubeVideoMetadataAdmin(admin.ModelAdmin):
    list_display = ("video_id", "title", "channel_title", "duration_seconds", "view_count", "created_at")
    search_fields = ("video_id", "title", "channel_title")
    list_filter = ("created_at",)


@admin.register(YouTubeDownload)
class YouTubeDownloadAdmin(admin.ModelAdmin):
    list_display = ("video_id", "title", "channel", "mode", "quality", "file_size", "created_at")
    search_fields = ("video_id", "title", "channel")
    list_filter = ("mode", "created_at")
