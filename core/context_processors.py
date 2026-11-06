"""
Template context processors for my_toolkit platform shell.
"""

import json
from core.tool_registry import get_registered_tools, get_tool_categories


def toolkit_context(request):
    """
    Exposes registered tools, categories, and client-side search data to all templates.
    """
    tools = get_registered_tools()
    categories = get_tool_categories()

    tools_data = [
        {
            'slug': t.slug,
            'name': t.name,
            'description': t.description,
            'category': t.category,
            'keywords': list(t.keywords),
            'url': f'/tools/{t.slug}/',
            'order': t.order,
        }
        for t in tools
    ]

    return {
        'all_registered_tools': tools,
        'all_categories': categories,
        'tools_json': json.dumps(tools_data),
    }
