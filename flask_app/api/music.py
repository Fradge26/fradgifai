import hashlib
import io
import logging
import os
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from flask import (
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from mutagen import File, MutagenError
from mutagen.id3 import APIC
from PIL import Image

from ..paths import (
    ALBUM_ART_DIR,
    ALBUM_ART_DIR_URL,
    MUSIC_DIR,
    MUSIC_DIR_REL,
    symlink_free,
    unlinked_regular_file,
)
from . import music_bp


@music_bp.route("/favicon.ico")
def favicon():
    return send_from_directory("static/icons", "favicon.ico", type="image/svg+xml")


@music_bp.route("/search")
def browse():
    return render_template("search.html")


@music_bp.route("/play/")
def play():
    path = request.args.get("path", "")
    return render_template("play.html", directory_url=music_directory_url(path))


def music_directory_url(path):
    root_url = f"/{MUSIC_DIR_REL.as_posix()}/"
    if path == ".":
        return root_url
    if (
        any(part in {"", ".", ".."} for part in path.split("/"))
        or "\\" in path
        or any(ord(char) < 32 or ord(char) == 127 for char in path)
    ):
        return None
    return root_url + quote(path) + "/"


@music_bp.get("/open/")
def open_directory():
    paths = request.args.getlist("path")
    if len(paths) != 1 or (directory_url := music_directory_url(paths[0])) is None:
        abort(400)

    path = paths[0]
    try:
        album_path = resolve_music_subpath(path)
        tracks, _ = discover_tracks(album_path, list_music_files(album_path))
    except OSError, ValueError, MutagenError:
        return redirect(directory_url)

    if tracks:
        return redirect(url_for(".play", path=path))
    return redirect(directory_url)


@music_bp.route("/album/", methods=["GET"])
def get_album():
    folder_path = request.args.get("path", default="", type=str)
    try:
        album_path = resolve_music_subpath(folder_path)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    try:
        try:
            track_candidates = list_music_files(album_path)
        except FileNotFoundError, NotADirectoryError:
            return jsonify({"error": "Album not found"}), 404
        track_durations, audio_file = discover_tracks(album_path, track_candidates)
        if not track_durations:
            return jsonify({"error": "No playable tracks found"}), 404
        album_art = get_album_art_path(album_path, audio_file)
        artist, album, year = get_audio_file_info(audio_file)
        album_info = {"artist": artist, "album": album}
        out_dict = {
            "musicFiles": sorted(track_durations),
            "trackDurations": track_durations,
            "albumArt": album_art,
            "albumInfo": album_info,
        }
        return jsonify(out_dict)

    except OSError, ValueError, MutagenError, IndexError, Image.DecompressionBombError:
        logging.getLogger(__name__).warning("Album details unavailable")
        return jsonify(error="Could not load album details"), 500


def discover_tracks(album_path, track_candidates):
    audio_file = None
    track_durations = {}
    metadata_track = None
    for filename in track_candidates:
        track_path = Path(album_path) / filename
        if not unlinked_regular_file(track_path):
            continue
        lowercase_extension = filename.endswith(".mp3")
        try:
            audio = File(str(track_path))
        except OSError, MutagenError:
            if lowercase_extension:
                raise
            continue
        if audio is None and not lowercase_extension:
            continue
        duration = getattr(getattr(audio, "info", None), "length", 0) or 0
        track_durations[filename] = round(duration, 3)
        if metadata_track is None or (
            lowercase_extension and not metadata_track.endswith(".mp3")
        ):
            metadata_track = filename
            audio_file = audio

    return track_durations, audio_file


def resolve_music_subpath(folder_path):
    if music_directory_url(folder_path or ".") is None:
        raise ValueError("Invalid album path")
    candidate = MUSIC_DIR / folder_path
    if not candidate.is_relative_to(MUSIC_DIR) or not symlink_free(candidate):
        raise ValueError("Invalid album path")
    return str(candidate)


@music_bp.get("/album_list")
def get_album_list():
    return jsonify(error="Rebuild retired. Use the rebuild-search Flask command."), 410


def list_music_files(folder):
    filenames = os.listdir(folder.encode("utf-8"))
    out_files = [
        f.decode("utf-8").encode("utf-8", "surrogatepass").decode("utf-8")
        for f in filenames
    ]
    out_files = [f for f in out_files if f.lower().endswith(".mp3")]
    return out_files


def get_album_art_path(album_path, audio):
    hash_object = hashlib.sha256(album_path.encode("utf-8"))
    short_hash = hash_object.hexdigest()[:12]
    album_art_filename = short_hash + ".jpg"
    cached = ALBUM_ART_DIR / album_art_filename
    artwork_url = f"{ALBUM_ART_DIR_URL}/{album_art_filename}"
    default_url = f"{ALBUM_ART_DIR_URL}/default_album_art.jpg"

    if not symlink_free(cached):
        return default_url
    if cached.is_file():
        return artwork_url

    for cover in Path(album_path).iterdir():
        if cover.suffix.lower() == ".jpg" and unlinked_regular_file(cover):
            with Image.open(cover) as image:
                publish_artwork(cached, image.resize((400, 400)))
            return artwork_url

    for tag in audio.values() if audio is not None else ():
        if isinstance(tag, APIC):
            with Image.open(io.BytesIO(tag.data)) as image:
                publish_artwork(cached, image)
            return artwork_url

    return default_url


def publish_artwork(path, image):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{uuid4().hex}.tmp")
    output = temporary.open("xb")
    try:
        with output:
            image.convert("RGB").save(output, "JPEG")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def get_audio_file_info(audio):
    if audio is not None:
        # Extract artist and album, handle various file types by inspecting the tag names
        if "TPE2" in audio:  # For MP3 ID3 tags
            artist = audio["TPE2"][0]
        elif "TPE1" in audio:  # For MP3 ID3 tags
            artist = audio["TPE1"][0]
        elif "artist" in audio:
            artist = audio["artist"][0]
        else:
            artist = "Unknown Artist"

        if "TALB" in audio:  # For MP3 ID3 tags
            album = audio["TALB"][0]
        elif "album" in audio:
            album = audio["album"][0]
        else:
            album = "Unknown Album"
        if "TDRC" in audio:
            year = audio.get("TDRC")[0].year
        elif "year" in audio:
            year = audio.get("year")[0]
        elif "date" in audio:
            year = audio.get("date")[0]
        else:
            year = ""

    else:
        artist = "Unknown Artist"
        album = "Unknown Album"
        year = ""
    return upper_first_word(artist), upper_first_word(album), year


def upper_first_word(word):
    return f"{word[0].upper()}{word[1:]}"
