import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

import pytest

from flask_app.paths import APP_ROOT
from generate_fixtures import FOLDER_ALBUM

PATH_OVERRIDES = (
    "FRADGIFAI_MEDIA_DIR",
    "FRADGIFAI_CATALOG_PATH",
    "FRADGIFAI_ART_DIR",
    "FRADGIFAI_LOG_DIR",
)


def test_inherited_paths():
    run_app_script(
        """
from pathlib import Path
from flask_app import paths

assert paths.MEDIA_DIR == paths.APP_ROOT / "media"
assert paths.ALBUMS_JSON_PATH == paths.APP_ROOT / "static/json/albums.json"
assert paths.ALBUM_ART_DIR == paths.APP_ROOT / "static/album-art"
assert paths.APACHE_LOG_DIR == Path("/var/log/apache2")
""",
    )


def run_app_script(script, *, checkout=APP_ROOT, **overrides):
    env = {key: value for key, value in os.environ.items() if key not in PATH_OVERRIDES}
    env.update({key: str(value) for key, value in overrides.items()})
    subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        cwd=checkout,
        check=True,
    )


@pytest.mark.parametrize("linked_component", ["file", "directory"])
def test_catalog_rejects_symlinks_present_at_startup(tmp_path, linked_component):
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "albums.json"
    original = b'{"albums": ["outside sentinel"]}'
    target.write_bytes(original)
    catalog = tmp_path / "catalog" / "albums.json"
    if linked_component == "file":
        catalog.parent.mkdir()
        catalog.symlink_to(target)
    else:
        catalog.parent.symlink_to(outside, target_is_directory=True)

    run_app_script(
        """
from flask_app.main import app

with app.test_client() as client:
    assert client.get("/static/json/albums.json").status_code == 404
    assert client.get("/static/json//albums.json").status_code == 404
    response = client.get("/music/album_list")
    assert response.status_code == 500
    assert response.json == {"error": "Catalog path cannot contain symlinks"}
""",
        FRADGIFAI_CATALOG_PATH=catalog,
        FRADGIFAI_MEDIA_DIR=tmp_path / "media",
    )
    assert target.read_bytes() == original


@pytest.fixture
def scratch_checkout(tmp_path):
    checkout = tmp_path / "checkout"
    shutil.copytree(
        APP_ROOT / "flask_app",
        checkout / "flask_app",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (checkout / "static").mkdir()
    return checkout


@pytest.mark.parametrize("linked_component", ["file", "directory"])
def test_default_catalog_reads_and_rebuilds_through_symlinks(
    tmp_path, scratch_checkout, linked_component
):
    storage = tmp_path / "storage"
    storage.mkdir()
    target = storage / "albums.json"
    target.write_text('{"albums": ["inherited"]}')
    catalog = scratch_checkout / "static/json/albums.json"
    if linked_component == "file":
        catalog.parent.mkdir()
        catalog.symlink_to(target)
        link = catalog
    else:
        catalog.parent.symlink_to(storage, target_is_directory=True)
        link = catalog.parent

    run_app_script(
        """
from flask_app.main import app

with app.test_client() as client:
    catalog_urls = ("/static/json/albums.json", "/static/json/%2e/albums.json")
    for url in catalog_urls:
        assert client.get(url).json == {"albums": ["inherited"]}
    assert client.get("/music/album_list").status_code == 200
    for url in catalog_urls:
        assert client.get(url).json == {"albums": []}
""",
        checkout=scratch_checkout,
    )
    assert link.is_symlink()
    assert json.loads(target.read_bytes()) == {"albums": []}


def test_default_catalog_rejects_non_file_symlink_target(tmp_path, scratch_checkout):
    target = tmp_path / "directory"
    target.mkdir()
    catalog = scratch_checkout / "static/json/albums.json"
    catalog.parent.mkdir()
    catalog.symlink_to(target, target_is_directory=True)

    run_app_script(
        """
from flask_app.main import app

with app.test_client() as client:
    assert client.get("/static/json/albums.json").status_code == 404
    response = client.get("/music/album_list")
    assert response.status_code == 500
    assert response.json == {"error": "Catalog path must refer to a regular file"}
""",
        checkout=scratch_checkout,
    )
    assert catalog.is_symlink()
    assert not list(target.iterdir())


def test_autoindex_uses_compact_html_table():
    fragment = APP_ROOT / "apache/fradgifai-dev-media.conf"
    directives = dict(line.split(maxsplit=1) for line in fragment.read_text().splitlines())
    options = directives["IndexOptions"].split()

    assert "+Charset=UTF-8" in options
    assert "+FancyIndexing" in options
    assert "+HTMLTable" in options
    assert "-HTMLTable" not in options
    assert "+SuppressHTMLPreamble" in options
    assert directives["IndexStyleSheet"] == "/static/css/autoindex.css"
    assert directives["HeaderName"] == "/static/autoindex/header.html"


def test_autoindex_reserves_space_for_icons():
    css = (APP_ROOT / "static/css/autoindex.css").read_text()
    cell = re.search(r"#indexlist \.indexcolicon\s*\{([^}]*)\}", css)
    icon = re.search(r"#indexlist \.indexcolicon img\s*\{([^}]*)\}", css)

    assert cell is not None
    assert icon is not None
    assert "box-sizing: content-box;" in cell[1]
    assert "min-width: 16px;" in cell[1]
    assert "max-width: none;" in icon[1]


def test_autoindex_presentation_is_bundled():
    run_app_script(
        """
from flask_app.main import app

client = app.test_client()
header = client.get("/static/autoindex/header.html")
assert header.status_code == 200
assert header.mimetype == "text/html"
assert b'name="viewport"' in header.data
assert b'<h1 id="directory-heading">Media directory</h1>' in header.data
for url in (
    "/static/autoindex/heading.js",
    "/static/autoindex/video-links.js",
    "/static/autoindex/pdf-links.js",
    "/static/autoindex/music-links.js",
    "/static/css/homepage.min.css",
    "/static/css/autoindex.css",
    "/static/js/add-navbar.js",
    "/static/js/custom-navbar.js",
    "/static/icons/favicon.ico",
):
    assert url.encode() in header.data
    assert client.get(url).status_code == 200
"""
    )


def test_shared_player_styles_leave_body_in_normal_flow():
    css = (APP_ROOT / "static/css/play.css").read_text()
    body_rule = re.search(r"(?m)^body\s*\{([^}]+)\}", css)
    assert body_rule is not None
    assert not re.search(
        r"\b(?:display|justify-content|align-items)\s*:", body_rule[1]
    )


def test_dev_apache_allows_movi_player_under_its_page_policy():
    vhost = (APP_ROOT / "apache/dev.fradgify.kozow.com.conf").read_text()
    player_location = re.search(
        r'<LocationMatch "\^/video/player\$">(.*?)</LocationMatch>', vhost, re.DOTALL
    )
    assert player_location is not None
    apache_policy = re.search(
        r'Header always set Content-Security-Policy "([^"]+)"', player_location[1]
    )
    template = (APP_ROOT / "flask_app/templates/video-player.html").read_text()
    page_policy = re.search(
        r'http-equiv="Content-Security-Policy" content="([^"]+)"', template
    )
    assert apache_policy is not None
    assert page_policy is not None
    assert apache_policy[1] == page_policy[1]


def test_static_route_uses_session_generated_files(tmp_path, scratch_checkout):
    static = scratch_checkout / "static"
    shared_catalog = static / "json/albums.json"
    shared_catalog.parent.mkdir()
    shared_catalog.write_text('{"albums": ["checkout"]}')
    shared_art = static / "album-art"
    shared_art.mkdir()
    artwork_name = "012345abcdef.jpg"
    (shared_art / artwork_name).write_bytes(b"checkout art")
    (shared_art / "default_album_art.jpg").write_bytes(b"bundled art")
    (static / "style.css").write_bytes(b"bundled CSS")
    (static / "catalog-alias.json").symlink_to(shared_catalog)
    (static / "art-alias").symlink_to(shared_art, target_is_directory=True)

    state = tmp_path / "session"
    art = state / "art"
    art.mkdir(parents=True)
    catalog = state / "albums.json"
    catalog.write_text('{"albums": ["session"]}')
    (art / artwork_name).write_bytes(b"session art")

    run_app_script(
        f"""
from flask_app.main import app
from flask_app.paths import ALBUMS_JSON_PATH, ALBUM_ART_DIR

with app.test_client() as client:
    catalog_urls = (
        "/static/json/albums.json",
        "/static/json//albums.json",
        "/static/json/%2e/albums.json",
        "/static/assets/%2e%2e/json/albums.json",
    )
    art_urls = (
        "/static/album-art/{artwork_name}",
        "/static/album-art//{artwork_name}",
        "/static/album-art/%2e/{artwork_name}",
        "/static/assets/%2e%2e/album-art/{artwork_name}",
    )
    for url in catalog_urls:
        assert client.get(url).json == {{"albums": ["session"]}}, url
    for url in art_urls:
        assert client.get(url).data == b"session art", url
    assert client.get("/static/album-art/%2e/default_album_art.jpg").data == b"bundled art"
    assert client.get("/static/style.css").data == b"bundled CSS"
    assert client.get("/static/catalog-alias.json").status_code == 404
    assert client.get("/static/art-alias/{artwork_name}").status_code == 404

    ALBUMS_JSON_PATH.unlink()
    (ALBUM_ART_DIR / "{artwork_name}").unlink()
    for url in (*catalog_urls, *art_urls):
        assert client.get(url).status_code == 404, url
""",
        checkout=scratch_checkout,
        FRADGIFAI_CATALOG_PATH=catalog,
        FRADGIFAI_ART_DIR=art,
    )
    assert json.loads(shared_catalog.read_bytes()) == {"albums": ["checkout"]}
    assert (shared_art / artwork_name).read_bytes() == b"checkout art"


def test_homepage_excludes_downloading_tree_under_custom_media_root(tmp_path):
    media = tmp_path / "library"
    for folder in ("complete/Ready album", "downloading/Pending album/nested"):
        album = media / "music" / folder
        album.mkdir(parents=True)
        (album / "fixture.mp3").touch()

    run_app_script(
        """
from flask_app.main import app

with app.test_client() as client:
    response = client.get("/")
    assert response.status_code == 200
    assert b"/music/play/?path=Ready%20album" in response.data
    assert b"Pending" not in response.data
    assert b"nested" not in response.data
""",
        FRADGIFAI_MEDIA_DIR=media,
    )


LOCATION_STUB = """
from unittest.mock import Mock, patch

location = Mock(status_code=200)
location.json.return_value = {"loc": "51.5,-0.1", "city": "Fixture City", "country": "GB"}
"""


@contextmanager
def session(tmp_path, name):
    output = tmp_path / name
    with output.open("w") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-c",
                LOCATION_STUB
                + """
from runpy import run_module

with patch("requests.get", return_value=location):
    run_module("flask_app.dev_session", run_name="__main__")
""",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            cwd=APP_ROOT,
        )
        try:
            # Wait for the child to announce its socket after binding.
            deadline = time.monotonic() + 10
            while process.poll() is None and time.monotonic() < deadline:
                lines = output.read_text().splitlines()
                if len(lines) >= 2:
                    assert lines[0].startswith("Session state: "), output.read_text()
                    assert lines[1].startswith("Listening on "), output.read_text()
                    root = Path(lines[0].removeprefix("Session state: "))
                    url = lines[1].removeprefix("Listening on ")
                    yield root, url
                    break
                time.sleep(0.02)
            else:
                pytest.fail(output.read_text())
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise
        assert process.returncode == 0, output.read_text()


def fetch(base, path):
    with urlopen(base + path, timeout=5) as response:
        return response.read()


def write_log(root, filename, address):
    (root / "logs/access.log").write_text(
        f"{address} - - [01/Jan/2000:00:00:00 +0000] "
        f'"GET /media/{filename} HTTP/1.1" 200 123\n'
    )


def assert_log_response(page, expected, other):
    assert expected in page
    assert other not in page
    assert b"Fixture City" in page


def test_log_override_reads_each_configured_scratch_directory(tmp_path):
    for session_name in ("First", "Second"):
        root = tmp_path / session_name
        (root / "logs").mkdir(parents=True)
        write_log(root, f"Buzzcocks%20{session_name}%20Session.mp4", "192.0.2.1")

    for session_name, other_name in (("First", "Second"), ("Second", "First")):
        run_app_script(
            LOCATION_STUB
            + f"""
from flask_app.main import app

with patch("requests.get", return_value=location) as lookup, app.test_client() as client:
    response = client.get("/whereisluke")
    assert response.status_code == 200
    assert b"Buzzcocks {session_name} Session.mp4" in response.data
    assert b"Buzzcocks {other_name} Session.mp4" not in response.data
    assert b"Fixture City" in response.data
    lookup.assert_called_once_with("https://ipinfo.io/192.0.2.1/geo", timeout=2)
""",
            FRADGIFAI_LOG_DIR=tmp_path / session_name / "logs",
        )


def test_two_sessions_keep_state_and_public_urls_separate(tmp_path, generated_library):
    with session(tmp_path, "first.log") as (first_root, first_url):
        with session(tmp_path, "second.log") as (second_root, second_url):
            assert first_root != second_root
            assert first_url != second_url
            assert first_url.startswith("http://127.0.0.1:")
            assert second_url.startswith("http://127.0.0.1:")

            album_name = "Test album & café"
            album = first_root / "media/music/complete" / album_name
            source_album = generated_library / "media/music/complete" / FOLDER_ALBUM
            shutil.copytree(source_album, album)
            movie = first_root / "media/movies/Test movie"
            movie.mkdir(parents=True)
            (movie / "fixture.mp4").touch()
            first_log_title = b"Buzzcocks First Session.mp4"
            second_log_title = b"Buzzcocks Second Session.mp4"
            write_log(first_root, "Buzzcocks%20First%20Session.mp4", "192.0.2.1")
            write_log(second_root, "Buzzcocks%20Second%20Session.mp4", "192.0.2.2")

            homepage = fetch(first_url, "/")
            assert b"/music/play/?path=Test%20album%20%26%20caf%C3%A9" in homepage
            assert b'href="media/movies/Test%20movie/"' in homepage
            assert b"Test album" not in fetch(second_url, "/")
            assert_log_response(
                fetch(first_url, "/whereisluke"), first_log_title, second_log_title
            )
            assert_log_response(
                fetch(second_url, "/whereisluke"), second_log_title, first_log_title
            )

            catalog_url = "/static/json/albums.json"
            fetch(first_url, "/music/album_list")
            with pytest.raises(HTTPError) as missing:
                fetch(second_url, catalog_url)
            assert missing.value.code == 404
            fetch(second_url, "/music/album_list")
            assert (
                json.loads(fetch(first_url, catalog_url))["albums"][0]["path"]
                == album_name
            )
            assert json.loads(fetch(second_url, catalog_url)) == {"albums": []}

            album_url = "/music/album/?" + urlencode({"path": album_name})
            art_url = json.loads(fetch(first_url, album_url))["albumArt"]
            assert art_url.startswith("/static/album-art/")
            assert fetch(first_url, art_url).startswith(bytes.fromhex("ffd8"))
            with pytest.raises(HTTPError) as missing:
                fetch(second_url, art_url)
            assert missing.value.code == 404
            default_url = "/static/album-art/default_album_art.jpg"
            assert fetch(first_url, default_url) == fetch(second_url, default_url)
        assert not second_root.exists()
        assert first_root.exists()
        assert fetch(first_url, art_url)
    assert not first_root.exists()
