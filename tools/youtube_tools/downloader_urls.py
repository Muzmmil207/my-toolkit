from django.urls import path

from . import views

app_name = "youtube_downloader"

urlpatterns = [
    path("", views.downloader_index, name="index"),
    path("progress/<str:token>/", views.downloader_progress, name="progress"),
    path("<int:pk>/file/", views.downloader_file, name="file"),
    path("<int:pk>/delete/", views.downloader_delete, name="delete"),
]
