(() => {
    const musicRoot = "/media/music/complete/";
    const currentPath = window.location.pathname;
    if (currentPath !== "/media/music/" && !currentPath.startsWith(musicRoot)) {
        return;
    }

    for (const link of document.querySelectorAll("#indexlist td.indexcolname a")) {
        const url = new URL(link.href);
        const directory = url.pathname.slice(0, -1);
        if (url.origin !== window.location.origin || url.search || url.hash ||
            !url.pathname.endsWith("/") || !url.pathname.startsWith(musicRoot) ||
            directory.slice(0, directory.lastIndexOf("/") + 1) !== currentPath) {
            continue;
        }

        let path;
        try {
            path = url.pathname === musicRoot ? "." :
                directory.slice(musicRoot.length).split("/").map(segment => {
                    const name = decodeURIComponent(segment);
                    if (/[/\\\x00-\x1f\x7f]/.test(name)) {
                        throw new URIError("Invalid directory name");
                    }
                    return name;
                }).join("/");
        } catch {
            continue;
        }

        link.href = `/music/open/?${new URLSearchParams({ path })}`;
    }
})();
