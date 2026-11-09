from django.urls import path
from . import views

app_name = "youtube_tools"

urlpatterns = [
    path("", views.transcript_index, name="index"),
    path("<int:pk>/", views.transcript_detail, name="transcript_detail"),
    path("<int:pk>/export/<str:export_format>/", views.transcript_export, name="transcript_export"),
    path("<int:pk>/delete/", views.transcript_delete, name="transcript_delete"),
]
