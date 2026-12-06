import io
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


class KnownAlbumDefect(AssertionError):
    """Limit strict xfails to the observed issue #7 behavior."""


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


@pytest.mark.parametrize("path", ["../downloading/Pending", "/outside-fixture", "bad\0path"])
def test_invalid_album_paths(backend, library, path):
    response = album_response(backend, path)
    assert response.status_code == 400
    assert isinstance(response.json["error"], str)


@pytest.mark.xfail(strict=True, raises=KnownAlbumDefect, reason="#7: missing albums return 500")
def test_missing_album_returns_client_error(backend, library):
    response = album_response(backend, "Absent")
    if response.status_code == 500 and "No such file or directory" in response.json["error"]:
        raise KnownAlbumDefect("Missing album treated as server error")
    assert response.status_code == 404


@pytest.mark.xfail(strict=True, raises=KnownAlbumDefect, reason="#7: uppercase MP3s are skipped")
def test_catalog_selects_uppercase_mp3(backend, library):
    assert backend.get("/music/album_list").status_code == 200
    entries = backend.get(CATALOG_URL).json["albums"]
    paths = {entry["path"] for entry in entries}
    assert FOLDER_ALBUM in paths
    if paths == {FOLDER_ALBUM, EMBEDDED_ALBUM, FALLBACK_ALBUM}:
        raise KnownAlbumDefect("Album containing only an uppercase extension omitted")
    assert UPPERCASE_ALBUM in paths


@pytest.mark.xfail(
    strict=True,
    raises=KnownAlbumDefect,
    reason="#7: album details return 500 for uppercase-only MP3 albums",
)
def test_album_details_selects_uppercase_mp3(backend, library):
    response = album_response(backend, UPPERCASE_ALBUM)
    # The lowercase-only metadata lookup exhausts the iterator (StopIteration).
    if response.status_code == 500 and response.json == {"error": ""}:
        raise KnownAlbumDefect("No lowercase MP3 found for the album metadata lookup")
    assert response.status_code == 200
    assert response.json["musicFiles"] == ["01 TONE.MP3"]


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
