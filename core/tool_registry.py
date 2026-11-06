"""
Tool registry for my_toolkit.

Provides:
- ToolManifest: A typed metadata structure defining a tool.
- get_registered_tools: Resolves, validates, and orders all tools declared in settings.TOOL_MANIFESTS.
- Support for apps providing single or multiple tools.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from importlib import import_module
import re
from typing import Any, Sequence

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

SLUG_PATTERN = re.compile(r'^[a-z0-9_-]+$')


@dataclass(frozen=True)
class ToolManifest:
    """Metadata specification for an individual tool in my_toolkit."""
    slug: str
    name: str
    description: str
    category: str
    keywords: Sequence[str] = ()
    urlconf: str = ""
    order: int = 100

    def clean(self) -> None:
        """Validate required fields and format."""
        if not self.slug or not isinstance(self.slug, str) or not SLUG_PATTERN.match(self.slug):
            raise ImproperlyConfigured(
                f"ToolManifest slug must be non-empty and contain only lowercase letters, digits, underscores, and dashes: '{self.slug}'"
            )
        if not self.name or not isinstance(self.name, str) or not self.name.strip():
            raise ImproperlyConfigured(f"ToolManifest name must be a non-empty string (slug='{self.slug}')")
        if not self.description or not isinstance(self.description, str) or not self.description.strip():
            raise ImproperlyConfigured(f"ToolManifest description must be a non-empty string (slug='{self.slug}')")
        if not self.category or not isinstance(self.category, str) or not self.category.strip():
            raise ImproperlyConfigured(f"ToolManifest category must be a non-empty string (slug='{self.slug}')")
        if not self.urlconf or not isinstance(self.urlconf, str) or not self.urlconf.strip():
            raise ImproperlyConfigured(f"ToolManifest urlconf must be a valid module path string (slug='{self.slug}')")
        if not isinstance(self.order, int):
            raise ImproperlyConfigured(f"ToolManifest order must be an integer (slug='{self.slug}')")

        # Verify urlconf can be imported and has urlpatterns
        try:
            mod = import_module(self.urlconf)
        except Exception as exc:
            raise ImproperlyConfigured(
                f"ToolManifest urlconf '{self.urlconf}' for tool '{self.slug}' could not be imported: {exc}"
            ) from exc

        if not hasattr(mod, 'urlpatterns'):
            raise ImproperlyConfigured(
                f"ToolManifest urlconf '{self.urlconf}' for tool '{self.slug}' must define 'urlpatterns'"
            )


def load_manifest_entry(entry: str) -> list[ToolManifest]:
    """
    Load tool manifests from an import string formatted as:
        "module.path:ATTRIBUTE"

    The attribute may point to:
    - A single ToolManifest instance
    - An iterable (list/tuple) of ToolManifest instances
    """
    if ':' not in entry:
        raise ImproperlyConfigured(
            f"Invalid manifest import string '{entry}'. Expected format 'module.path:ATTRIBUTE'"
        )

    module_path, attr_name = entry.split(':', 1)
    module_path = module_path.strip()
    attr_name = attr_name.strip()

    try:
        module = import_module(module_path)
    except Exception as exc:
        raise ImproperlyConfigured(
            f"Could not import module '{module_path}' for tool manifest '{entry}': {exc}"
        ) from exc

    try:
        manifest_obj = getattr(module, attr_name)
    except AttributeError as exc:
        raise ImproperlyConfigured(
            f"Module '{module_path}' does not define attribute '{attr_name}'"
        ) from exc

    manifests: list[ToolManifest] = []
    if isinstance(manifest_obj, ToolManifest):
        manifests.append(manifest_obj)
    elif isinstance(manifest_obj, Iterable) and not isinstance(manifest_obj, (str, bytes)):
        for item in manifest_obj:
            if not isinstance(item, ToolManifest):
                raise ImproperlyConfigured(
                    f"Entry '{entry}' contains an item of type {type(item).__name__}, expected ToolManifest"
                )
            manifests.append(item)
    else:
        raise ImproperlyConfigured(
            f"Target '{attr_name}' in '{module_path}' is of type {type(manifest_obj).__name__}; "
            "must be a ToolManifest instance or an iterable of ToolManifest instances."
        )

    return manifests


def get_registered_tools() -> list[ToolManifest]:
    """
    Resolve, validate, and return all registered tools configured in settings.TOOL_MANIFESTS.

    Rejects duplicate slugs and invalid URL configuration references.
    Returns tools sorted by (order, name, slug).
    """
    manifest_entries = getattr(settings, 'TOOL_MANIFESTS', [])
    registered: list[ToolManifest] = []
    seen_slugs: dict[str, str] = {}

    for entry in manifest_entries:
        manifests = load_manifest_entry(entry)
        for manifest in manifests:
            manifest.clean()
            if manifest.slug in seen_slugs:
                raise ImproperlyConfigured(
                    f"Duplicate tool slug detected: '{manifest.slug}' in '{entry}' "
                    f"(already registered from '{seen_slugs[manifest.slug]}')"
                )
            seen_slugs[manifest.slug] = entry
            registered.append(manifest)

    # Stable ordering: by order ascending, then case-insensitive name, then slug
    registered.sort(key=lambda t: (t.order, t.name.lower(), t.slug))
    return registered


def get_tool_by_slug(slug: str) -> ToolManifest | None:
    """Retrieve a registered tool by its unique slug."""
    for tool in get_registered_tools():
        if tool.slug == slug:
            return tool
    return None


def get_tool_categories() -> list[str]:
    """Return a sorted list of unique categories across all registered tools."""
    categories = {tool.category for tool in get_registered_tools()}
    return sorted(categories)
