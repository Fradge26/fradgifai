import os
from heapq import nlargest
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import quote_from_bytes

from flask import after_this_request, jsonify, render_template, request

from ..paths import (
    MEDIA_DIR,
    MUSIC_DIR_REL,
    VIDEO_EXTENSIONS,
    symlink_free,
    unlinked_regular_file,
)
from ..search import private_search_response, search_context
from . import home_bp
from .release_notes import load_releases

AUDIO_EXT = {".mp3"}
SHEET_EXT = {".pdf"}


LIBRARIES = {
    "movies": ("Movies", VIDEO_EXTENSIONS),
    "tv": ("TV", VIDEO_EXTENSIONS),
    "music": ("Music", AUDIO_EXT),
    "sheets": ("Sheets", SHEET_EXT),
}
LATEST_TTL = 60
latest_cache = {}
latest_locks = {library: Lock() for library in LIBRARIES}


@home_bp.get("/releases")
def releases():
    return render_template("releases.html", releases=load_releases())


@home_bp.get("/about")
def about():
    return render_template("about.html")


@home_bp.route("/")
def homepage():
    if {"q", "type", "page"} & request.args.keys():
        after_this_request(private_search_response)
    return render_template(
        "homepage.html",
        libraries=LIBRARIES,
        search_endpoint="home.homepage",
        homepage_search=True,
        **search_context(),
    )


@home_bp.get("/latest-media/<library>")
def latest_media(library):
    if library not in LIBRARIES:
        response = jsonify(error="Unknown media library")
        response.status_code = 404
    else:
        try:
            response = jsonify(cached_latest_media(library))
        except OSError:
            response = jsonify(error="Could not load latest media")
            response.status_code = 503
    response.cache_control.private = True
    response.cache_control.no_store = True
    return response


def cached_latest_media(library):
    with latest_locks[library]:
        cached = latest_cache.get(library)
        if cached is not None:
            root, expires_at, entries = cached
            if root == MEDIA_DIR and monotonic() < expires_at:
                return entries

        entries = []
        for file in get_latest(library, LIBRARIES[library][1]):
            if library == "music":
                href = f"/music/play/?path={quote_apache(os.path.relpath(file, MUSIC_DIR_REL))}"
            else:
                href = f"/{quote_apache(file)}/"
            entries.append({"text": Path(file).name, "href": href})
        latest_cache[library] = (MEDIA_DIR, monotonic() + LATEST_TTL, entries)
        return entries


def quote_apache(path: str) -> str:
    """
    Quote a filesystem path so that it matches Apache autoindex hrefs.
    Handles surrogate pairs and arbitrary byte sequences.
    """
    # Step 1: Convert to the raw filesystem bytes representation
    # This ensures we get the same byte values Apache uses
    path_bytes = os.fsencode(path.replace(os.sep, "/"))
    path_quoted = quote_from_bytes(path_bytes, safe=b"/")

    # Step 2: Percent-encode all non-ASCII bytes, leaving '/' safe
    return path_quoted


def get_latest(library, exts, num_files=10):
    directory_url = os.path.join(MEDIA_DIR, library.lower())
    folders = get_recent_folders(directory_url, exts, num_files)
    relative_paths = [
        str(Path("media") / Path(folder).relative_to(MEDIA_DIR)) for folder in folders
    ]
    return relative_paths


def matching_media_folders(directory, exts):
    top_level_dir = os.path.basename(os.path.normpath(directory))
    root = directory
    if not symlink_free(Path(root)):
        return
    downloading = os.path.join(MEDIA_DIR, "music", "downloading")
    extensions = tuple(exts)

    def handle_walk_error(error):
        # A library need not exist in an otherwise valid media root.
        if not isinstance(error, FileNotFoundError) or error.filename != root:
            raise error

    for dirpath, dirnames, filenames in os.walk(root, onerror=handle_walk_error):
        if dirpath == downloading:
            dirnames.clear()
            continue
        if os.path.basename(dirpath) == top_level_dir:
            continue
        if any(
            filename.lower().endswith(extensions)
            and unlinked_regular_file(Path(dirpath) / filename)
            for filename in filenames
        ):
            yield dirpath


def get_recent_folders(directory, exts, num_files=10):
    return nlargest(
        num_files, matching_media_folders(directory, exts), key=os.path.getmtime
    )
