from django.urls import path

from . import views

# Separate namespace from the transcript tool (youtube_tools); two includes
# cannot share one app_name.
app_name = "youtube_metadata"

urlpatterns = [
    path("", views.metadata_index, name="index"),
    path("<int:pk>/", views.metadata_detail, name="detail"),
    path("<int:pk>/thumbnail/", views.metadata_thumbnail, name="thumbnail"),
    path("<int:pk>/delete/", views.metadata_delete, name="delete"),
]
