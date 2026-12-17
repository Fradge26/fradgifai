import os
from pathlib import Path


def configured_path(variable, default):
    value = os.environ.get(variable)
    return Path(value).expanduser().resolve() if value else default


APP_ROOT = Path(__file__).resolve().parent.parent
FLASK_APP_DIR = APP_ROOT / "flask_app"
RELEASES_DIR = FLASK_APP_DIR / "releases"
STATIC_DIR = APP_ROOT / "static"
MEDIA_DIR = configured_path("FRADGIFAI_MEDIA_DIR", (APP_ROOT / "media").resolve())
MUSIC_DIR_REL = Path("media") / "music" / "complete"
MUSIC_DIR = MEDIA_DIR / "music" / "complete"
VIDEO_DIRECTORIES = {"movies", "tv"}
VIDEO_EXTENSIONS = {
    ".mp4",
    ".avi",
    ".mov",
    ".mkv",
    ".wmv",
    ".flv",
    ".webm",
    ".mpeg",
    ".mpg",
}
VIDEO_PLAYER_EXTENSIONS = VIDEO_EXTENSIONS | {".m4v"}
SEARCH_INDEX_PATH = (
    Path(
        os.environ.get("FRADGIFAI_SEARCH_INDEX_PATH")
        or APP_ROOT / ".fradgifai-state/search.json"
    )
    .expanduser()
    .absolute()
)
FEEDBACK_DIRECTORY = (
    Path(
        os.environ.get("FRADGIFAI_FEEDBACK_DIRECTORY")
        or APP_ROOT / ".fradgifai-state/feedback"
    )
    .expanduser()
    .absolute()
)
DEFAULT_ALBUMS_JSON_PATH = STATIC_DIR / "json" / "albums.json"
catalog_override = os.environ.get("FRADGIFAI_CATALOG_PATH")
ALBUMS_JSON_PATH = (
    Path(catalog_override).expanduser().absolute()
    if catalog_override
    else DEFAULT_ALBUMS_JSON_PATH
)
DEFAULT_ALBUM_ART_DIR = STATIC_DIR / "album-art"
ALBUM_ART_DIR = configured_path("FRADGIFAI_ART_DIR", DEFAULT_ALBUM_ART_DIR)
ALBUM_ART_DIR_URL = "/static/album-art"


def catalog_file():
    """Choose the same catalog target for reads and rebuilds."""
    path = ALBUMS_JSON_PATH
    if catalog_override and any(
        component.is_symlink() for component in (path, *path.parents)
    ):
        raise ValueError("Catalog path cannot contain symlinks")
    path = Path(os.path.realpath(path, strict=os.path.ALLOW_MISSING))
    if path.exists() and not path.is_file():
        raise ValueError("Catalog path must refer to a regular file")
    return path


def symlink_free(path):
    """Check a normalized absolute path, including its parent directories."""
    try:
        return Path(os.path.realpath(path, strict=os.path.ALLOW_MISSING)) == path
    except OSError, RuntimeError, ValueError:
        return False


def unlinked_regular_file(path):
    return symlink_free(path) and path.is_file()
