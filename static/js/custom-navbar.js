document.addEventListener('DOMContentLoaded', () => {
    const burger = document.querySelector('.navbar-burger');
    const menu = document.querySelector('.navbar-menu');
    const searchToggle = document.querySelector('.navbar-search-toggle');

    if (burger && menu) {
        function setMenuOpen(open) {
            burger.classList.toggle('is-active', open);
            menu.classList.toggle('is-active', open);
            burger.setAttribute('aria-expanded', String(open));
        }

        burger.addEventListener('click', () => {
            setMenuOpen(!menu.classList.contains('is-active'));
        });
        searchToggle?.addEventListener('click', () => setMenuOpen(false));
    }
});

