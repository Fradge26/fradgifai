import json
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

import click
from mutagen import File, MutagenError

from . import paths
from .api.music import get_audio_file_info

GROUP_LABELS = {"albums": "Albums", "movies": "Movies", "tv": "TV", "pdfs": "PDFs"}


def index_path():
    path = paths.SEARCH_INDEX_PATH
    if (
        path.resolve() != path
        or path.is_relative_to(paths.STATIC_DIR.resolve())
        or path.is_relative_to(paths.MEDIA_DIR.resolve())
    ):
        raise ValueError("Search index requires a private, symlink-free path")
    return path


def read_index():
    snapshot = json.loads(index_path().read_bytes())
    if (
        not isinstance(snapshot, dict)
        or snapshot.get("version") != 1
        or any(not isinstance(snapshot.get(group), list) for group in GROUP_LABELS)
    ):
        raise ValueError("Invalid search index")
    return snapshot


def safe_name(name):
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return "\\" not in name and all(
        ord(char) >= 32 and ord(char) != 127 for char in name
    )


def walk_library(root, library):
    try:
        if library.resolve(strict=True) != library or not library.is_dir():
            raise ValueError("Invalid media library")
    except FileNotFoundError:
        return

    def raise_walk_error(error):
        raise error

    for folder, directories, filenames in library.walk(on_error=raise_walk_error):
        directories[:] = [
            name
            for name in directories
            if safe_name(name) and paths.symlink_free(folder / name)
        ]
        relative = folder.relative_to(root)
        yield folder, relative, filenames


def scan_albums(root):
    music = root / paths.MUSIC_DIR_REL.relative_to("media")
    albums = []
    skipped = 0
    for folder, _, filenames in walk_library(root, music):
        if folder == music:
            continue
        candidates = sorted(
            (
                name
                for name in filenames
                if safe_name(name) and name.lower().endswith(".mp3")
            ),
            key=lambda name: (not name.endswith(".mp3"), name),
        )
        for filename in candidates:
            track = folder / filename
            if not paths.unlinked_regular_file(track):
                continue
            try:
                audio = File(track)
                if audio is None:
                    skipped += 1
                    continue
                artist, album, year = get_audio_file_info(audio)
            except MutagenError, IndexError, ValueError:
                skipped += 1
                continue
            albums.append(
                {
                    "artist": artist,
                    "album": album,
                    "year": year,
                    "path": folder.relative_to(music).as_posix(),
                }
            )
            break
    return albums, skipped


def file_rows(root, library, extensions):
    for folder, relative, filenames in walk_library(root, root / library):
        for name in filenames:
            path = folder / name
            if (
                safe_name(name)
                and path.suffix.lower() in extensions
                and paths.unlinked_regular_file(path)
            ):
                yield {"filename": name, "path": (relative / name).as_posix()}


def build_index():
    root = paths.MEDIA_DIR
    if not paths.symlink_free(root) or not root.is_dir():
        raise ValueError("Media root must be a directory")
    albums, skipped = scan_albums(root)
    snapshot = {
        "version": 1,
        "albums": sorted(
            albums,
            key=lambda row: (
                row["artist"].casefold(),
                row["album"].casefold(),
                row["path"],
            ),
        ),
    }
    for group, library, extensions in (
        ("movies", "movies", paths.VIDEO_PLAYER_EXTENSIONS),
        ("tv", "tv", paths.VIDEO_PLAYER_EXTENSIONS),
        ("pdfs", "sheets", {".pdf"}),
    ):
        snapshot[group] = sorted(
            file_rows(root, library, extensions),
            key=lambda row: (row["filename"].casefold(), row["path"]),
        )
    return snapshot, skipped


@contextmanager
def rebuild_lock(path):
    # Closing the handle releases the lock even after a process is interrupted.
    if path.resolve() != path:
        raise ValueError("Search index lock requires a symlink-free path")
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise click.ClickException(
                "Another search rebuild is running or the lock is unavailable"
            ) from error
        yield


def publish_index(path, snapshot):
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            delete=False,
        ) as output:
            temporary = Path(output.name)
            json.dump(snapshot, output, separators=(",", ":"))
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def rebuild_snapshot():
    try:
        path = index_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with rebuild_lock(path.with_name(path.name + ".lock")):
            snapshot, skipped = build_index()
            publish_index(path, snapshot)
    except (OSError, ValueError, RuntimeError) as error:
        raise click.ClickException(
            "Search rebuild failed. The previous index was kept."
        ) from error

    return snapshot, skipped


@click.command("rebuild-search")
def rebuild_search():
    """Rebuild the Global Search snapshot and its Music Search projection."""
    snapshot, skipped = rebuild_snapshot()
    counts = ", ".join(
        f"{label}: {len(snapshot[group])}" for group, label in GROUP_LABELS.items()
    )
    click.echo(f"{counts}. Unrecognized or malformed audio files skipped: {skipped}.")
