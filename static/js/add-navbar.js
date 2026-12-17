const navbarStylesheet = document.createElement("link");
navbarStylesheet.rel = "stylesheet";
navbarStylesheet.href = "/static/css/navbar.css";
document.head.appendChild(navbarStylesheet);

document.addEventListener("DOMContentLoaded", () => {
    // Create a navbar container
    const navbar = document.createElement("nav");
    navbar.className = "navbar is-dark fradgifai-navbar";
    navbar.innerHTML = `
        <div class="navbar-brand">
            <a class="navbar-item" href="/">
                <img src="/static/images/fradgify_tight.svg" alt="Fradgify Logo" class="logo-height">
            </a>
            <button type="button" class="navbar-burger" aria-label="menu"
                    aria-expanded="false" aria-controls="navbar-menu">
                <span aria-hidden="true"></span>
                <span aria-hidden="true"></span>
                <span aria-hidden="true"></span>
                <span aria-hidden="true"></span>
            </button>
        </div>
        <div id="navbar-menu" class="navbar-menu">
            <div class="navbar-start">
                <a class="navbar-item" href="/media/movies/">Movies</a>
                <a class="navbar-item" href="/media/tv/">TV</a>
                <a class="navbar-item" href="/media/music/complete/">Music</a>
                <a class="navbar-item" href="/media/sheets/">Sheet Music</a>
                <a class="navbar-item" href="/releases">Release Notes</a>
                <a class="navbar-item" href="/about">About</a>
                <button class="navbar-item navbar-search-toggle" type="button" aria-label="Search"
                        aria-expanded="false" aria-controls="navbar-search">
                    <img src="/static/icons/search_material_symbols_outlined_24.svg" alt="" width="24" height="24">
                </button>
                <form id="navbar-search" class="navbar-search" role="search" aria-label="Site"
                      method="get" action="/search" hidden>
                    <input class="input" type="search" name="q" aria-label="Search the media libraries" maxlength="200">
                    <button class="button is-link" type="submit">Search</button>
                </form>
            </div>
        </div>
    `;

    const searchToggle = navbar.querySelector('.navbar-search-toggle');
    const searchForm = navbar.querySelector('#navbar-search');
    const searchInput = searchForm.querySelector('input');
    const libraryLinks = navbar.querySelector('.navbar-start');
    // The same navigation is used on Flask pages and static directory listings.
    fetch('/requests/availability', { redirect: 'error' }).then(response => {
        if (response.status !== 204) {
            return;
        }
        document.getElementById("about-requests")?.removeAttribute("hidden");
        const requestsLink = document.createElement('a');
        requestsLink.className = 'navbar-item navbar-requests';
        requestsLink.href = '/requests/';
        requestsLink.textContent = 'Requests';
        if (window.location.pathname.startsWith('/requests/')) {
            requestsLink.setAttribute('aria-current', 'page');
        }
        libraryLinks.querySelector('a[href="/releases"]').before(requestsLink);
    }).catch(() => {
        // Keep the link hidden if feedback availability cannot be checked.
    });
    const burger = navbar.querySelector('.navbar-burger');
    const desktop = window.matchMedia('(min-width: 1024px)');

    function placeSearch() {
        const focused = document.activeElement;
        const restoreFocus = focused === searchToggle || searchForm.contains(focused);
        if (desktop.matches) {
            libraryLinks.append(searchToggle, searchForm);
        } else {
            burger.before(searchToggle, searchForm);
        }
        if (restoreFocus) {
            focused.focus({ preventScroll: true });
        }
    }

    function setSearchOpen(open, closeFocus = searchToggle) {
        searchForm.hidden = !open;
        searchToggle.setAttribute('aria-expanded', String(open));
        (open ? searchInput : closeFocus).focus();
    }

    searchToggle.addEventListener('click', () => setSearchOpen(searchForm.hidden));
    burger.addEventListener('click', () => {
        if (!searchForm.hidden) {
            setSearchOpen(false, burger);
        }
    });
    navbar.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !searchForm.hidden) {
            event.preventDefault();
            setSearchOpen(false);
        }
    });

    if (!desktop.matches) {
        placeSearch();
    }
    desktop.addEventListener('change', placeSearch);
    document.body.insertBefore(navbar, document.body.firstChild);
});
