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
            <button class="navbar-item navbar-search-toggle" type="button" aria-label="Search"
                    aria-expanded="false" aria-controls="navbar-search">
                <img src="/static/icons/search_material_symbols_outlined_24.svg" alt="" width="24" height="24">
            </button>
            <form id="navbar-search" class="navbar-search" role="search" aria-label="Site"
                  method="get" action="/search" hidden>
                <input class="input" type="search" name="q" aria-label="Search the media libraries" maxlength="200">
                <button class="button is-link" type="submit">Search</button>
            </form>
            <a role="button" class="navbar-burger" aria-label="menu" aria-expanded="false">
                <span aria-hidden="true"></span>
                <span aria-hidden="true"></span>
                <span aria-hidden="true"></span>
                <span aria-hidden="true"></span>
            </a>
        </div>
        <div class="navbar-menu">
            <div class="navbar-start">
                <a class="navbar-item" href="/media/movies/">Movies</a>
                <a class="navbar-item" href="/media/tv/">TV</a>

                <!-- Music dropdown with sub-options -->
                <div class="navbar-item has-dropdown is-hoverable">
                    <a class="navbar-link" href="/media/music/complete/">Music</a>
                    <div class="navbar-dropdown">
                        <a class="navbar-item" href="/search?type=albums">Search</a>
                        <a class="navbar-item" href="/media/music/complete/">Directory</a>
                    </div>
                </div>

                <a class="navbar-item" href="/media/sheets/">Sheet Music</a>
            </div>
        </div>
    `;

    const searchToggle = navbar.querySelector('.navbar-search-toggle');
    const searchForm = navbar.querySelector('#navbar-search');
    const searchInput = searchForm.querySelector('input');

    function setSearchOpen(open) {
        searchForm.hidden = !open;
        searchToggle.setAttribute('aria-expanded', String(open));
        (open ? searchInput : searchToggle).focus();
    }

    searchToggle.addEventListener('click', () => setSearchOpen(searchForm.hidden));
    navbar.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !searchForm.hidden) {
            event.preventDefault();
            setSearchOpen(false);
        }
    });

    // Insert the navbar at the top of the body
    document.body.insertBefore(navbar, document.body.firstChild);
});
