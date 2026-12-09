import re
import subprocess
from threading import Thread
from urllib.request import Request, urlopen

import pytest
from flask import Flask, send_from_directory
from werkzeug.serving import make_server


@pytest.mark.parametrize(
    ("directory", "extension", "filename_url"),
    [
        ("movies", "mp4", "Caf%C3%A9%20%3Cclip%3E%20%23%2B%25.mp4"),
        ("tv", "MKV", "Caf%C3%A9%20%3Cclip%3E%20%23%2B%25.MKV"),
    ],
)
def test_video_page_and_ranged_media(backend, tmp_path, directory, extension, filename_url):
    media = tmp_path / "media"
    filename = f"Café <clip> #+%.{extension}"
    clip = media / directory / "Season 1" / filename
    clip.parent.mkdir(parents=True)
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi",
            "-i", "testsrc2=size=64x48:rate=12:duration=2", "-f", "lavfi",
            "-i", "sine=frequency=440:duration=2", "-c:v", "libx264", "-threads", "1",
            "-c:a", "aac", str(clip),
        ],
        check=True,
        timeout=30,
    )

    response = backend.get(
        "/video/player", query_string={"file": f"/media/{directory}/Season 1/{filename}"}
    )
    assert response.status_code == 200
    assert response.headers["Referrer-Policy"] == "no-referrer"
    page = response.get_data(as_text=True)
    assert f"<title>Café &lt;clip&gt; #+%.{extension}</title>" in page
    assert "/static/js/video-player.js" in page
    assert "/static/js/add-navbar.js" in page
    assert backend.get("/static/js/video-player.js").status_code == 200
    assert "/static/css/video-player.css" in page
    assert backend.get("/static/css/video-player.css").status_code == 200
    selector = re.search(r'<select id="video-player-select">(.*?)</select>', page, re.DOTALL)[1]
    assert '<option value="movi" selected>Movi Player</option>' in selector
    assert '<option value="native">Native browser player</option>' in selector
    header = re.search(r"<header>(.*?)</header>", page, re.DOTALL)
    assert "<h1>Café &lt;clip&gt; #+%" in header[1]
    assert 'id="video-player-select"' in header[1]
    assert header.end() < page.index('id="video-playback"')
    source = re.search(r'<video id="native-player" src="([^"]+)" controls', page)[1]
    assert source == f"/media/{directory}/Season%201/{filename_url}"
    assert f'href="{source}">Open video directly</a>' in header[1]

    # Supply the same public media path as Apache without reaching outside CI.
    media_app = Flask(__name__, static_folder=None)

    @media_app.get("/media/<path:path>")
    def serve_media(path):
        return send_from_directory(media, path)

    with make_server("127.0.0.1", 0, media_app) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}{source}"
            with urlopen(Request(url, headers={"Range": "bytes=0-15"}), timeout=5) as result:
                assert result.status == 206
                assert result.headers["Content-Range"] == f"bytes 0-15/{clip.stat().st_size}"
                assert result.read() == clip.read_bytes()[:16]
            subprocess.run(
                [
                    "ffmpeg", "-nostdin", "-loglevel", "error", "-xerror", "-ss", "1",
                    "-i", url, "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-",
                ],
                check=True,
                timeout=15,
            )
        finally:
            server.shutdown()
            thread.join(timeout=5)


@pytest.mark.parametrize(
    "file",
    [
        "",
        "https://example.test/media/movies/clip.mp4",
        "//example.test/clip.mp4",
        "media/movies/clip.mp4",
        "/media/movies-other/clip.mp4",
        "/media/music/clip.mp4",
        "/media/movies/../tv/clip.mp4",
        "/media/movies/./clip.mp4",
        "/media/movies//clip.mp4",
        "/media/movies/..\\clip.mp4",
        "/media/movies/clip\x00.mp4",
        "/media/movies/clip.txt",
    ],
)
def test_video_rejects_invalid_paths(backend, file):
    assert backend.get("/video/player", query_string={"file": file}).status_code == 400


def test_video_requires_one_file(backend):
    assert backend.get("/video/player").status_code == 400
    path = "/video/player?file=/media/movies/first.mp4&file=/media/tv/second.mkv"
    assert backend.get(path).status_code == 400


def test_video_rejects_missing_files_directories_and_symlinks(backend, tmp_path):
    movies = tmp_path / "media/movies"
    movies.mkdir(parents=True)
    (movies / "folder.mp4").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "clip.mp4").touch()
    (movies / "alias.mp4").symlink_to(outside / "clip.mp4")
    (movies / "alias").symlink_to(outside, target_is_directory=True)
    (movies.parent / "tv").symlink_to(outside, target_is_directory=True)

    for path in (
        "/media/movies/missing.mp4",
        "/media/movies/folder.mp4",
        "/media/movies/alias.mp4",
        "/media/movies/alias/clip.mp4",
        "/media/tv/clip.mp4",
    ):
        assert backend.get("/video/player", query_string={"file": path}).status_code == 404
