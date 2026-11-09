from django.urls import path
from . import views

app_name = "tts_tools"

urlpatterns = [
    path("", views.index, name="index"),
    path("api/generate/", views.generate_speech, name="generate"),
    path("api/voices/", views.list_voices, name="voices"),
    path("api/presets/", views.manage_preset, name="preset_manage"),
    path("api/presets/<int:pk>/delete/", views.delete_preset, name="preset_delete"),
    path("api/generations/<int:pk>/delete/", views.delete_generation, name="generation_delete"),
]
