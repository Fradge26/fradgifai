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
                <a class="navbar-item" href="/search">Search</a>
            </div>
        </div>
    `;

    // Insert the navbar at the top of the body
    document.body.insertBefore(navbar, document.body.firstChild);
});
