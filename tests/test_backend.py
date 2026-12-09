import io
import os
import shutil
from unittest.mock import Mock
from urllib.parse import quote

import pytest
from PIL import Image
from requests import Timeout

from generate_fixtures import (
    EMBEDDED_ALBUM,
    FALLBACK_ALBUM,
    FOLDER_ALBUM,
    FOLDER_TRACKS,
    UPPERCASE_ALBUM,
)

CATALOG_URL = "/static/json/albums.json"
DEFAULT_ART = "/static/album-art/default_album_art.jpg"
FAVICON_LINK = b'<link rel="icon" href="/static/icons/favicon.ico" type="image/x-icon">'


def album_response(client, path):
    return client.get("/music/album/", query_string={"path": path})


def test_clean_bootstrap(backend, tmp_path):
    assert backend.get("/").status_code == 200
    search = backend.get("/music/search")
    assert search.status_code == 200
    assert b"/static/js/album-browser.js" in search.data
    assert backend.get(CATALOG_URL).status_code == 404
    assert backend.get(DEFAULT_ART).status_code == 200
    assert not (tmp_path / "generated").exists()

    assert backend.get("/music/album_list").status_code == 200
    assert backend.get(CATALOG_URL).json == {"albums": []}


@pytest.mark.parametrize(
    "page",
    ["/", "/music/play/", "/music/search", "/report", "/whereisluke", "/static/autoindex/header.html"],
)
def test_page_links_to_existing_favicon(backend, page):
    response = backend.get(page)
    assert response.status_code == 200
    assert response.data.count(FAVICON_LINK) == 1
    assert backend.get("/static/icons/favicon.ico").status_code == 200


def test_catalog_rebuild_replaces_stale_entries(backend, library):
    assert backend.get("/music/album_list").status_code == 200
    response = backend.get(CATALOG_URL)
    assert response.status_code == 200
    entries = response.json["albums"]
    by_path = {entry["path"]: entry for entry in entries}
    assert len(entries) == len(by_path)
    assert {FOLDER_ALBUM, EMBEDDED_ALBUM, FALLBACK_ALBUM} <= by_path.keys()
    assert by_path[FOLDER_ALBUM] == {
        "path": FOLDER_ALBUM,
        "artist": "Fixture ensemble",
        "album": FOLDER_ALBUM,
        "year": 2000,
    }
    assert by_path[EMBEDDED_ALBUM] == {
        "path": EMBEDDED_ALBUM,
        "artist": "Fixture soloist",
        "album": "Embedded tones",
        "year": 2000,
    }
    assert "Pending" not in by_path

    shutil.rmtree(library / "media/music/complete" / FOLDER_ALBUM)
    assert backend.get("/music/album_list").status_code == 200
    assert {entry["path"]: entry for entry in backend.get(CATALOG_URL).json["albums"]} == {
        path: entry for path, entry in by_path.items() if path != FOLDER_ALBUM
    }


@pytest.mark.parametrize("page", ["/", "/static/js/add-navbar.js"])
def test_homepage_media_directory_links(backend, page):
    response = backend.get(page)
    assert response.status_code == 200
    for directory in ("movies", "tv", "music/complete", "sheets"):
        assert f'href="/media/{directory}/"'.encode() in response.data
        assert f'href="/media/{directory}"'.encode() not in response.data


def test_homepage_orders_recent_complete_albums(backend, library):
    response = backend.get("/")
    assert response.status_code == 200
    links = [
        f"/music/play/?path={quote(name)}".encode()
        for name in (UPPERCASE_ALBUM, FALLBACK_ALBUM, EMBEDDED_ALBUM, FOLDER_ALBUM)
    ]
    positions = [response.data.index(link + b'"') for link in links]
    assert positions == sorted(positions)
    assert b"Pending" not in response.data


@pytest.mark.parametrize(
    ("path", "tracks", "artist", "album", "art_size", "dominant_channel"),
    [
        (FOLDER_ALBUM, sorted(FOLDER_TRACKS), "Fixture ensemble", FOLDER_ALBUM, (400, 400), 0),
        (EMBEDDED_ALBUM, ["Écho.mp3"], "Fixture soloist", "Embedded tones", (16, 10), 2),
        (FALLBACK_ALBUM, ["01 Tone.mp3"], "Fixture soloist", FALLBACK_ALBUM, None, None),
        (UPPERCASE_ALBUM, ["01 TONE.MP3"], "Fixture soloist", UPPERCASE_ALBUM, None, None),
    ],
)
def test_album_details_and_artwork(
    backend, library, path, tracks, artist, album, art_size, dominant_channel
):
    response = album_response(backend, path)
    assert response.status_code == 200
    details = response.json
    assert details["musicFiles"] == tracks
    assert details["albumInfo"] == {"artist": artist, "album": album}
    assert set(details["trackDurations"]) == set(tracks)
    assert all(0.25 < duration < 0.45 for duration in details["trackDurations"].values())

    art_url = details["albumArt"]
    artwork = backend.get(art_url)
    assert artwork.status_code == 200
    assert artwork.mimetype == "image/jpeg"
    if art_size is None:
        assert art_url == DEFAULT_ART
        return

    assert art_url.startswith("/static/album-art/")
    assert art_url != DEFAULT_ART
    with Image.open(io.BytesIO(artwork.data)) as image:
        pixel = image.getpixel((0, 0))
        assert image.size == art_size
        assert pixel[dominant_channel] > 200
        assert sum(pixel) - pixel[dominant_channel] < 30
    warm = album_response(backend, path)
    assert warm.json == details
    assert backend.get(art_url).data == artwork.data
    assert len(list((library / "generated/art").iterdir())) == 1


def test_album_details_prefers_first_lowercase_track_metadata(backend, library, monkeypatch):
    music_dir = library / "media/music/complete"
    album_dir = music_dir / EMBEDDED_ALBUM
    directory_order = ["01 TONE.MP3", "Écho.mp3", "02 Tone.mp3"]
    shutil.copyfile(
        music_dir / UPPERCASE_ALBUM / directory_order[0], album_dir / directory_order[0]
    )
    shutil.copyfile(
        music_dir / FALLBACK_ALBUM / "01 Tone.mp3", album_dir / directory_order[2]
    )

    original_listdir = os.listdir
    album_path = str(album_dir.resolve())

    def listdir(path="."):
        if path in (album_path, os.fsencode(album_path)):
            if isinstance(path, bytes):
                return [os.fsencode(name) for name in directory_order]
            return directory_order.copy()
        return original_listdir(path)

    monkeypatch.setattr(os, "listdir", listdir)
    response = album_response(backend, EMBEDDED_ALBUM)
    assert response.status_code == 200
    assert response.json["musicFiles"] == sorted(directory_order)
    assert response.json["albumInfo"] == {
        "artist": "Fixture soloist",
        "album": "Embedded tones",
    }
    artwork = backend.get(response.json["albumArt"])
    assert artwork.status_code == 200
    assert artwork.mimetype == "image/jpeg"
    with Image.open(io.BytesIO(artwork.data)) as image:
        assert image.size == (16, 10)


@pytest.mark.parametrize("directory_name", ["00.mp3", "00.MP3"])
def test_album_details_ignores_mp3_directories(backend, library, directory_name):
    album_dir = library / "media/music/complete" / FALLBACK_ALBUM
    (album_dir / directory_name).mkdir()

    response = album_response(backend, FALLBACK_ALBUM)
    assert response.status_code == 200
    assert response.json["musicFiles"] == ["01 Tone.mp3"]
    assert set(response.json["trackDurations"]) == {"01 Tone.mp3"}


def test_album_details_skips_malformed_case_variant_track(backend, library):
    album_dir = library / "media/music/complete" / FALLBACK_ALBUM
    (album_dir / "00 Broken.Mp3").write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00")

    response = album_response(backend, FALLBACK_ALBUM)
    assert response.status_code == 200
    assert response.json["musicFiles"] == ["01 Tone.mp3"]
    assert set(response.json["trackDurations"]) == {"01 Tone.mp3"}
    assert response.json["albumInfo"] == {
        "artist": "Fixture soloist",
        "album": FALLBACK_ALBUM,
    }
    assert response.json["albumArt"] == DEFAULT_ART


@pytest.mark.parametrize("filename", ["00 External.MP3", "00 External.mp3"])
def test_album_details_does_not_open_tracks_outside_library(
    backend, library, monkeypatch, filename
):
    from flask_app.api import music

    music_dir = library / "media/music/complete"
    album_dir = music_dir / FALLBACK_ALBUM
    outside_track = library / "outside.mp3"
    shutil.copyfile(music_dir / EMBEDDED_ALBUM / "Écho.mp3", outside_track)
    (album_dir / filename).symlink_to(outside_track)
    read_audio = Mock(wraps=music.File)
    monkeypatch.setattr(music, "File", read_audio)

    response = album_response(backend, FALLBACK_ALBUM)
    assert response.status_code == 200
    assert response.json["musicFiles"] == ["01 Tone.mp3"]
    assert set(response.json["trackDurations"]) == {"01 Tone.mp3"}
    assert response.json["albumInfo"]["album"] == FALLBACK_ALBUM
    assert response.json["albumArt"] == DEFAULT_ART
    read_audio.assert_called_once_with(str(album_dir.resolve() / "01 Tone.mp3"))


@pytest.mark.parametrize("path", ["../downloading/Pending", "/outside-fixture", "bad\0path"])
def test_invalid_album_paths(backend, library, path):
    response = album_response(backend, path)
    assert response.status_code == 400
    assert isinstance(response.json["error"], str)


def test_missing_album_returns_not_found(backend, library):
    response = album_response(backend, "Absent")
    assert response.status_code == 404
    assert response.json == {"error": "Album not found"}


def test_album_details_returns_not_found_when_no_tracks_survive_filtering(backend, library):
    album_dir = library / "media/music/complete" / UPPERCASE_ALBUM
    (album_dir / "01 TONE.MP3").write_bytes(b"not audio")

    response = album_response(backend, UPPERCASE_ALBUM)
    assert response.status_code == 404
    assert response.json == {"error": "No playable tracks found"}


@pytest.mark.parametrize("extension", [".mp3", ".MP3", ".Mp3"])
def test_catalog_selects_mp3_regardless_of_extension_case(backend, library, extension):
    track = library / "media/music/complete" / UPPERCASE_ALBUM / "01 TONE.MP3"
    if track.suffix != extension:
        track.rename(track.with_suffix(extension))

    assert backend.get("/music/album_list").status_code == 200
    response = backend.get(CATALOG_URL)
    assert response.status_code == 200
    assert {entry["path"] for entry in response.json["albums"]} == {
        FOLDER_ALBUM, EMBEDDED_ALBUM, FALLBACK_ALBUM, UPPERCASE_ALBUM
    }


def test_catalog_preserves_lowercase_metadata_source(tmp_path, monkeypatch):
    from flask_app.api import music

    names = ["01 Upper.MP3", "02 Lower.mp3", "03 Lower.mp3"]
    for name in names:
        (tmp_path / name).touch()
    monkeypatch.setattr(os, "listdir", lambda directory: names)

    assert music.get_first_audio_file(tmp_path) == str(tmp_path / "02 Lower.mp3")


@pytest.mark.parametrize(
    ("removed_logs", "title", "address"),
    [
        ((), "Current", "192.0.2.2"),
        (("access.log",), "Rotated", "192.0.2.4"),
        (("access.log", "access.log.1"), "Archive 2", "192.0.2.5"),
    ],
)
def test_selects_latest_matching_log(backend, library, monkeypatch, removed_logs, title, address):
    for name in removed_logs:
        (library / "logs" / name).unlink()

    location = Mock(status_code=200)
    location.json.return_value = {"loc": "51.5,-0.1", "city": "Fixture City", "country": "GB"}
    lookup = Mock(return_value=location)
    monkeypatch.setattr("requests.get", lookup)
    response = backend.get("/whereisluke")
    assert response.status_code == 200
    assert f"Buzzcocks {title}.mp4".encode() in response.data
    assert b"Fixture City" in response.data
    assert response.data.count(FAVICON_LINK) == 1
    lookup.assert_called_once_with(f"https://ipinfo.io/{address}/geo", timeout=2)


@pytest.mark.parametrize("failure", ["timeout", "http", "malformed"])
def test_location_service_failure_renders_fallback(backend, library, monkeypatch, failure):
    lookup = Mock()
    if failure == "timeout":
        lookup.side_effect = Timeout("synthetic timeout")
    elif failure == "http":
        lookup.return_value.status_code = 503
        lookup.return_value.json.return_value = {
            "loc": "51.5,-0.1",
            "city": "Fixture City",
            "country": "GB",
        }
    else:
        lookup.return_value.status_code = 200
        lookup.return_value.json.return_value = {"loc": "invalid"}
    monkeypatch.setattr("requests.get", lookup)
    response = backend.get("/whereisluke")
    assert response.status_code == 200
    assert b"Luke is lost" in response.data
    lookup.assert_called_once_with("https://ipinfo.io/192.0.2.2/geo", timeout=2)


def test_missing_logs_do_not_call_location_service(backend, monkeypatch):
    lookup = Mock()
    monkeypatch.setattr("requests.get", lookup)
    response = backend.get("/whereisluke")
    assert response.status_code == 200
    assert b"Luke is lost" in response.data
    lookup.assert_not_called()


@pytest.mark.parametrize("path", [FOLDER_ALBUM, EMBEDDED_ALBUM, UPPERCASE_ALBUM])
def test_open_music_directory_uses_existing_player(backend, library, path):
    response = backend.get("/music/open/", query_string={"path": path})
    assert response.status_code == 302
    assert response.location.startswith("/music/play/?")
    assert not (library / "generated").exists()

    player = backend.get(response.location)
    assert player.status_code == 200
    directory_url = f"/media/music/complete/{quote(path)}/"
    assert f'href="{directory_url}">Browse directory</a>'.encode() in player.data
    assert album_response(backend, path).json["musicFiles"]


@pytest.mark.parametrize("path", [".", "Collection", "Missing & empty"])
def test_open_music_directory_falls_back_to_direct_listing(backend, library, path):
    response = backend.get("/music/open/", query_string={"path": path})
    assert response.status_code == 302
    suffix = "" if path == "." else quote(path) + "/"
    assert response.location == f"/media/music/complete/{suffix}"


def test_open_music_directory_ignores_nonplayable_entries(backend, library):
    album = library / "media/music/complete" / "Other media"
    album.mkdir()
    (album / "Directory.MP3").mkdir()
    (album / "Corrupt.Mp3").write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00")
    (album / "Unsupported.wav").touch()
    outside_track = library / "outside.mp3"
    shutil.copyfile(album.parent / FALLBACK_ALBUM / "01 Tone.mp3", outside_track)
    (album / "Outside.mp3").symlink_to(outside_track)

    response = backend.get("/music/open/", query_string={"path": album.name})
    assert response.status_code == 302
    assert response.location == "/media/music/complete/Other%20media/"


@pytest.mark.parametrize("path", ["", "../movies", "Collection/../Plain", "/tmp", "a\\b"])
def test_open_music_directory_rejects_invalid_paths(backend, path):
    response = backend.get("/music/open/", query_string={"path": path})
    assert response.status_code == 400
