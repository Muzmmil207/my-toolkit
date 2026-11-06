"""
Shared platform views for my_toolkit core app.
"""

from django.shortcuts import render
from core.tool_registry import get_registered_tools, get_tool_categories


def home(request):
    """
    Toolkit homepage.
    Displays search, category filters, registered tool cards, or an empty state when no tools exist.
    """
    tools = get_registered_tools()
    categories = get_tool_categories()

    query = request.GET.get('q', '').strip()
    selected_category = request.GET.get('category', '').strip()

    filtered_tools = tools
    if selected_category:
        filtered_tools = [t for t in filtered_tools if t.category.lower() == selected_category.lower()]
    if query:
        q_lower = query.lower()
        filtered_tools = [
            t for t in filtered_tools
            if q_lower in t.name.lower()
            or q_lower in t.description.lower()
            or q_lower in t.category.lower()
            or any(q_lower in kw.lower() for kw in t.keywords)
        ]

    context = {
        'total_tools_count': len(tools),
        'tools': filtered_tools,
        'categories': categories,
        'query': query,
        'selected_category': selected_category,
    }
    return render(request, 'core/home.html', context)
