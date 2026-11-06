"""
Platform views for my_toolkit core app.
"""

from collections import Counter
from django.shortcuts import render
from core.tool_registry import get_registered_tools, get_tool_categories


def home(request):
    """
    Toolkit homepage.
    Displays hero search, category filters, recents section, and all tools grid (or empty state).
    """
    tools = get_registered_tools()
    all_categories = get_tool_categories()

    # Category counts
    category_counts = Counter(t.category for t in tools)

    query = request.GET.get('q', '').strip()
    selected_category = request.GET.get('category', '').strip()
    filter_type = request.GET.get('filter', '').strip()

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

    category_list = [
        {'name': cat, 'count': category_counts.get(cat, 0)}
        for cat in all_categories
    ]

    context = {
        'total_tools_count': len(tools),
        'tools': filtered_tools,
        'category_list': category_list,
        'query': query,
        'selected_category': selected_category,
        'filter_type': filter_type,
    }
    return render(request, 'core/home.html', context)


def saved_results(request):
    """
    Saved results and generated outputs log.
    Displays saved files, exports, and history.
    """
    return render(request, 'core/saved_results.html')


def category_view(request, category):
    """
    Category directory page showing tools for a specific domain.
    """
    tools = get_registered_tools()
    matching_tools = [t for t in tools if t.category.lower() == category.lower()]

    context = {
        'category': category,
        'tools': matching_tools,
        'total_in_category': len(matching_tools),
    }
    return render(request, 'core/category.html', context)
