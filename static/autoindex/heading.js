const directoryHeading = document.getElementById("directory-heading");
let directoryPath = window.location.pathname;

try {
    directoryPath = decodeURI(directoryPath);
} catch (error) {
    // Keep the original path when a filename contains invalid UTF-8 escapes.
}

directoryHeading.textContent = `Index of ${directoryPath}`;
