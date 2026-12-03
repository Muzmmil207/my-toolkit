from django.urls import path

from . import views_resizer

app_name = "image_tools"

urlpatterns = [
    path("", views_resizer.index, name="index"),
    path("run/<str:token>/", views_resizer.detail, name="detail"),
    path("run/<str:token>/zip/", views_resizer.download_zip, name="zip"),
    path("run/<str:token>/file/<int:index>/", views_resizer.download_file, name="file"),
]
