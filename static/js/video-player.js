const container = document.getElementById("video-playback");
const choice = document.getElementById("video-player-choice");
const select = document.getElementById("video-player-select");
const nativePlayer = document.getElementById("native-player");
const mediaUrl = nativePlayer.src;
const preferenceKey = "fradgifai.videoPlayer";
let selectionVersion = 0;

function setVideoRatio(player, width, height) {
    const ratio = width / height;
    if (width > 0 && height > 0 && Number.isFinite(ratio)) {
        player.style.setProperty("--video-ratio", ratio);
    }
}

function sizeNativePlayer() {
    setVideoRatio(nativePlayer, nativePlayer.videoWidth, nativePlayer.videoHeight);
}

nativePlayer.addEventListener("loadedmetadata", sizeNativePlayer);
nativePlayer.addEventListener("resize", sizeNativePlayer);

function showNativePlayer() {
    select.value = "native";
    nativePlayer.preload = "metadata";
    if (nativePlayer.parentElement !== container) {
        nativePlayer.src = mediaUrl;
        // Removing Movi invokes its custom element teardown.
        container.replaceChildren(nativePlayer);
    }
    sizeNativePlayer();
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
    player.setAttribute("objectfit", "contain");
    nativePlayer.querySelectorAll("track").forEach((nativeTrack, index) => {
        const track = nativeTrack.cloneNode();
        // Movi keys external tracks by language and inserts labels as HTML.
        track.srclang = `und-x-srt-${index}`;
        const label = document.createElement("span");
        label.textContent = nativeTrack.label;
        track.label = label.innerHTML.replaceAll('"', "&quot;").replaceAll("'", "&#39;");
        player.append(track);
    });
    player.setAttribute("src", mediaUrl);
    // Movi reports dimensions here for both its canvas and native playback paths.
    player.addEventListener("resize", ({ detail }) => {
        if (detail) {
            setVideoRatio(player, detail.width, detail.height);
        }
    });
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
const header = choice.parentElement;
const filename = header.querySelector("h1");
const headerObserver = new ResizeObserver(() => {
    const titleBounds = filename.getBoundingClientRect();
    const choiceBounds = choice.getBoundingClientRect();
    choice.classList.toggle(
        "beside-filename",
        titleBounds.top < choiceBounds.bottom && choiceBounds.top < titleBounds.bottom,
    );
});
headerObserver.observe(header);
headerObserver.observe(filename);
headerObserver.observe(choice);

showSelectedPlayer();
