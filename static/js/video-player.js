const nativePlayer = document.getElementById("native-player");

async function loadMoviPlayer() {
    try {
        await import("https://cdn.jsdelivr.net/npm/movi-player@0.4.1/dist/element.js");
    } catch {
        return;
    }

    if (!customElements.get("movi-player") || !nativePlayer.paused || nativePlayer.played.length) {
        return;
    }

    const player = document.createElement("movi-player");
    player.setAttribute("controls", "");
    player.setAttribute("playsinline", "");
    player.setAttribute("theme", "dark");
    player.setAttribute("src", nativePlayer.src);
    player.addEventListener("error", () => player.replaceWith(nativePlayer), { once: true });
    nativePlayer.replaceWith(player);
}

loadMoviPlayer();
