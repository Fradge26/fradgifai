const container = document.getElementById("video-playback");
const choice = document.getElementById("video-player-choice");
const select = document.getElementById("video-player-select");
const nativePlayer = document.getElementById("native-player");
const mediaUrl = nativePlayer.src;
const preferenceKey = "fradgifai.videoPlayer";
let selectionVersion = 0;

function showNativePlayer() {
    select.value = "native";
    if (nativePlayer.parentElement !== container) {
        nativePlayer.src = mediaUrl;
        // Removing Movi invokes its custom element teardown.
        container.replaceChildren(nativePlayer);
    }
}

async function showSelectedPlayer() {
    const version = ++selectionVersion;
    if (select.value === "native") {
        showNativePlayer();
        return;
    }

    if (nativePlayer.parentElement === container) {
        nativePlayer.pause();
        nativePlayer.removeAttribute("src");
        nativePlayer.load();
    }

    const loading = document.createElement("p");
    loading.setAttribute("role", "status");
    loading.textContent = "Loading Movi Player…";
    container.replaceChildren(loading);

    try {
        await import("https://cdn.jsdelivr.net/npm/movi-player@0.4.1/dist/element.js");
    } catch {
        if (version === selectionVersion) {
            showNativePlayer();
        }
        return;
    }

    if (version !== selectionVersion) {
        return;
    }
    if (!customElements.get("movi-player")) {
        showNativePlayer();
        return;
    }

    const player = document.createElement("movi-player");
    player.setAttribute("controls", "");
    player.setAttribute("playsinline", "");
    player.setAttribute("theme", "dark");
    player.setAttribute("src", mediaUrl);
    player.addEventListener("error", () => {
        if (player.parentElement === container) {
            showNativePlayer();
        }
    }, { once: true });
    container.replaceChildren(player);
}

try {
    if (localStorage.getItem(preferenceKey) === "native") {
        select.value = "native";
    }
} catch {
    // The selector still works when browser storage is unavailable.
}

select.addEventListener("change", () => {
    try {
        localStorage.setItem(preferenceKey, select.value);
    } catch {
        // Keep the selection for this page even when it cannot be saved.
    }
    showSelectedPlayer();
});

choice.hidden = false;
showSelectedPlayer();
