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
def test_video_page_and_ranged_media(
    backend, tmp_path, directory, extension, filename_url
):
    media = tmp_path / "media"
    filename = f"Café <clip> #+%.{extension}"
    clip = media / directory / "Season 1" / filename
    clip.parent.mkdir(parents=True)
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=64x48:rate=12:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-c:v",
            "libx264",
            "-threads",
            "1",
            "-c:a",
            "aac",
            str(clip),
        ],
        check=True,
        timeout=30,
    )

    response = backend.get(
        "/video/player",
        query_string={"file": f"/media/{directory}/Season 1/{filename}"},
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
    selector = re.search(
        r'<select id="video-player-select">(.*?)</select>', page, re.DOTALL
    )[1]
    assert '<option value="movi" selected>Movi Player</option>' in selector
    assert '<option value="native">Browser player</option>' in selector
    header = re.search(r"<header>(.*?)</header>", page, re.DOTALL)
    assert "<h1>Café &lt;clip&gt; #+%" in header[1]
    assert 'id="video-player-select"' in header[1]
    assert header.end() < page.index('id="video-playback"')
    source = re.search(r'<video id="native-player" src="([^"]+)" controls', page)[1]
    assert source == f"/media/{directory}/Season%201/{filename_url}"
    assert f'href="{source}"' not in page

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
            with urlopen(
                Request(url, headers={"Range": "bytes=0-15"}), timeout=5
            ) as result:
                assert result.status == 206
                assert (
                    result.headers["Content-Range"]
                    == f"bytes 0-15/{clip.stat().st_size}"
                )
                assert result.read() == clip.read_bytes()[:16]
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-loglevel",
                    "error",
                    "-xerror",
                    "-ss",
                    "1",
                    "-i",
                    url,
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0",
                    "-f",
                    "null",
                    "-",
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
        assert (
            backend.get("/video/player", query_string={"file": path}).status_code == 404
        )


def test_sibling_subtitle_discovery_and_conversion(backend, tmp_path):
    folder = tmp_path / "media/tv/Season 1"
    folder.mkdir(parents=True)
    (folder / "Episode.mp4").touch()
    special_name = 'Café <& "alternate"> +#%.SRT'
    (folder / special_name).write_bytes(
        "1\r\n00:00:00,100 --> 00:00:01,234\r\nCafé\r\nSecond line\r\n\r\n"
        "2\r\n00:01:00,000 --> 00:01:02,000\r\nLater\r\n".encode("utf-8-sig")
    )
    (folder / "Different.srt").write_text(
        "1\n00:00:00,000 --> 00:00:01,000\nAlternate\n",
        encoding="utf-8",
    )
    (folder / "Directory.srt").mkdir()
    (folder / "Directory.srt/Nested.srt").touch()
    (folder / "Alias.srt").symlink_to(folder / "Different.srt")
    (folder / "Outside.srt").symlink_to(folder / "Directory.srt/Nested.srt")
    (folder / "Another.vtt").touch()
    query = {"file": "/media/tv/Season 1/Episode.mp4"}

    page = backend.get("/video/player", query_string=query).get_data(as_text=True)
    assert re.findall(r'<track .* label="([^"]+)">', page) == [
        "Café &lt;&amp; &#34;alternate&#34;&gt; +#%.SRT",
        "Different.srt",
    ]
    assert not re.search(r"<track[^>]*\bdefault\b", page)

    response = backend.get(
        "/video/subtitle", query_string={**query, "track": special_name}
    )
    assert response.status_code == 200
    assert response.mimetype == "text/vtt"
    assert response.cache_control.private and response.cache_control.no_store
    assert response.get_data(as_text=True) == (
        "WEBVTT\n\n00:00:00.100 --> 00:00:01.234\nCafé\nSecond line\n\n"
        "00:01:00.000 --> 00:01:02.000\nLater\n"
    )
    response = backend.get(
        "/video/subtitle", query_string={**query, "track": "Different.srt"}
    )
    assert (
        response.get_data(as_text=True)
        == "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nAlternate\n"
    )

    for name in ("Alias.srt", "Outside.srt", "Directory.srt", "Missing.srt"):
        assert (
            backend.get(
                "/video/subtitle", query_string={**query, "track": name}
            ).status_code
            == 404
        )
    for name in (
        "/Different.srt",
        "Directory.srt/Nested.srt",
        "../Different.srt",
        "Directory.srt\\Nested.srt",
        "Another.vtt",
        "Invalid\x00.srt",
    ):
        assert (
            backend.get(
                "/video/subtitle", query_string={**query, "track": name}
            ).status_code
            == 400
        )
    assert backend.get("/video/subtitle", query_string=query).status_code == 400
    duplicate = [*query.items(), ("track", special_name), ("track", special_name)]
    assert backend.get("/video/subtitle", query_string=duplicate).status_code == 400

    (folder / "Episode.mp4").unlink()
    assert (
        backend.get(
            "/video/subtitle", query_string={**query, "track": special_name}
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    "content",
    [
        b"not a subtitle",
        b"\xff",
        b"",
        b"1\n00:00:02,000 --> 00:00:01,000\nBackwards cue",
        b"1\n00:00:00,000 --> 00:00:02,000\n",
    ],
)
def test_bad_sibling_subtitle_does_not_break_player(backend, tmp_path, content):
    folder = tmp_path / "media/movies"
    folder.mkdir(parents=True)
    (folder / "Movie.mp4").touch()
    (folder / "Broken.srt").write_bytes(content)

    query = {"file": "/media/movies/Movie.mp4"}
    response = backend.get(
        "/video/subtitle", query_string={**query, "track": "Broken.srt"}
    )
    assert response.status_code == 422
    assert backend.get("/video/player", query_string=query).status_code == 200
