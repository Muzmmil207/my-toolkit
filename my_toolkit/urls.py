"""
URL configuration for my_toolkit project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from core.tool_registry import get_registered_tools

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('core.urls')),
]

# Dynamically mount each registered tool under /tools/<slug>/
for tool in get_registered_tools():
    urlpatterns.append(
        path(f'tools/{tool.slug}/', include(tool.urlconf))
    )

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
