// Lightweight client-side tool search and keyboard shortcuts
document.addEventListener('DOMContentLoaded', () => {
  const searchInput = document.getElementById('tool-search');
  if (!searchInput) return;

  const toolCards = document.querySelectorAll('[data-tool-card]');
  const noMatchesNotice = document.getElementById('no-search-results');

  // Focus search input on slash '/' key if not focused on another input
  document.addEventListener('keydown', (e) => {
    if (e.key === '/' && document.activeElement !== searchInput && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) {
      e.preventDefault();
      searchInput.focus();
    }
  });

  searchInput.addEventListener('input', (e) => {
    const query = e.target.value.trim().toLowerCase();
    let visibleCount = 0;

    toolCards.forEach((card) => {
      const name = (card.getAttribute('data-tool-name') || '').toLowerCase();
      const description = (card.getAttribute('data-tool-description') || '').toLowerCase();
      const category = (card.getAttribute('data-tool-category') || '').toLowerCase();
      const keywords = (card.getAttribute('data-tool-keywords') || '').toLowerCase();

      const matches = !query ||
        name.includes(query) ||
        description.includes(query) ||
        category.includes(query) ||
        keywords.includes(query);

      if (matches) {
        card.classList.remove('hidden');
        visibleCount++;
      } else {
        card.classList.add('hidden');
      }
    });

    if (noMatchesNotice) {
      if (visibleCount === 0 && query !== '') {
        noMatchesNotice.classList.remove('hidden');
      } else {
        noMatchesNotice.classList.add('hidden');
      }
    }
  });
});
