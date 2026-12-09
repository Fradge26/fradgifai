if (/^\/media\/(movies|tv)\//.test(window.location.pathname)) {
    for (const link of document.querySelectorAll("#indexlist td.indexcolname a")) {
        const url = new URL(link.href);
        if (url.origin !== window.location.origin ||
            url.search || url.hash ||
            url.pathname.slice(0, url.pathname.lastIndexOf("/") + 1) !== window.location.pathname) {
            continue;
        }

        let path;
        try {
            path = decodeURIComponent(url.pathname);
        } catch {
            // Keep Apache's direct link for names the player cannot decode.
            continue;
        }

        if (!/\.(mp4|m4v|avi|mov|mkv|wmv|flv|webm|mpeg|mpg)$/i.test(path)) {
            continue;
        }

        const playerLink = document.createElement("a");
        const query = new URLSearchParams({ file: path });
        playerLink.href = `/video/player?${query}`;
        playerLink.textContent = "Open in Movi Player";
        playerLink.setAttribute("aria-label", `Open ${link.textContent} in Movi Player`);
        link.after(" ", playerLink);
    }
}
