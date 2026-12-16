const directoryHeading = document.getElementById("directory-heading");
let directoryPath = window.location.pathname;

try {
    directoryPath = decodeURI(directoryPath);
} catch (error) {
    // Keep the original path when a filename contains invalid UTF-8 escapes.
}

directoryHeading.textContent = `Index of ${directoryPath}`;

// The homepage lists the libraries. Their shared filesystem parent is unavailable.
if (/^\/media\/(movies|tv|music|music\/complete|sheets)\/$/.test(window.location.pathname)) {
    const parent = new URL("../", window.location.href);
    for (const link of document.querySelectorAll("#indexlist td.indexcolname a")) {
        if (link.href === parent.href) {
            link.href = "/";
        }
    }
}
