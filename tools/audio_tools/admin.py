from django.contrib import admin

from .models import SavedLesson


@admin.register(SavedLesson)
class SavedLessonAdmin(admin.ModelAdmin):
    list_display = ("title", "cue_count", "duration_seconds", "created_at")
    search_fields = ("title",)
