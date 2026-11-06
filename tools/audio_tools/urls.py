from django.urls import path
from . import views

app_name = "pronunciation_player"

urlpatterns = [
    path("", views.player_view, name="player"),
    path("save/", views.save_lesson_view, name="save_lesson"),
    path("lesson/<int:lesson_id>/", views.load_lesson_view, name="load_lesson"),
    path("lesson/<int:lesson_id>/delete/", views.delete_lesson_view, name="delete_lesson"),
]
