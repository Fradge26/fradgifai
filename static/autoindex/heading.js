const directoryHeading = document.getElementById("directory-heading");
let directoryPath = window.location.pathname;

try {
    directoryPath = decodeURIComponent(directoryPath);
} catch (error) {
    // Keep the original path when a filename contains invalid UTF-8 escapes.
}

const directoryTitle = `Index of ${directoryPath.replace(/\/+$/, "") || "/"}`;
directoryHeading.textContent = directoryTitle;
document.title = directoryTitle;
