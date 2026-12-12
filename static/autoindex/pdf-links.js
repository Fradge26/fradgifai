(() => {
    const currentPath = window.location.pathname;
    if (!currentPath.startsWith("/media/")) {
        return;
    }

    for (const link of document.querySelectorAll("#indexlist td.indexcolname a")) {
        const url = new URL(link.href);
        if (url.origin !== window.location.origin || url.search || url.hash ||
            url.pathname.slice(0, url.pathname.lastIndexOf("/") + 1) !== currentPath) {
            continue;
        }

        let segments;
        try {
            segments = url.pathname.split("/").map(segment => decodeURIComponent(segment));
        } catch {
            continue;
        }

        const filename = segments.at(-1);
        if (segments.slice(2).some(segment => /[/\\\x00-\x1f\x7f]/.test(segment)) ||
            !/^.+\.pdf$/i.test(filename)) {
            continue;
        }

        link.href = `/pdf/viewer?${new URLSearchParams({ file: segments.join("/") })}`;
    }
})();
