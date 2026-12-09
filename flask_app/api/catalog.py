"""Build and publish the search catalog from a local owner command."""

import errno
import hashlib
import json
import os
import stat
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import click
from mutagen import MutagenError

from . import music, music_bp
from ..paths import catalog_file

STAGING_PREFIX = ".catalog-build-"
MAX_ENTRIES = 250_000
MAX_TRACK_BYTES = 512 * 1024 * 1024
MAX_CATALOG_BYTES = 64 * 1024 * 1024
MAX_SECONDS = 300
MAX_DIAGNOSTICS = 100


class CatalogError(Exception):
    pass


def scan_catalog(root, deadline, skipped):
    directories = [root]
    entries = 0
    while directories:
        directory = directories.pop()
        first_lowercase = first_variant = None
        with os.scandir(directory) as children:
            for child in children:
                entries += 1
                if entries > MAX_ENTRIES or time.monotonic() >= deadline:
                    raise CatalogError("Scan limit reached. Check library size and storage health.")
                if child.is_dir(follow_symlinks=False):
                    directories.append(Path(child.path))
                elif directory != root and child.name.lower().endswith(".mp3"):
                    if not child.is_file(follow_symlinks=False):
                        if child.is_symlink():
                            skipped(Path(child.path), "linked track")
                        continue
                    if child.name.endswith(".mp3") and first_lowercase is None:
                        first_lowercase = child
                    elif first_variant is None:
                        first_variant = child

        track = first_lowercase or first_variant
        if track is None:
            continue
        path = directory.relative_to(root).as_posix()
        try:
            path.encode("utf-8")
            if music.music_directory_url(path) is None:
                skipped(Path(track.path), "unsupported album path")
                continue
            # Recheck containment before passing the path to the metadata reader.
            resolved = music.resolve_music_subpath(track.path)
            if resolved != track.path:
                skipped(Path(track.path), "linked track")
                continue
            fd = os.open(resolved, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as source:
                info = os.fstat(source.fileno())
                if not stat.S_ISREG(info.st_mode):
                    skipped(Path(track.path), "nonregular track")
                    continue
                if info.st_size > MAX_TRACK_BYTES:
                    skipped(Path(track.path), "track size limit")
                    continue
                audio = music.File(filename=resolved, fileobj=source)
            if audio is None:
                skipped(Path(track.path), "unrecognized MP3")
                continue
            artist, album, year = music.get_audio_file_info(audio)
            row = json.dumps(
                {"artist": artist, "album": album, "year": year, "path": path},
                allow_nan=False,
            )
        except OSError:
            skipped(Path(track.path), "unreadable track")
        except (MutagenError, IndexError, TypeError, ValueError, OverflowError):
            skipped(Path(track.path), "invalid MP3 metadata")
        else:
            yield row


def publish_catalog(catalog, skipped):
    root = Path(os.path.realpath(music.MUSIC_DIR))
    deadline = time.monotonic() + MAX_SECONDS
    with TemporaryDirectory(prefix=STAGING_PREFIX, dir=catalog.parent) as directory:
        staging = Path(directory) / "albums.json"
        count = 0
        size = len('{"albums":[]}\n')
        with staging.open("w", encoding="utf-8", newline="\n") as output:
            output.write('{"albums":[')
            for row in scan_catalog(root, deadline, skipped):
                size += len(row) + bool(count)
                if size > MAX_CATALOG_BYTES:
                    raise CatalogError("Catalog size limit reached. Check library size and tags.")
                if count:
                    output.write(",")
                output.write(row)
                count += 1
            output.write("]}\n")
            output.flush()
            mode = stat.S_IMODE(catalog.stat().st_mode) & 0o666 if catalog.exists() else 0o640
            os.fchmod(output.fileno(), mode)
            os.fsync(output.fileno())
        if time.monotonic() >= deadline:
            raise CatalogError("Build time limit reached. Check storage health.")
        os.replace(staging, catalog)
    return count


@music_bp.cli.command("rebuild-catalog")
def rebuild_catalog():
    """Publish a fresh search catalog using local filesystem authority."""
    import fcntl

    skipped_count = 0

    def skipped(track, reason):
        nonlocal skipped_count
        skipped_count += 1
        if skipped_count <= MAX_DIAGNOSTICS:
            relative = track.relative_to(Path(os.path.realpath(music.MUSIC_DIR))).as_posix()
            reference = hashlib.sha256(os.fsencode(relative)).hexdigest()[:16]
            click.echo(f"Skipped track {reference}: {reason}", err=True)

    try:
        try:
            catalog = catalog_file()
        except ValueError as error:
            raise CatalogError(str(error)) from None
        catalog.parent.mkdir(parents=True, exist_ok=True)
        directory_fd = os.open(catalog.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            try:
                fcntl.flock(directory_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                if error.errno in (errno.EAGAIN, errno.EACCES):
                    raise CatalogError("Catalog rebuild already running.") from None
                raise
            count = publish_catalog(catalog, skipped)
        finally:
            os.close(directory_fd)
    except CatalogError as error:
        raise click.ClickException(str(error)) from None
    except OSError as error:
        code = errno.errorcode.get(error.errno, "UNKNOWN")
        raise click.ClickException(
            f"Catalog rebuild failed ({code}). Check the music root and catalog storage."
        ) from None
    click.echo(f"Published {count} albums. Skipped {skipped_count} problem tracks.")
