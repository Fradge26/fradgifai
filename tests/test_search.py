import os
import re
import sys
from html import unescape
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from mutagen.id3 import ID3, TALB, TDRC, TPE1

from flask_app import paths, search_index

CATALOG_URL = "/static/json/albums.json"


def media_file(root, relative, contents=b""):
    path = root / "media" / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(contents)
    return path


def album_track(root, relative, artist, album):
    frame = bytes.fromhex("fffb9000") + bytes(413)
    track = media_file(root, relative, frame * 4)
    tags = ID3()
    for tag, text in ((TPE1, artist), (TALB, album), (TDRC, "2020")):
        tags.add(tag(encoding=3, text=[text]))
    tags.save(track)


def rebuild(backend):
    return backend.application.test_cli_runner().invoke(args=["rebuild-search"])


def test_search_filename_check_rejects_surrogates():
    assert search_index.safe_name("Café.mp4")
    assert not search_index.safe_name("Broken\udcff.mp4")


@pytest.mark.skipif(sys.platform != "linux", reason="Requires Linux raw-byte filenames")
def test_search_rebuild_skips_filename_with_invalid_utf8(backend, tmp_path):
    valid = media_file(tmp_path, "movies/Café.mp4")
    with open(os.fsencode(valid.parent) + b"/Broken\xff.mp4", "wb"):
        pass

    result = rebuild(backend)
    assert result.exit_code == 0, result.output
    assert search_index.read_index()["movies"] == [
        {"filename": valid.name, "path": f"movies/{valid.name}"}
    ]

    response = backend.get("/search", query_string={"q": "mp4"})
    assert response.status_code == 200
    href = re.search(r'href="(/video/player\?[^"]+)"', response.get_data(as_text=True))
    assert href is not None
    assert backend.get(unescape(href[1])).status_code == 200


@pytest.mark.parametrize("url", ["/search", "/"])
def test_global_search_links_use_the_existing_viewers(
    backend, tmp_path, monkeypatch, url
):
    album_track(
        tmp_path,
        "music/complete/Café & set/02 Lower.mp3",
        "Fixture <Artist>",
        "Café Album",
    )
    album_track(
        tmp_path,
        "music/complete/Café & set/01 Upper.MP3",
        "Upper Artist",
        "Upper Album",
    )
    media_file(tmp_path, "movies/Café collection/A & B #50%.m4v")
    media_file(tmp_path, "tv/Café TV/Episode.MKV")
    media_file(tmp_path, "sheets/Café scores/Score & parts #1.PDF")
    media_file(tmp_path, "sheets/Café scores/Notes.txt")
    media_file(tmp_path, "movies/Café collection/Outside.pdf")
    media_file(tmp_path, "music/complete/Café broken/Bad.mp3", b"not audio")

    result = rebuild(backend)
    assert result.exit_code == 0, result.output
    assert "Albums: 1, Movies: 1, TV: 1, PDFs: 1" in result.output
    assert "files skipped: 1" in result.output
    assert backend.get(CATALOG_URL).json == {
        "albums": [
            {
                "artist": "Fixture <Artist>",
                "album": "Café Album",
                "year": 2020,
                "path": "Café & set",
            }
        ]
    }
    scan = Mock(side_effect=AssertionError("Queries must not walk media"))
    monkeypatch.setattr(search_index, "walk_library", scan)
    response = backend.get(url, query_string={"q": "CAFÉ"})
    assert response.status_code == 200
    assert response.cache_control.private and response.cache_control.no_store
    assert response.headers["Referrer-Policy"] == "no-referrer"
    text = response.get_data(as_text=True)
    assert "Fixture &lt;Artist&gt;" in text
    assert "Notes.txt" not in text and "Outside.pdf" not in text
    links = [
        unescape(href)
        for href in re.findall(r'href="([^"]+)"', text)
        if href.startswith(("/music/play/", "/video/player?", "/pdf/viewer?"))
    ]
    assert [urlsplit(link).path for link in links] == [
        "/music/play/",
        "/video/player",
        "/video/player",
        "/pdf/viewer",
    ]
    assert [
        next(iter(parse_qs(urlsplit(link).query).values()))[0] for link in links
    ] == [
        "Café & set",
        "/media/movies/Café collection/A & B #50%.m4v",
        "/media/tv/Café TV/Episode.MKV",
        "/media/sheets/Café scores/Score & parts #1.PDF",
    ]
    assert all(backend.get(link).status_code == 200 for link in links)
    assert "Café Album" in backend.get(f"{url}?q=fixture+album").get_data(as_text=True)
    assert "No matches." in backend.get(f"{url}?q=fixture+unknown").get_data(
        as_text=True
    )
    scan.assert_not_called()


@pytest.mark.parametrize("url", ["/search", "/"])
def test_group_preview_and_filtered_pagination(backend, tmp_path, url):
    for number in range(26):
        media_file(tmp_path, f"movies/Collection/Film {number:02d}.mp4")
    assert rebuild(backend).exit_code == 0

    def page(params):
        return backend.get(f"{url}?q=film{params}").get_data(as_text=True)

    all_results = page("")
    assert all_results.count("/video/player?") == 10
    assert "View all 26 Movies matches" in all_results
    assert f'href="{url}?q=film&amp;type=movies"' in all_results
    movies = page("&type=movies")
    assert movies.count("/video/player?") == 25
    assert "Page 1 of 2" in movies and 'id="results-albums"' not in movies
    assert f'href="{url}?q=film&amp;type=movies&amp;page=2"' in movies
    assert 'name="type" value="movies"' in movies
    last = page("&type=movies&page=2")
    assert "Film 25.mp4" in last and "Page 2 of 2" in last
    assert last.count("/video/player?") == 1
    assert backend.get(f"{url}?type=unknown").status_code == 400


def test_homepage_search_starts_above_libraries_without_reading_the_index(
    backend, monkeypatch
):
    read_index = Mock(
        side_effect=AssertionError("A blank query must not read the index")
    )
    monkeypatch.setattr("flask_app.search.read_index", read_index)
    for url in ("/", "/?q=+++"):
        response = backend.get(url)
        assert response.status_code == 200
        page = response.get_data(as_text=True)
        assert page.index('id="global-search-heading"') < page.index(
            "<summary>Media Libraries"
        )
        assert 'method="get" action="/"' in page
        assert 'aria-label="Media type"' not in page
        assert "Clear search" not in page
    read_index.assert_not_called()


@pytest.mark.parametrize("query", [{"type": "unknown"}, {"q": "x" * 201}])
def test_homepage_invalid_search_keeps_privacy_headers(backend, query):
    response = backend.get("/", query_string=query)
    assert response.status_code == 400
    assert response.cache_control.private and response.cache_control.no_store
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_homepage_search_without_index_can_be_cleared(backend):
    response = backend.get("/?q=missing")
    assert response.status_code == 200
    assert b"The search index is unavailable." in response.data
    assert b'<a href="/">Clear search</a>' in response.data
    assert b"Media Libraries" in response.data


def test_legacy_catalog_is_used_until_first_successful_rebuild(backend, tmp_path):
    legacy = paths.ALBUMS_JSON_PATH
    legacy.parent.mkdir(parents=True)
    original = b'{"albums":[{"album":"Legacy"}]}'
    legacy.write_bytes(original)
    assert backend.get(CATALOG_URL).json == {"albums": [{"album": "Legacy"}]}
    assert b"search index is unavailable" in backend.get("/search").data
    assert backend.get("/music/search").status_code == 200
    assert backend.get("/music/album_list").status_code == 410
    assert not paths.SEARCH_INDEX_PATH.exists()
    (tmp_path / "media").mkdir()
    assert rebuild(backend).exit_code == 0
    assert backend.get(CATALOG_URL).json == {"albums": []}
    assert legacy.read_bytes() == original


def test_rebuild_does_not_publish_partial_results(backend, tmp_path, monkeypatch):
    media_file(tmp_path, "movies/Old.mp4")
    assert rebuild(backend).exit_code == 0
    path = paths.SEARCH_INDEX_PATH
    previous = path.read_bytes()
    media_file(tmp_path, "movies/New.mp4")

    def replace_failure(self, target):
        assert path.read_bytes() == previous
        assert b"Old.mp4" in backend.get("/search?q=mp4").data
        raise OSError("interrupt")

    monkeypatch.setattr(Path, "replace", replace_failure)
    failure = rebuild(backend)
    assert failure.exit_code != 0
    assert "previous index was kept" in failure.output
    assert path.read_bytes() == previous
    assert {entry.name for entry in path.parent.iterdir()} == {
        "search.json",
        "search.json.lock",
    }


def test_rebuild_lock_keeps_readers_on_previous_snapshot(backend, tmp_path):
    media_file(tmp_path, "movies/First.mp4")
    assert rebuild(backend).exit_code == 0
    media_file(tmp_path, "movies/Second.mp4")
    snapshot = paths.SEARCH_INDEX_PATH
    with search_index.rebuild_lock(snapshot.with_name(snapshot.name + ".lock")):
        result = rebuild(backend)
        assert result.exit_code != 0
        assert "Another search rebuild is running" in result.output
        assert b"Second.mp4" not in backend.get("/search?q=mp4").data
    assert rebuild(backend).exit_code == 0
    assert b"Second.mp4" in backend.get("/search?q=mp4").data


def test_rebuild_skips_linked_files_and_folders(backend, tmp_path):
    film = media_file(tmp_path, "movies/Real.mp4")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "Outside.mp4").touch()
    try:
        (film.parent / "Linked.mp4").symlink_to(outside / "Outside.mp4")
        (film.parent / "Linked folder").symlink_to(outside, target_is_directory=True)
    except OSError as error:
        if getattr(error, "winerror", None) == 1314:
            pytest.skip("Creating symlinks requires additional Windows privileges")
        raise

    assert rebuild(backend).exit_code == 0
    page = backend.get("/search?q=mp4").get_data(as_text=True)
    assert "Real.mp4" in page
    assert "Linked.mp4" not in page and "Outside.mp4" not in page
