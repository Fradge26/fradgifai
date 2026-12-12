import io
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock
from urllib.parse import quote

import pytest
from PIL import Image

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


def rebuild_catalog(backend):
    result = backend.application.test_cli_runner().invoke(args=["rebuild-search"])
    assert result.exit_code == 0, result.output


def test_clean_bootstrap(backend, tmp_path):
    assert backend.get("/").status_code == 200
    search = backend.get("/music/search")
    assert search.status_code == 200
    assert b"/static/js/album-browser.js" in search.data
    assert backend.get(CATALOG_URL).status_code == 404
    assert backend.get(DEFAULT_ART).status_code == 200
    assert not (tmp_path / "generated").exists()

    assert backend.get("/music/album_list").status_code == 410
    (tmp_path / "media").mkdir()
    rebuild_catalog(backend)
    assert backend.get(CATALOG_URL).json == {"albums": []}


def test_homepage_latest_media_starts_collapsed_and_keeps_links(backend, tmp_path):
    folders = (
        ("movies/Older", "film.mp4", 1700000000),
        ("movies/New & recent", "film.mp4", 1700000001),
        ("music/complete/Café #1", "track.mp3", 1700000000),
    )
    for folder, filename, timestamp in folders:
        directory = tmp_path / "media" / folder
        directory.mkdir(parents=True)
        (directory / filename).touch()
        os.utime(directory, (timestamp, timestamp))

    response = backend.get("/")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert page.count("<details open>") == 1
    assert page.count("<details data-latest-url=") == 4
    assert page.index("<summary>Media Libraries</summary>") < page.index(
        "<summary>Latest Movies</summary>"
    )
    libraries = page.split("<details open>", 1)[1].split("</details>", 1)[0]
    for link in (
        "/media/movies/",
        "/media/tv/",
        "/media/sheets/",
    ):
        assert f'href="{link}"' in libraries
    assert 'href="/search"' not in libraries
    assert 'href="/media/music/complete/">Music</a>' in libraries
    assert "/search?type=albums" not in libraries
    assert "<summary>Latest Movies</summary>" in page
    assert "<summary>Latest Music</summary>" in page
    assert "<summary>Latest TV</summary>" in page
    assert "<summary>Latest Sheets</summary>" in page
    assert "New &amp; recent" not in page
    assert backend.get("/latest-media/movies").json == [
        {"text": "New & recent", "href": "/media/movies/New%20%26%20recent/"},
        {"text": "Older", "href": "/media/movies/Older/"},
    ]
    assert backend.get("/latest-media/music").json == [
        {"text": "Café #1", "href": "/music/play/?path=Caf%C3%A9%20%231"}
    ]
    assert backend.get("/latest-media/tv").json == []
    assert "/static/css/latest-media.css" in page
    assert backend.get("/static/css/latest-media.css").mimetype == "text/css"


def test_latest_music_ranks_nested_folders_by_directory_time(backend, tmp_path):
    music = tmp_path / "media" / "music" / "complete"
    folders = [music / f"Album {index:02d}" for index in range(12)]
    folders.append(folders[0] / "Nested album")
    for index, folder in enumerate(folders):
        folder.mkdir(parents=True)
        for filename in ("01 Track.mp3", "02 Track.MP3"):
            track = folder / filename
            track.touch()
            newer_track_time = 1700001000 - index
            os.utime(track, (newer_track_time, newer_track_time))
    for index, folder in enumerate(folders):
        folder_time = 1700000000 + index
        os.utime(folder, (folder_time, folder_time))

    response = backend.get("/latest-media/music")
    assert response.status_code == 200
    assert [entry["text"] for entry in response.json] == [
        folder.name for folder in reversed(folders[-10:])
    ]


def test_latest_media_scans_on_demand_and_expires_after_completion(
    backend, monkeypatch
):
    from flask_app.home import home_route

    now = 0

    def scan(library, extensions):
        nonlocal now
        now += 10
        return []

    scanner = Mock(side_effect=scan)
    monkeypatch.setattr(home_route, "get_latest", scanner)
    monkeypatch.setattr(home_route, "monotonic", lambda: now)
    assert backend.get("/").status_code == 200
    assert backend.get("/latest-media/unknown").status_code == 404
    scanner.assert_not_called()

    response = backend.get("/latest-media/movies")
    assert response.json == []
    assert response.cache_control.private
    assert response.cache_control.no_store
    scanner.assert_called_once_with("movies", home_route.VIDEO_EXTENSIONS)
    now = 69
    assert backend.get("/latest-media/movies").json == []
    assert scanner.call_count == 1
    now = 70
    assert backend.get("/latest-media/movies").json == []
    assert scanner.call_count == 2


def test_latest_media_retries_failed_scan(backend, monkeypatch):
    from flask_app.home import home_route

    scanner = Mock(side_effect=[PermissionError("internal path"), []])
    monkeypatch.setattr(home_route, "get_latest", scanner)
    failure = backend.get("/latest-media/sheets")
    assert failure.status_code == 503
    assert failure.json == {"error": "Could not load latest media"}
    assert backend.get("/latest-media/sheets").json == []
    assert scanner.call_count == 2


def test_latest_media_cache_respects_media_root(backend, tmp_path, monkeypatch):
    from flask_app.home import home_route

    folder = tmp_path / "media" / "movies" / "First session"
    folder.mkdir(parents=True)
    (folder / "film.mp4").touch()
    assert backend.get("/latest-media/movies").json == [
        {"text": "First session", "href": "/media/movies/First%20session/"}
    ]
    monkeypatch.setattr(home_route, "MEDIA_DIR", tmp_path / "isolated")
    assert backend.get("/latest-media/movies").json == []


def test_latest_media_coalesces_concurrent_requests(backend, monkeypatch):
    from flask_app.home import home_route

    scanning = Event()
    second_request = Event()
    release = Event()

    def scan(library, extensions):
        scanning.set()
        assert release.wait(5)
        return []

    def request_latest(started=None):
        with backend.application.test_client() as client:
            if started:
                started.set()
            return client.get("/latest-media/movies")

    scanner = Mock(side_effect=scan)
    monkeypatch.setattr(home_route, "get_latest", scanner)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(request_latest)
        try:
            assert scanning.wait(5)
            second = executor.submit(request_latest, second_request)
            assert second_request.wait(5)
            with pytest.raises(TimeoutError):
                second.result(timeout=0.1)
            assert scanner.call_count == 1
        finally:
            release.set()
        assert first.result().json == second.result().json == []
    assert scanner.call_count == 1


@pytest.mark.parametrize(
    "page",
    ["/", "/music/play/", "/music/search", "/static/autoindex/header.html"],
)
def test_page_links_to_existing_favicon(backend, page):
    response = backend.get(page)
    assert response.status_code == 200
    assert response.data.count(FAVICON_LINK) == 1
    assert backend.get("/static/icons/favicon.ico").status_code == 200


@pytest.mark.parametrize(
    "url",
    [
        "/whereisluke",
        "/report",
        "/static/js/luke-map.js",
        "/static/js/leaflet.js",
        "/static/css/leaflet.css",
        "/static/css/images/marker-icon.png",
        "/static/css/images/layers.png",
    ],
)
def test_retired_feature_urls_return_404(backend, url):
    assert backend.get(url).status_code == 404


def test_shared_navigation_omits_retired_features(backend):
    navbar_url = "/static/js/add-navbar.js"
    navbar = backend.get(navbar_url)
    assert navbar.status_code == 200
    assert b"/static/css/navbar.css" in navbar.data
    assert backend.get("/static/css/navbar.css").mimetype == "text/css"
    for url in (
        "/",
        "/media/movies/",
        "/media/tv/",
        "/media/sheets/",
    ):
        assert f'href="{url}"'.encode() in navbar.data
    icon = b"/static/icons/search_material_symbols_outlined_24.svg"
    assert navbar.data.index(b'href="/media/sheets/"') < navbar.data.index(icon)
    assert navbar.data.count(icon) == 1
    assert b'action="/search" hidden' in navbar.data
    assert b'href="/search"' not in navbar.data
    assert b'href="/media/music/complete/">Music</a>' in navbar.data
    assert b"/search?type=albums" not in navbar.data
    assert backend.get(icon.decode()).mimetype == "image/svg+xml"
    assert b"navbar-burger" in navbar.data
    retired_urls = (b"/whereisluke", b"/report")
    for retired in retired_urls:
        assert retired not in navbar.data

    for url in ("/", "/music/search", "/music/play/", "/static/autoindex/header.html"):
        page = backend.get(url)
        assert page.status_code == 200
        assert navbar_url.encode() in page.data
        assert b"/static/js/custom-navbar.js" in page.data
        for retired in retired_urls:
            assert retired not in page.data


def test_music_player_places_cast_inside_more_options(backend):
    player = backend.get("/music/play/")
    assert player.status_code == 200
    page = player.get_data(as_text=True)
    icon = "/static/icons/more_vert_40dp_007BFF_FILL0_wght700_GRAD0_opsz40.svg"
    assert icon in page
    assert backend.get(icon).mimetype == "image/svg+xml"
    assert page.count("<google-cast-launcher>") == 1
    assert page.index('aria-label="Previous Track"') < page.index(
        'aria-label="Play / Pause"'
    )
    assert page.index('aria-label="Play / Pause"') < page.index(
        'aria-label="Next Track"'
    )
    assert page.index('aria-label="Next Track"') < page.index(
        'aria-label="More options"'
    )
    assert 'aria-expanded="false" aria-controls="player-options-panel"' in page
    panel = page.split('<div id="player-options-panel" hidden>', 1)[1]
    assert (
        "<google-cast-launcher></google-cast-launcher>" in panel.split("</div>", 1)[0]
    )
    assert 'class="player-option-action" id="cast-button"' in panel
    warning_icon = (
        "/static/icons/cast_warning_40dp_666666_FILL0_wght700_GRAD0_opsz40.svg"
    )
    assert warning_icon in panel
    assert backend.get(warning_icon).mimetype == "image/svg+xml"
    assert 'role="img" aria-label="Cast unavailable"' in panel
    assert 'class="player-option-action cast-unavailable"' in panel
    for label in (
        "Previous track",
        "Play",
        "Next track",
        "More options",
        "Cast to device",
        "Cast unavailable",
    ):
        assert f'data-tooltip="{label}"' in page


def test_tooltip_toggle_defaults_off_inside_player_options(backend):
    page = backend.get("/music/play/").get_data(as_text=True)
    assert 'class="player-container" data-tooltips="off"' in page
    panel = page.split('<div id="player-options-panel" hidden>', 1)[1].split(
        'id="track-info"', 1
    )[0]
    assert 'id="player-tooltip-toggle"' in panel
    assert 'aria-label="Tooltips" aria-pressed="false"' in panel
    assert 'data-tooltip="Show tooltips"' in panel
    icon = "/static/icons/help_40dp_007BFF_FILL0_wght700_GRAD0_opsz40.svg"
    toggle = panel.split('id="player-tooltip-toggle"', 1)[1].split("</button>", 1)[0]
    assert f'src="{icon}" alt=""' in toggle
    assert backend.get(icon).mimetype == "image/svg+xml"


def test_album_zip_action_starts_disabled(backend):
    page = backend.get("/music/play/").get_data(as_text=True)
    panel = page.split('<div id="player-options-panel" hidden>', 1)[1]
    assert 'id="download-album-zip" disabled' in panel
    assert 'aria-label="Download album ZIP" data-tooltip="Download album ZIP"' in panel
    action = panel.split('data-tooltip="Download album ZIP"', 1)[1].split(
        "</button>", 1
    )[0]
    assert "Download album ZIP" not in action
    assert '</div>\n\n    <p id="album-zip-status" role="status"></p>' in page
    icon = "/static/icons/folder_zip_40dp_007BFF_FILL0_wght700_GRAD0_opsz40.svg"
    assert icon in panel
    assert backend.get(icon).mimetype == "image/svg+xml"
    for module in (
        "/static/js/album-zip.mjs",
        "/static/vendor/fflate/0.8.2/browser.mjs",
    ):
        assert backend.get(module).mimetype in {
            "text/javascript",
            "application/javascript",
        }


def test_browse_directory_link_is_in_player_options(backend):
    path = "Collection/Café & friends #+%"
    response = backend.get("/music/play/", query_string={"path": path})
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    panel = page.split('<div id="player-options-panel" hidden>', 1)[1].split(
        'id="track-info"', 1
    )[0]
    directory_url = f"/media/music/complete/{quote(path)}/"
    assert f'href="{directory_url}"' in panel
    assert page.count(f'href="{directory_url}"') == 1
    assert 'aria-label="Browse directory" data-tooltip="Browse directory"' in panel
    icon = "/static/icons/folder_open_40dp_007BFF_FILL0_wght700_GRAD0_opsz40.svg"
    assert icon in panel
    assert backend.get(icon).mimetype == "image/svg+xml"
    empty_player = backend.get("/music/play/")
    assert b'aria-label="Browse directory"' not in empty_player.data


def test_catalog_rebuild_replaces_stale_entries(backend, library):
    rebuild_catalog(backend)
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
    rebuild_catalog(backend)
    assert {
        entry["path"]: entry for entry in backend.get(CATALOG_URL).json["albums"]
    } == {path: entry for path, entry in by_path.items() if path != FOLDER_ALBUM}


def test_catalog_path_round_trips_to_player(backend, library):
    music_dir = library / "media/music/complete"
    path = """Collection/Écho "live" <mix> 'take' + & # %2F"""
    shutil.copytree(music_dir / FALLBACK_ALBUM, music_dir / path)

    rebuild_catalog(backend)
    entries = backend.get(CATALOG_URL).json["albums"]
    catalog_path = next(entry["path"] for entry in entries if entry["path"] == path)
    query_path = quote(catalog_path, safe="")

    player = backend.get(f"/music/play/?path={query_path}")
    assert player.status_code == 200
    directory_url = f"/media/music/complete/{quote(path)}/"
    assert f'href="{directory_url}"'.encode() in player.data
    assert b'aria-label="Browse directory"' in player.data
    assert backend.get(f"/music/album/?path={query_path}").json["musicFiles"] == [
        "01 Tone.mp3"
    ]


@pytest.mark.parametrize("page", ["/", "/static/js/add-navbar.js"])
def test_homepage_media_directory_links(backend, page):
    response = backend.get(page)
    assert response.status_code == 200
    for directory in ("movies", "tv", "music/complete", "sheets"):
        assert f'href="/media/{directory}/"'.encode() in response.data
        assert f'href="/media/{directory}"'.encode() not in response.data


def test_homepage_orders_recent_complete_albums(backend, library):
    response = backend.get("/latest-media/music")
    assert response.status_code == 200
    assert [entry["href"] for entry in response.json] == [
        f"/music/play/?path={quote(name)}"
        for name in (UPPERCASE_ALBUM, FALLBACK_ALBUM, EMBEDDED_ALBUM, FOLDER_ALBUM)
    ]
    assert b"Pending" not in response.data


@pytest.mark.parametrize(
    ("path", "tracks", "artist", "album", "art_size", "dominant_channel"),
    [
        (
            FOLDER_ALBUM,
            sorted(FOLDER_TRACKS),
            "Fixture ensemble",
            FOLDER_ALBUM,
            (400, 400),
            0,
        ),
        (
            EMBEDDED_ALBUM,
            ["Écho.mp3"],
            "Fixture soloist",
            "Embedded tones",
            (16, 10),
            2,
        ),
        (
            FALLBACK_ALBUM,
            ["01 Tone.mp3"],
            "Fixture soloist",
            FALLBACK_ALBUM,
            None,
            None,
        ),
        (
            UPPERCASE_ALBUM,
            ["01 TONE.MP3"],
            "Fixture soloist",
            UPPERCASE_ALBUM,
            None,
            None,
        ),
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
    assert all(
        0.25 < duration < 0.45 for duration in details["trackDurations"].values()
    )

    art_url = details["albumArt"]
    artwork = backend.get(art_url)
    assert artwork.status_code == 200
    assert artwork.cache_control.private and artwork.cache_control.no_store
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


def test_album_details_prefers_first_lowercase_track_metadata(
    backend, library, monkeypatch
):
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


@pytest.mark.parametrize(
    "path", ["../downloading/Pending", "/outside-fixture", "bad\0path"]
)
def test_invalid_album_paths(backend, library, path):
    response = album_response(backend, path)
    assert response.status_code == 400
    assert isinstance(response.json["error"], str)


def test_missing_album_returns_not_found(backend, library):
    response = album_response(backend, "Absent")
    assert response.status_code == 404
    assert response.json == {"error": "Album not found"}


def test_album_details_returns_not_found_when_no_tracks_survive_filtering(
    backend, library
):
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

    rebuild_catalog(backend)
    response = backend.get(CATALOG_URL)
    assert response.status_code == 200
    assert {entry["path"] for entry in response.json["albums"]} == {
        FOLDER_ALBUM,
        EMBEDDED_ALBUM,
        FALLBACK_ALBUM,
        UPPERCASE_ALBUM,
    }


@pytest.mark.parametrize("path", [FOLDER_ALBUM, EMBEDDED_ALBUM, UPPERCASE_ALBUM])
def test_open_music_directory_uses_existing_player(backend, library, path):
    response = backend.get("/music/open/", query_string={"path": path})
    assert response.status_code == 302
    assert response.location.startswith("/music/play/?")
    assert not (library / "generated").exists()

    player = backend.get(response.location)
    assert player.status_code == 200
    directory_url = f"/media/music/complete/{quote(path)}/"
    assert f'href="{directory_url}"'.encode() in player.data
    assert b'aria-label="Browse directory"' in player.data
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


@pytest.mark.parametrize(
    "path", ["", "../movies", "Collection/../Plain", "/tmp", "a\\b"]
)
def test_open_music_directory_rejects_invalid_paths(backend, path):
    response = backend.get("/music/open/", query_string={"path": path})
    assert response.status_code == 400


def test_latest_media_skips_linked_libraries_and_nonregular_files(backend, tmp_path):
    outside = tmp_path / "outside"
    (outside / "Private").mkdir(parents=True)
    (outside / "Private/clip.mp4").touch()

    media = tmp_path / "media"
    media.mkdir()
    (media / "movies").symlink_to(outside, target_is_directory=True)
    assert backend.get("/latest-media/movies").json == []

    tv = media / "tv"
    (tv / "Linked file").mkdir(parents=True)
    (tv / "Linked file/link.mp4").symlink_to(outside / "Private/clip.mp4")
    (tv / "Linked folder").symlink_to(outside, target_is_directory=True)
    (tv / "Regular").mkdir()
    (tv / "Regular/clip.mp4").touch()
    assert backend.get("/latest-media/tv").json == [
        {"text": "Regular", "href": "/media/tv/Regular/"}
    ]


def test_album_metadata_skips_internal_track_links_and_rejects_linked_directories(
    backend, library, monkeypatch
):
    from flask_app.api import music

    root = library / "media/music/complete"
    album = root / FALLBACK_ALBUM
    (album / "00 Alias.mp3").symlink_to(album / "01 Tone.mp3")
    (root / "Alias").symlink_to(album, target_is_directory=True)
    read_audio = Mock(wraps=music.File)
    monkeypatch.setattr(music, "File", read_audio)

    assert album_response(backend, "Alias").status_code == 400
    response = album_response(backend, FALLBACK_ALBUM)
    assert response.status_code == 200
    assert response.json["musicFiles"] == ["01 Tone.mp3"]
    read_audio.assert_called_once_with(str(album / "01 Tone.mp3"))

    # An ancestor of the album must also be checked, including the music root.
    moved = library / "linked-library"
    root.rename(moved)
    root.symlink_to(moved, target_is_directory=True)
    read_audio.reset_mock()
    assert album_response(backend, FALLBACK_ALBUM).status_code == 400
    read_audio.assert_not_called()


def test_artwork_skips_linked_source_and_refuses_dangling_cache_link(backend, library):
    from hashlib import sha256

    album = library / "media/music/complete" / FALLBACK_ALBUM
    outside = library / "private.jpg"
    Image.new("RGB", (1, 1)).save(outside)
    (album / "cover.jpg").symlink_to(outside)
    assert album_response(backend, FALLBACK_ALBUM).json["albumArt"] == DEFAULT_ART

    cache = library / "generated/art"
    cache.mkdir(parents=True)
    name = sha256(str(album).encode("utf-8")).hexdigest()[:12] + ".jpg"
    missing = library / "missing.jpg"
    (cache / name).symlink_to(missing)
    (album / "cover.jpg").unlink()
    shutil.copyfile(outside, album / "cover.jpg")
    assert album_response(backend, FALLBACK_ALBUM).json["albumArt"] == DEFAULT_ART
    assert backend.get(f"/static/album-art/{name}").status_code == 404
    assert (cache / name).is_symlink()
    assert not missing.exists()


def test_album_diagnostics_omit_request_and_library_details(
    backend, library, monkeypatch, caplog
):
    import logging

    from flask_app.api import music

    caplog.set_level(logging.DEBUG)
    assert album_response(backend, FALLBACK_ALBUM).status_code == 200
    monkeypatch.setattr(
        music, "File", Mock(side_effect=OSError("synthetic-private-storage-path"))
    )
    response = backend.get(
        "/music/album/",
        query_string={"path": FALLBACK_ALBUM, "q": "synthetic-search"},
        headers={"Referer": "https://example.test/synthetic-signed-url"},
        environ_overrides={
            "REMOTE_ADDR": "192.0.2.86",
            "HTTP_COOKIE": "synthetic-cookie",
        },
    )
    assert response.status_code == 500
    assert response.json == {"error": "Could not load album details"}
    assert "Album details unavailable" in caplog.text
    for value in (
        FALLBACK_ALBUM,
        "01 Tone.mp3",
        "synthetic-private-storage-path",
        "synthetic-search",
        "synthetic-signed-url",
        "synthetic-cookie",
        "192.0.2.86",
    ):
        assert value not in caplog.text


def test_retired_location_ignores_forwarded_address_and_makes_no_lookup(
    backend, monkeypatch
):
    import socket

    lookup = Mock(side_effect=AssertionError("Unexpected outbound lookup"))
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    response = backend.get("/whereisluke", headers={"X-Forwarded-For": "192.0.2.86"})
    assert response.status_code == 404
    lookup.assert_not_called()


def test_failed_artwork_write_leaves_no_partial_cache(backend, library, monkeypatch):
    def fail_after_write(image, output, *args, **kwargs):
        output.write(b"partial image")
        raise OSError("synthetic write failure")

    with monkeypatch.context() as patch:
        patch.setattr(Image.Image, "save", fail_after_write)
        assert album_response(backend, FOLDER_ALBUM).status_code == 500

    cache = library / "generated/art"
    assert list(cache.iterdir()) == []
    response = album_response(backend, FOLDER_ALBUM)
    assert response.status_code == 200
    assert backend.get(response.json["albumArt"]).status_code == 200
    assert len(list(cache.iterdir())) == 1
