"""Offline acceptance checks. CI runs this file explicitly in the browser image."""

import json
import os
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit
from urllib.request import ProxyHandler, build_opener

import pytest
from playwright.sync_api import expect, sync_playwright

from generate_fixtures import FOLDER_ALBUM, FOLDER_TRACKS, generate

ORIGIN = "http://127.0.0.1:18080"
INTRO, FINALE = sorted(FOLDER_TRACKS)
MEDIA = f"/media/music/complete/{quote(FOLDER_ALBUM, safe='')}/"
INTRO_URL = ORIGIN + MEDIA + quote(INTRO, safe="")
FINALE_URL = ORIGIN + MEDIA + quote(FINALE, safe="")
# Howler creates detached HTMLAudioElements. Read the active native element
# without replacing the decoder, media requests or playback methods.
AUDIO = "sound?._sounds[0]?._node"


@contextmanager
def server(command, env):
    process = subprocess.Popen(
        command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    state = tmp_path_factory.mktemp("browser")
    library = state / "library"
    generate(library, playback_duration=12)
    media = library / "media"
    env = {
        **os.environ,
        "BROWSER_STATE": str(state),
        "FRADGIFAI_MEDIA_DIR": str(media),
        "FRADGIFAI_SEARCH_INDEX_PATH": str(state / "search.json"),
        "FRADGIFAI_CATALOG_PATH": str(state / "albums.json"),
        "FRADGIFAI_ART_DIR": str(state / "art"),
        "GUNICORN_CMD_ARGS": "",
    }
    subprocess.run(
        [sys.executable, "-m", "flask", "--app", "flask_app.main:app", "rebuild-search"],
        env=env, check=True, timeout=30,
    )
    config = Path(__file__).with_name("apache.conf").resolve()
    with ExitStack() as processes:
        gunicorn = processes.enter_context(server([
            str(Path(sys.executable).with_name("gunicorn")), "--bind", "127.0.0.1:18081",
            "flask_app.main:app",
        ], env))
        apache = processes.enter_context(server([
            "/usr/sbin/apache2", "-X", "-f", str(config),
        ], env))
        opener = build_opener(ProxyHandler({}))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if gunicorn.poll() is not None or apache.poll() is not None:
                pytest.fail(f"Stack exited (Gunicorn {gunicorn.poll()}, Apache {apache.poll()})")
            try:
                with opener.open(ORIGIN + "/static/json/albums.json", timeout=1) as response:
                    assert response.status == 200
                break
            except OSError:
                time.sleep(0.05)
        else:
            pytest.fail("Loopback Apache and Gunicorn did not become ready")
        yield media / "music/complete" / FOLDER_ALBUM


class FailureTrace:
    def __init__(self, path):
        self.path = path
        self.path.unlink(missing_ok=True)
        self.events = []
        self.start = time.monotonic()

    def record(self, event, **fields):
        self.events.append({
            "milliseconds": round((time.monotonic() - self.start) * 1000),
            "event": event,
            **fields,
        })

    @contextmanager
    def step(self, name):
        self.record(name, outcome="started")
        try:
            yield
        except Exception:
            self.record(name, outcome="failed")
            raise
        else:
            self.record(name, outcome="passed")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        if exc_type is not None:
            self.path.write_text(json.dumps(self.events, indent=2) + "\n", encoding="utf-8")


@pytest.fixture
def browser_page(stack, tmp_path, request):
    trace_dir = Path(os.environ.get("FRADGIFAI_BROWSER_TRACES", tmp_path))
    with FailureTrace(trace_dir / f"{request.node.name}.json") as trace:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                args=["--autoplay-policy=document-user-activation-required"],
            )
            context = browser.new_context(accept_downloads=True, service_workers="block")

            def restrict_origin(route):
                if route.request.url.startswith(ORIGIN + "/"):
                    route.continue_()
                else:
                    trace.record("external request blocked")
                    route.abort()

            context.route("**/*", restrict_origin)
            page = context.new_page()
            page.set_default_timeout(5000)
            page.on("pageerror", lambda _: trace.record("page error"))
            page.on("response", lambda response: trace.record(
                "HTTP response",
                status=response.status,
                resource=response.request.resource_type,
            ))
            # The test body owns the trace context so assertion failures pass
            # through its exception handler even under pytest fixture teardown.
            yield page, trace
            context.close()
            browser.close()


def wait_for_playing(page, url):
    page.wait_for_function(
        f"""url => {{
            const audio = {AUDIO};
            return audio instanceof HTMLAudioElement && audio.currentSrc === url
                && !audio.paused && audio.currentTime > 0.2;
        }}""",
        arg=url,
    )


def seek_with_pointer(page, fraction):
    progress = page.locator("#progress-container")
    bounds = progress.bounding_box()
    assert bounds and bounds["width"] > 0
    progress.click(position={"x": bounds["width"] * fraction, "y": bounds["height"] / 2})


def test_anonymous_search_to_playback(browser_page, stack):
    page, trace = browser_page
    with trace:
        with trace.step("anonymous homepage search and album filter"):
            assert page.goto(ORIGIN + "/").status == 200
            search = page.get_by_role("search", name="Media libraries")
            search.get_by_role("searchbox").fill("fixture ensemble")
            search.get_by_role("button", name="Search", exact=True).click()
            filters = page.get_by_role("navigation", name="Media type")
            albums = filters.get_by_role("link", name="Albums", exact=True)
            albums.click()
            expect(albums).to_have_attribute("aria-current", "page")
            expect(page.locator("#results-movies")).to_have_count(0)
            page.get_by_role("link", name=FOLDER_ALBUM, exact=True).click()
            assert parse_qs(urlsplit(page.url).query)["path"] == [FOLDER_ALBUM]

        with trace.step("album metadata artwork and track order"):
            expect(page.locator("#artist-name")).to_have_text("fixture ensemble")
            expect(page.locator("#album-name")).to_have_text(FOLDER_ALBUM)
            expect(page.locator("#track-list .track-name")).to_have_text(
                [Path(INTRO).stem, Path(FINALE).stem],
            )
            page.wait_for_function("""() => {
                const art = document.querySelector('#album-art');
                return art.src.startsWith(location.origin + '/static/album-art/')
                    && !art.src.endsWith('/default_album_art.jpg')
                    && art.complete && art.naturalWidth > 0;
            }""")
            assert page.evaluate("typeof window.cast === 'undefined'")

        with trace.step("user gesture starts real MP3 playback"):
            assert page.evaluate("Boolean(document.createElement('audio').canPlayType('audio/mpeg'))")
            play_pause = page.get_by_role("button", name="Play / Pause", exact=True)
            play_pause.click()
            wait_for_playing(page, INTRO_URL)
            expect(play_pause).to_have_attribute("data-tooltip", "Pause")

        with trace.step("pause seek and volume"):
            play_pause.click()
            expect(play_pause).to_have_attribute("data-tooltip", "Play")
            page.wait_for_function(f"Boolean(({AUDIO})?.paused)")
            seek_with_pointer(page, 0.5)
            page.wait_for_function(f"""() => {{
                const audio = {AUDIO};
                return audio.paused && !audio.seeking && audio.currentTime > 5
                    && audio.currentTime < 7;
            }}""")
            page.locator("#volume").press("Home")
            page.wait_for_function(f"({AUDIO}).volume === 0")
            page.locator("#volume").press("End")
            page.wait_for_function(f"({AUDIO}).volume === 1")
            play_pause.click()
            page.wait_for_function(f"!({AUDIO}).paused && ({AUDIO}).currentTime > 6.5")

        with trace.step("skip forward and backward"):
            page.get_by_role("button", name="Next Track", exact=True).click()
            wait_for_playing(page, FINALE_URL)
            page.get_by_role("button", name="Previous Track", exact=True).click()
            wait_for_playing(page, INTRO_URL)

        with trace.step("native ended event advances to the next track"):
            page.evaluate(f"""() => {{
                window.introEnded = false;
                ({AUDIO}).addEventListener('ended', () => {{
                    window.introEnded = true;
                }}, {{once: true}});
            }}""")
            seek_with_pointer(page, 0.9)
            wait_for_playing(page, FINALE_URL)
            assert page.evaluate("window.introEnded")

        with trace.step("download saves the original encoded track"):
            track = page.locator("#track-list li").filter(has_text=Path(INTRO).stem)
            with page.expect_download() as saved:
                track.get_by_role("button", name="Download track").click()
            download = saved.value
            assert download.url == INTRO_URL
            assert download.suggested_filename == INTRO
            assert download.path().read_bytes() == (stack / INTRO).read_bytes()


def test_same_origin_media_contract(browser_page, stack):
    page, trace = browser_page

    def get(url, **options):
        response = page.request.get(url, **options)
        trace.record("HTTP response", status=response.status)
        return response

    with trace:
        with trace.step("full encoded media response"):
            expected = (stack / INTRO).read_bytes()
            response = get(INTRO_URL)
            assert response.status == 200
            assert response.headers["content-type"] == "audio/mpeg"
            assert response.headers["accept-ranges"] == "bytes"
            assert response.body() == expected

        with trace.step("partial and unsatisfiable byte ranges"):
            partial = get(INTRO_URL, headers={"Range": "bytes=16-47"})
            assert partial.status == 206
            assert partial.headers["content-type"] == "audio/mpeg"
            assert partial.headers["content-range"] == f"bytes 16-47/{len(expected)}"
            assert partial.body() == expected[16:48]
            invalid = get(INTRO_URL, headers={"Range": f"bytes={len(expected)}-"})
            assert invalid.status == 416
            assert invalid.headers["content-range"] == f"bytes */{len(expected)}"

        with trace.step("missing media and missing album return 404"):
            assert get(ORIGIN + MEDIA + "missing%20%23%25.mp3").status == 404
            missing = get(ORIGIN + "/music/album/?path=Missing")
            assert missing.status == 404
            assert missing.json() == {"error": "Album not found"}


def test_music_search_catalog_filter_and_select(browser_page):
    page, trace = browser_page
    with trace:
        with trace.step("music catalog filters and opens the selected album"):
            assert page.goto(ORIGIN + "/music/search").status == 200
            table = page.locator("#albums")
            expect(table.get_by_role("button", name="Play Album")).to_have_count(4)
            page.locator(".dt-search input").fill("fixture ensemble")
            expect(table.get_by_role("button", name="Play Album")).to_have_count(1)
            row = table.get_by_role("row").filter(has_text=FOLDER_ALBUM)
            expect(row.get_by_role("cell", name="2000", exact=True)).to_be_visible()
            row.get_by_role("button", name="Play Album").click()
            assert parse_qs(urlsplit(page.url).query)["path"] == [FOLDER_ALBUM]
            expect(page.locator("#album-name")).to_have_text(FOLDER_ALBUM)
