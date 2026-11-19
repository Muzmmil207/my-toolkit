from django.urls import path

from . import views

app_name = "slug_generator"

urlpatterns = [
    path("", views.index, name="index"),
    path("api/slugify/", views.slugify_api, name="api_slugify"),
]
