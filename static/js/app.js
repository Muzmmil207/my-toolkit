// my_toolkit — Client-Side Workspace Controller
document.addEventListener('DOMContentLoaded', () => {
  // --------------------------------------------------------------------------
  // Data Hydration: Registered Tools from Server
  // --------------------------------------------------------------------------
  let registeredTools = [];
  try {
    const rawData = document.getElementById('toolkit-tools-data');
    if (rawData && rawData.textContent) {
      registeredTools = JSON.parse(rawData.textContent);
    }
  } catch (err) {
    console.error('Failed to parse toolkit tools data:', err);
  }

  // --------------------------------------------------------------------------
  // Favorites Management (localStorage)
  // --------------------------------------------------------------------------
  const FAVORITES_KEY = 'my_toolkit_favorites';
  const getFavorites = () => {
    try {
      return JSON.parse(localStorage.getItem(FAVORITES_KEY) || '[]');
    } catch {
      return [];
    }
  };

  const setFavorites = (favs) => {
    try {
      localStorage.setItem(FAVORITES_KEY, JSON.stringify(favs));
    } catch {}
  };

  const isFavorite = (slug) => getFavorites().includes(slug);

  const toggleFavorite = (slug) => {
    const favs = getFavorites();
    const idx = favs.indexOf(slug);
    if (idx >= 0) {
      favs.splice(idx, 1);
    } else {
      favs.push(slug);
    }
    setFavorites(favs);
    updateFavoriteButtons();
    filterHomepageCards();
  };

  const updateFavoriteButtons = () => {
    document.querySelectorAll('[data-favorite-btn]').forEach((btn) => {
      const slug = btn.getAttribute('data-tool-slug');
      const starIcon = btn.querySelector('.material-symbols-outlined');
      if (isFavorite(slug)) {
        btn.classList.add('text-amber-500');
        btn.classList.remove('text-outline');
        if (starIcon) {
          starIcon.style.fontVariationSettings = "'FILL' 1";
        }
      } else {
        btn.classList.remove('text-amber-500');
        btn.classList.add('text-outline');
        if (starIcon) {
          starIcon.style.fontVariationSettings = "'FILL' 0";
        }
      }
    });
  };

  // Wire favorite buttons
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-favorite-btn]');
    if (btn) {
      e.preventDefault();
      e.stopPropagation();
      const slug = btn.getAttribute('data-tool-slug');
      if (slug) toggleFavorite(slug);
    }
  });

  // --------------------------------------------------------------------------
  // Recently Used Tracking (localStorage)
  // --------------------------------------------------------------------------
  const RECENTS_KEY = 'my_toolkit_recents';
  const recordToolUsage = (slug) => {
    try {
      let recents = JSON.parse(localStorage.getItem(RECENTS_KEY) || '[]');
      recents = recents.filter((s) => s !== slug);
      recents.unshift(slug);
      if (recents.length > 6) recents.pop();
      localStorage.setItem(RECENTS_KEY, JSON.stringify(recents));
    } catch {}
  };

  // Record tool visit if on a tool page
  const currentPath = window.location.pathname;
  const toolMatch = currentPath.match(/^\/tools\/([a-z0-9_-]+)\//);
  if (toolMatch && toolMatch[1]) {
    recordToolUsage(toolMatch[1]);
  }

  // Hydrate Recently Used Section on Homepage
  const renderRecentlyUsedSection = () => {
    const recentsContainer = document.getElementById('recents-grid');
    const recentsSection = document.getElementById('recents-section');
    if (!recentsContainer || !recentsSection) return;

    try {
      const recents = JSON.parse(localStorage.getItem(RECENTS_KEY) || '[]');
      const matchingTools = recents
        .map((slug) => registeredTools.find((t) => t.slug === slug))
        .filter(Boolean)
        .slice(0, 3);

      if (matchingTools.length === 0) {
        recentsSection.classList.add('hidden');
        return;
      }

      recentsSection.classList.remove('hidden');
      recentsContainer.innerHTML = matchingTools
        .map(
          (t) => `
        <a href="${t.url}" class="bg-surface-container-lowest p-space-md rounded-xl shadow-sm hover:shadow-md transition-all duration-200 flex flex-col justify-between group border border-outline-variant/30">
          <div class="flex items-start justify-between gap-space-sm">
            <div class="flex items-center gap-space-sm min-w-0">
              <div class="w-8 h-8 rounded-lg bg-surface-container flex items-center justify-center text-primary shrink-0 group-hover:bg-primary group-hover:text-on-primary transition-colors">
                <span class="material-symbols-outlined text-lg">build</span>
              </div>
              <div class="flex flex-col min-w-0">
                <span class="font-label-md text-label-md text-on-surface font-semibold truncate">${escapeHtml(t.name)}</span>
                <span class="font-body-sm text-body-sm text-outline truncate">${escapeHtml(t.category)}</span>
              </div>
            </div>
            <button class="p-1 rounded hover:bg-surface-container transition-colors ${isFavorite(t.slug) ? 'text-amber-500' : 'text-outline'}" data-favorite-btn data-tool-slug="${t.slug}">
              <span class="material-symbols-outlined text-base" style="font-variation-settings: 'FILL' ${isFavorite(t.slug) ? 1 : 0};">star</span>
            </button>
          </div>
          <p class="font-body-sm text-body-sm text-on-surface-variant mt-2 line-clamp-1">${escapeHtml(t.description)}</p>
          <div class="flex items-center justify-between mt-space-md pt-2 text-outline border-t border-outline-variant/20">
            <span class="font-code-sm text-code-sm">Open workspace</span>
            <span class="material-symbols-outlined text-sm group-hover:translate-x-0.5 transition-transform text-primary">arrow_forward</span>
          </div>
        </a>`
        )
        .join('');
    } catch {}
  };

  // --------------------------------------------------------------------------
  // Homepage Instant Search & Filter
  // --------------------------------------------------------------------------
  const filterHomepageCards = () => {
    const searchInput = document.getElementById('workspace-search') || document.getElementById('tool-search');
    const toolCards = document.querySelectorAll('[data-tool-card]');
    const noResults = document.getElementById('no-search-results');
    const urlParams = new URLSearchParams(window.location.search);
    const filterFavoritesOnly = urlParams.get('filter') === 'favorites';

    const query = (searchInput ? searchInput.value : '').trim().toLowerCase();
    let visibleCount = 0;

    toolCards.forEach((card) => {
      const slug = card.getAttribute('data-tool-slug') || '';
      const name = (card.getAttribute('data-tool-name') || '').toLowerCase();
      const description = (card.getAttribute('data-tool-description') || '').toLowerCase();
      const category = (card.getAttribute('data-tool-category') || '').toLowerCase();
      const keywords = (card.getAttribute('data-tool-keywords') || '').toLowerCase();

      const matchesQuery =
        !query ||
        name.includes(query) ||
        description.includes(query) ||
        category.includes(query) ||
        keywords.includes(query);

      const matchesFavorite = !filterFavoritesOnly || isFavorite(slug);

      if (matchesQuery && matchesFavorite) {
        card.classList.remove('hidden');
        visibleCount++;
      } else {
        card.classList.add('hidden');
      }
    });

    if (noResults) {
      if (visibleCount === 0 && (query || filterFavoritesOnly)) {
        noResults.classList.remove('hidden');
      } else {
        noResults.classList.add('hidden');
      }
    }
  };

  const workspaceSearch = document.getElementById('workspace-search') || document.getElementById('tool-search');
  if (workspaceSearch) {
    workspaceSearch.addEventListener('input', filterHomepageCards);
  }

  // --------------------------------------------------------------------------
  // Command Palette Controller (⌘K / Ctrl+K / Modal)
  // --------------------------------------------------------------------------
  const paletteBackdrop = document.getElementById('command-palette-backdrop');
  const paletteInput = document.getElementById('command-palette-input');
  const paletteResults = document.getElementById('command-palette-results');
  const paletteClearBtn = document.getElementById('command-palette-clear');
  let selectedIndex = 0;
  let currentMatches = [];

  const openPalette = () => {
    if (!paletteBackdrop) return;
    paletteBackdrop.classList.remove('hidden');
    document.body.classList.add('overflow-hidden');
    if (paletteInput) {
      paletteInput.value = '';
      paletteInput.focus();
    }
    renderPaletteResults('');
  };

  const closePalette = () => {
    if (!paletteBackdrop) return;
    paletteBackdrop.classList.add('hidden');
    document.body.classList.remove('overflow-hidden');
  };

  const workspaceActions = [
    {
      name: 'Theme: Switch to Dark Mode',
      description: 'Set workspace appearance to deep slate dark theme',
      category: 'Appearance',
      icon: 'dark_mode',
      keywords: ['dark', 'mode', 'theme', 'black', 'night'],
      action: () => (window.setToolkitTheme ? window.setToolkitTheme('dark') : null),
    },
    {
      name: 'Theme: Switch to Light Mode',
      description: 'Set workspace appearance to clean light theme',
      category: 'Appearance',
      icon: 'light_mode',
      keywords: ['light', 'mode', 'theme', 'white', 'day'],
      action: () => (window.setToolkitTheme ? window.setToolkitTheme('light') : null),
    },
    {
      name: 'Theme: Follow System Preference',
      description: 'Automatically match your operating system theme',
      category: 'Appearance',
      icon: 'desktop_windows',
      keywords: ['system', 'mode', 'theme', 'auto', 'preference', 'os'],
      action: () => (window.setToolkitTheme ? window.setToolkitTheme('system') : null),
    },
  ];

  const renderPaletteResults = (query) => {
    if (!paletteResults) return;
    const q = query.trim().toLowerCase();
    if (paletteClearBtn) {
      if (q) {
        paletteClearBtn.classList.remove('hidden');
      } else {
        paletteClearBtn.classList.add('hidden');
      }
    }

    const matchedTools = registeredTools.filter((t) => {
      if (!q) return true;
      return (
        t.name.toLowerCase().includes(q) ||
        t.description.toLowerCase().includes(q) ||
        t.category.toLowerCase().includes(q) ||
        (t.keywords && t.keywords.some((kw) => kw.toLowerCase().includes(q)))
      );
    });

    const matchedActions = workspaceActions.filter((a) => {
      if (!q) return true;
      return (
        a.name.toLowerCase().includes(q) ||
        a.description.toLowerCase().includes(q) ||
        a.category.toLowerCase().includes(q) ||
        (a.keywords && a.keywords.some((kw) => kw.toLowerCase().includes(q)))
      );
    });

    currentMatches = [...matchedTools, ...matchedActions];
    selectedIndex = 0;

    if (currentMatches.length === 0) {
      paletteResults.innerHTML = `
        <div class="p-space-lg text-center text-outline font-body-sm">
          ${q ? 'No items found matching "' + escapeHtml(q) + '"' : 'No tools or actions registered yet.'}
        </div>`;
      return;
    }

    paletteResults.innerHTML = `
      <div class="space-y-1">
        <div class="flex items-center justify-between px-space-md py-1">
          <span class="font-label-sm text-label-sm font-semibold tracking-wider uppercase text-on-surface-variant">Results</span>
          <span class="font-code-sm text-code-sm text-outline">${currentMatches.length} match${currentMatches.length === 1 ? '' : 'es'}</span>
        </div>
        ${currentMatches
          .map((item, idx) => `
          <div class="palette-row group flex items-start justify-between p-space-md rounded-lg cursor-pointer transition-all ${
            idx === selectedIndex ? 'bg-surface-container-high' : 'hover:bg-surface-container'
          }" data-index="${idx}">
            <div class="flex items-start gap-space-md min-w-0 pr-space-sm">
              <div class="w-8 h-8 rounded-lg bg-surface-container flex items-center justify-center shrink-0 text-primary mt-0.5">
                <span class="material-symbols-outlined text-lg">${item.icon || 'build'}</span>
              </div>
              <div class="flex flex-col min-w-0">
                <div class="flex items-center gap-space-sm leading-tight">
                  <span class="font-label-md text-label-md font-semibold text-on-surface truncate">${escapeHtml(item.name)}</span>
                  <span class="font-code-sm text-code-sm px-1.5 py-0.2 rounded bg-surface-container-lowest text-outline border border-outline-variant/40">${escapeHtml(item.category)}</span>
                </div>
                <p class="font-body-sm text-body-sm text-on-surface-variant mt-0.5 truncate">${escapeHtml(item.description)}</p>
              </div>
            </div>
            <div class="flex items-center gap-1.5 shrink-0 self-center text-outline">
              <span class="font-code-sm text-code-sm">↵</span>
            </div>
          </div>`)
          .join('')}
      </div>`;
  };

  const highlightSelection = () => {
    const rows = paletteResults.querySelectorAll('.palette-row');
    rows.forEach((row, idx) => {
      if (idx === selectedIndex) {
        row.classList.add('bg-surface-container-high');
        row.scrollIntoView({ block: 'nearest' });
      } else {
        row.classList.remove('bg-surface-container-high');
      }
    });
  };

  const executeSelection = (idx) => {
    const item = currentMatches[idx];
    if (!item) return;
    if (item.action) {
      item.action();
      closePalette();
    } else if (item.url) {
      window.location.href = item.url;
    }
  };

  // Palette Input Listeners
  if (paletteInput) {
    paletteInput.addEventListener('input', (e) => {
      renderPaletteResults(e.target.value);
    });

    paletteInput.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        if (currentMatches.length > 0) {
          selectedIndex = (selectedIndex + 1) % currentMatches.length;
          highlightSelection();
        }
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (currentMatches.length > 0) {
          selectedIndex = (selectedIndex - 1 + currentMatches.length) % currentMatches.length;
          highlightSelection();
        }
      } else if (e.key === 'Enter') {
        e.preventDefault();
        executeSelection(selectedIndex);
      } else if (e.key === 'Escape') {
        e.preventDefault();
        closePalette();
      }
    });
  }

  if (paletteClearBtn) {
    paletteClearBtn.addEventListener('click', () => {
      if (paletteInput) {
        paletteInput.value = '';
        paletteInput.focus();
        renderPaletteResults('');
      }
    });
  }

  // Click on results
  if (paletteResults) {
    paletteResults.addEventListener('click', (e) => {
      const row = e.target.closest('.palette-row');
      if (row) {
        const idx = parseInt(row.getAttribute('data-index'), 10);
        executeSelection(idx);
      }
    });
  }

  // Close when clicking outside
  if (paletteBackdrop) {
    paletteBackdrop.addEventListener('click', (e) => {
      if (e.target === paletteBackdrop) {
        closePalette();
      }
    });
  }

  // Trigger buttons
  const topbarBtn = document.getElementById('topbar-search-btn');
  if (topbarBtn) topbarBtn.addEventListener('click', openPalette);

  const sidebarBtn = document.getElementById('open-palette-sidebar-btn');
  if (sidebarBtn) sidebarBtn.addEventListener('click', openPalette);

  // Global Keydown (⌘K, Ctrl+K, /)
  document.addEventListener('keydown', (e) => {
    const isCmdK = (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k';
    const isSlash = e.key === '/' && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName);

    if (isCmdK || isSlash) {
      e.preventDefault();
      openPalette();
    } else if (e.key === 'Escape' && paletteBackdrop && !paletteBackdrop.classList.contains('hidden')) {
      closePalette();
    }
  });

  // --------------------------------------------------------------------------
  // Copy to Clipboard Buttons
  // --------------------------------------------------------------------------
  document.addEventListener('click', async (e) => {
    const copyBtn = e.target.closest('[data-copy-target]');
    if (copyBtn) {
      const targetSelector = copyBtn.getAttribute('data-copy-target');
      const targetEl = document.querySelector(targetSelector);
      if (targetEl) {
        const textToCopy = targetEl.value || targetEl.textContent || '';
        try {
          await navigator.clipboard.writeText(textToCopy.trim());
          const originalHtml = copyBtn.innerHTML;
          copyBtn.innerHTML = `
            <span class="material-symbols-outlined text-sm text-emerald-600">check</span>
            <span class="text-emerald-600 font-semibold">Copied!</span>`;
          setTimeout(() => {
            copyBtn.innerHTML = originalHtml;
          }, 2000);
        } catch (err) {
          console.error('Clipboard copy failed:', err);
        }
      }
    }
  });

  // Initial runs
  updateFavoriteButtons();
  renderRecentlyUsedSection();
  filterHomepageCards();
});

// Helper
function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}
