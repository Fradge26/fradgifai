(() => {
    const category = document.getElementById('category');
    function showFields() {
        const titles = {tv: 'Series title', sheet_music: 'Piece title'};
        document.getElementById('title-label').textContent =
            (titles[category.value] || 'Title') + ' (required)';
        for (const group of document.querySelectorAll('[data-category]')) {
            group.disabled = group.hidden = group.dataset.category !== category.value;
        }
    }
    category.addEventListener('change', showFields);
    window.addEventListener('pageshow', showFields);
    showFields();
})();
