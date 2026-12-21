const assert = require('node:assert/strict');
const { readFile } = require('node:fs/promises');
const { setTimeout: delay } = require('node:timers/promises');
const { chromium } = require('playwright-core');

const origin = 'http://127.0.0.1:8080';
const album = 'Café & Friends';
const intro = '01 Intro #%';
const finale = '02 Finale';
const media = '/media/music/';
const trackPath = (name) => media + [album, name + '.mp3'].map(encodeURIComponent).join('/');
const moviModule = 'https://cdn.jsdelivr.net/npm/movi-player@0.4.1/dist/element.js';
const trace = [];
const traceLimit = 80;
const checkTimeout = 8_000;
let phase = 'launch';
let context;
let browser;

function record(entry) {
    if (trace.length === traceLimit) {
        trace.shift();
    }
    trace.push(entry);
}

function step(name) {
    phase = name;
    record({ step: name });
}

function errorKind(error) {
    if (error.name === 'TimeoutError') {
        return 'timeout';
    }
    if (error instanceof assert.AssertionError) {
        return 'assertion';
    }
    const knownExceptions = ['EvalError', 'ReferenceError', 'TypeError', 'SyntaxError'];
    if (knownExceptions.includes(error.name)) {
        return error.name;
    }
    // Playwright can wrap browser exceptions in an Error with an API prefix.
    const exception = /^(?:[\w.]+: )?(?:Uncaught )?(EvalError|ReferenceError|TypeError|SyntaxError):/;
    return exception.exec(error.message)?.[1] || 'browser or I/O error';
}

async function waitForCheck(page, predicate, arg) {
    // Keep polling in Node. waitForFunction evaluates source text inside
    // the document, where the player's CSP can reject eval.
    const start = performance.now();
    do {
        if (await page.evaluate(predicate, arg)) {
            return;
        }
        await delay(50);
    } while (performance.now() - start < checkTimeout);
    const error = new Error('Browser condition was not met');
    error.name = 'TimeoutError';
    throw error;
}

// Howler creates detached HTMLAudioElements. Read their native state without
// driving the player through its internals or replacing the media implementation.
async function audioMatches(page, name, condition, minimumTime = 0.25) {
    await waitForCheck(page, ({ url, condition, minimumTime }) => {
        const nodes = sound?._sounds.map((entry) => entry._node) ?? [];
        return nodes.some((audio) => {
            if (!(audio instanceof HTMLAudioElement) || audio.currentSrc !== url || audio.error) {
                return false;
            }
            switch (condition) {
                case 'playing':
                    return !audio.paused && audio.currentTime > minimumTime && audio.readyState >= 2;
                case 'paused':
                    return audio.paused && audio.currentTime > 0.25 &&
                        nodes.every((node) => node.paused);
                case 'seeked':
                    return audio.paused && !audio.seeking &&
                        Math.abs(audio.currentTime - audio.duration / 2) < 0.3;
                case 'volume':
                    return Math.abs(audio.volume - 0.5) < 0.001;
                default:
                    return false;
            }
        });
    }, { url: origin + trackPath(name), condition, minimumTime });
}

async function checkVideoSubtitles(page) {
    const url = origin + '/video/player?' + new URLSearchParams({
        file: '/media/movies/Subtitle sample.webm',
    });
    const labels = ['Café <& "alternate">.SRT', 'Different.srt'];
    step('register Movi tracks before connecting');
    // The CI stack is offline. Capture the children at connect time using a test element.
    await page.route(moviModule, (route) => route.fulfill({
        contentType: 'text/javascript',
        headers: { 'Access-Control-Allow-Origin': origin },
        body: `customElements.define("movi-player", class extends HTMLElement {
            connectedCallback() {
                this.initialTracks = [...this.querySelectorAll("track")].map((track) => ({
                    label: track.label, src: track.src, id: track.srclang, default: track.default,
                }));
            }
        });`,
    }));
    assert.equal((await page.goto(url)).status(), 200);
    const movi = page.locator('movi-player');
    await movi.waitFor({ state: 'attached' });
    const moviTracks = await movi.evaluate((player) => player.initialTracks);
    assert.deepEqual(moviTracks.map((track) => track.label), [
        'Café &lt;&amp; &quot;alternate&quot;&gt;.SRT', 'Different.srt',
    ]);
    assert.equal(new Set(moviTracks.map((track) => track.id)).size, labels.length);
    assert.ok(moviTracks.every((track) => !track.default));

    step('fall back when Movi fails to load');
    await page.unroute(moviModule);
    await page.route(moviModule, (route) => route.abort());
    await page.reload();
    const player = page.locator('#native-player');
    await player.waitFor({ state: 'visible' });
    assert.equal(await page.locator('#video-player-select').inputValue(), 'native');
    assert.deepEqual(await player.evaluate((video) =>
        [...video.textTracks].map((track) => [track.label, track.mode])),
    labels.map((label) => [label, 'disabled']));
    assert.deepEqual(await player.locator('track').evaluateAll((tracks) =>
        tracks.map((track) => track.src)), moviTracks.map((track) => track.src));

    step('play browser video with a multiline subtitle');
    await player.evaluate(async (video) => {
        video.textTracks[0].mode = 'showing';
        video.muted = true;
        await video.play();
    });
    await waitForCheck(page, () => {
        const video = document.querySelector('#native-player');
        return !video.paused && video.currentTime > 0.2 &&
            video.textTracks[0].activeCues?.[0]?.text === 'First line\nSecond line';
    });

    step('seek browser video and switch subtitles');
    await player.evaluate((video) => {
        video.pause();
        video.currentTime = 7;
    });
    await waitForCheck(page, () => {
        const video = document.querySelector('#native-player');
        return !video.seeking && video.textTracks[0].activeCues?.[0]?.text === 'After the seek';
    });
    await player.evaluate((video) => {
        video.textTracks[0].mode = 'disabled';
        video.textTracks[1].mode = 'showing';
    });
    await waitForCheck(page, () => document.querySelector('#native-player')
        .textTracks[1].activeCues?.[0]?.text === 'Alternate track');
    assert.equal(await player.evaluate((video) => {
        video.textTracks[1].mode = 'disabled';
        return [...video.textTracks].every((track) => track.mode === 'disabled');
    }), true);
}

async function checkRequestsNavigation(page) {
    const availability = origin + '/requests/availability';
    const requestsLink = page.locator('.fradgifai-navbar').getByRole('link', { name: 'Requests' });

    step('shared Requests navigation when feedback is disabled');
    await page.route(availability, (route) => route.fulfill({ status: 503 }));
    await Promise.all([page.waitForResponse(availability), page.goto(origin)]);
    assert.equal(await requestsLink.count(), 0);
    const about = page.locator('.fradgifai-navbar').getByRole('link', { name: 'About' });
    assert.equal(await page.locator('.navbar-start > a:last-of-type').getAttribute('href'), '/about');
    await Promise.all([page.waitForResponse(availability), about.click()]);
    await page.waitForURL(origin + '/about');
    assert.equal(await page.locator('#about-requests').isHidden(), true);
    const notes = page.locator('.fradgifai-navbar').getByRole('link', { name: 'Release Notes' });
    await notes.click();
    await page.waitForURL(origin + '/releases');
    await page.getByRole('heading', { name: 'Release Notes' }).waitFor();
    await page.unroute(availability);

    step('shared Requests navigation in the static directory header');
    await page.route(availability, (route) => route.fulfill({ status: 204 }));
    assert.equal((await page.goto(origin + '/static/autoindex/header.html')).status(), 200);
    await requestsLink.waitFor({ state: 'visible' });
    assert.equal(await requestsLink.getAttribute('href'), '/requests/');

    assert.equal(await page.locator('.navbar-requests + a[href="/releases"] + a[href="/about"] + .navbar-search-toggle').count(), 1);

    step('open About from the narrow directory menu with the keyboard');
    const viewport = page.viewportSize();
    await page.setViewportSize({ width: 360, height: 640 });
    await page.locator('.navbar-burger').press('Enter');
    assert.equal(await page.locator('.navbar-start > a:last-of-type').getAttribute('href'), '/about');
    await about.press('Enter');
    await page.waitForURL(origin + '/about');
    await page.locator('#about-requests').waitFor({ state: 'visible' });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    step('open Release Notes from the narrow menu with the keyboard');
    await page.locator('.navbar-burger').press('Enter');
    await notes.press('Enter');
    await page.waitForURL(origin + '/releases');
    await page.locator('article section h2 a').press('Enter');
    assert.ok(new URL(page.url()).hash.startsWith('#release-'));
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await page.setViewportSize(viewport);
    await page.unroute(availability);
}

async function checkDirectoryListings(page) {
    step('library parent links and narrow directory listings');
    const header = await (await page.request.get(origin + '/static/autoindex/header.html')).text();
    const viewport = page.viewportSize();
    await page.setViewportSize({ width: 360, height: 640 });
    for (const library of ['movies', 'tv', 'music', 'music/Artist', 'sheets', 'movies/sub']) {
        const url = origin + '/media/' + library + '/';
        const parent = new URL('../', url).pathname;
        const row = (href, name) => `<tr>
            <td class="indexcolname"><a href="${href}">${name}</a></td>
            <td class="indexcollastmod">2026-01-01 12:00</td><td class="indexcolsize">12M</td>
        </tr>`;
        await page.route(url, route => route.fulfill({
            contentType: 'text/html',
            body: header + '<table id="indexlist">' + row(parent, 'Parent Directory') +
                row('folder/', 'a'.repeat(180) + '/') + row('file.txt', 'b'.repeat(180) + '.txt') +
                '</table></body></html>',
        }), { times: 1 });
        await page.goto(url);
        assert.equal(await page.getByRole('link', { name: 'Parent Directory' }).getAttribute('href'),
            library.includes('/') ? parent : '/');
        if (library.startsWith('music')) {
            const child = await page.locator('#indexlist a').nth(1).getAttribute('href');
            assert.equal(child, library === 'music' ? '/music/open/?path=folder' :
                '/music/open/?path=Artist%2Ffolder');
        }
        assert.ok(await page.locator('#indexlist').evaluate(table =>
            table.getBoundingClientRect().right <= window.innerWidth &&
            [...table.rows].slice(1).every(row => row.querySelector('a').getClientRects().length > 1)));
    }
    await page.setViewportSize(viewport);
}

async function check() {
    browser = await chromium.launch({ headless: true });
    context = await browser.newContext({ serviceWorkers: 'block', acceptDownloads: true });
    let blockedOther = 0;
    let blockedCast = 0;
    await context.route('**/*', (route) => {
        const url = new URL(route.request().url());
        if (url.origin === origin) {
            return route.continue();
        }
        if (url.origin === 'https://www.gstatic.com' &&
            url.pathname === '/cv/js/sender/v1/cast_sender.js') {
            blockedCast += 1;
            record({ event: 'cast-loader-blocked' });
        } else {
            blockedOther += 1;
            record({ event: 'unexpected-external-request-blocked' });
        }
        return route.abort();
    });
    const page = await context.newPage();
    page.setDefaultTimeout(checkTimeout);
    let firstPageError;
    page.on('pageerror', (error) => {
        if (!firstPageError) {
            firstPageError = { step: phase, kind: errorKind(error) };
            record({ event: 'page-error', ...firstPageError });
        }
    });
    page.on('response', (response) => {
        const url = new URL(response.url());
        if (url.origin === origin) {
            let target = 'application';
            if (url.pathname.startsWith(media)) {
                target = 'media';
            } else if (url.pathname === '/music/album/') {
                target = 'album-details';
            } else if (url.pathname.startsWith('/static/album-art/')) {
                target = 'album-art';
            } else if (url.pathname.startsWith('/static/')) {
                target = 'static';
            }
            record({ event: 'response', target, status: response.status() });
        }
    });

    step('anonymous homepage, search and album filter');
    const home = await page.goto(origin);
    assert.equal(home.status(), 200);
    assert.deepEqual(await context.cookies(), []);
    const search = page.getByRole('search', { name: 'Media libraries' });
    await search.getByRole('searchbox').fill('Café');
    await search.getByRole('button', { name: 'Search' }).click();
    const filters = page.getByRole('navigation', { name: 'Media type' });
    await filters.getByRole('link', { name: 'Albums', exact: true }).click();
    assert.equal(await filters.getByRole('link', { name: 'Albums', exact: true })
        .getAttribute('aria-current'), 'page');
    await page.getByRole('link', { name: album, exact: true }).click();
    const player = new URL(page.url());
    assert.equal(player.origin, origin);
    assert.equal(player.pathname, '/music/play/');
    assert.equal(player.searchParams.get('path'), album);

    step('album track list renders two entries');
    await waitForCheck(page, () => document.querySelectorAll('#track-list li').length === 2);
    step('album artist metadata');
    assert.equal(await page.locator('#artist-name').innerText(), 'Fixture ensemble');
    step('album title metadata');
    assert.equal(await page.locator('#album-name').innerText(), album);
    step('generated artwork URL');
    const art = await page.locator('#album-art').getAttribute('src');
    assert.match(art, /^\/static\/album-art\/[a-f0-9]{12}\.jpg$/);
    step('generated artwork loads in the browser');
    await waitForCheck(page, () => document.querySelector('#album-art')?.naturalWidth === 400);
    step('generated artwork HTTP response');
    const image = await context.request.get(origin + art, { maxRedirects: 0 });
    assert.equal(image.status(), 200);
    step('generated artwork MIME type');
    assert.match(image.headers()['content-type'], /^image\/jpeg\b/);
    step('Cast loader blocked');
    await page.waitForLoadState('load');
    assert.ok(blockedCast > 0);
    step('Cast framework unavailable');
    assert.equal(await page.evaluate(() => Boolean(window.cast?.framework)), false);

    step('encoded MP3, MIME, byte range and missing files');
    const request = async (name, path, headers) => {
        const response = await context.request.get(origin + path, { headers, maxRedirects: 0 });
        record({ event: 'http-check', name, status: response.status() });
        return response;
    };
    const full = await request('full-track', trackPath(intro));
    assert.equal(full.status(), 200);
    assert.match(full.headers()['content-type'], /^audio\/mpeg\b/);
    const bytes = await full.body();
    assert.ok(bytes.length > 64);
    const range = await request('partial-track', trackPath(intro), { Range: 'bytes=16-63' });
    assert.equal(range.status(), 206);
    assert.equal(range.headers()['content-range'], `bytes 16-63/${bytes.length}`);
    assert.deepEqual(await range.body(), bytes.subarray(16, 64));
    assert.equal((await request('missing-track', trackPath('Missing #%'))).status(), 404);
    const missingAlbum = await request(
        'missing-album', '/music/album/?path=' + encodeURIComponent('Missing #%'));
    assert.equal(missingAlbum.status(), 404);
    assert.deepEqual(await missingAlbum.json(), { error: 'Album not found' });

    step('play real audio from a user gesture');
    const first = page.locator('#track-list li').filter({ hasText: intro });
    const playPause = page.getByRole('button', { name: 'Play / Pause', exact: true });
    assert.equal(await page.evaluate(() => sound === null), true);
    await first.getByRole('button', { name: 'Play track' }).click();
    await audioMatches(page, intro, 'playing');
    assert.equal(await playPause.getAttribute('data-tooltip'), 'Pause');

    step('pause');
    await playPause.click();
    await audioMatches(page, intro, 'paused');
    step('seek while paused');
    await page.locator('#progress-container').click();
    await audioMatches(page, intro, 'seeked');
    step('change volume');
    // Drive the range input with a keyboard gesture. Chromium uses 10% steps
    // for PageUp, starting from the minimum selected by Home.
    const volume = page.locator('#volume');
    await volume.press('Home');
    for (let press = 0; press < 5; press += 1) {
        await volume.press('PageUp');
    }
    assert.equal(await volume.inputValue(), '0.5');
    await audioMatches(page, intro, 'volume');

    step('resume');
    await playPause.click();
    await audioMatches(page, intro, 'playing', 6.3);

    step('skip forward and back');
    await page.getByRole('button', { name: 'Next Track' }).click();
    await audioMatches(page, finale, 'playing');
    assert.match(await page.locator('#track-info').innerText(), /02 Finale/);
    await page.getByRole('button', { name: 'Previous Track' }).click();
    await audioMatches(page, intro, 'playing');

    step('auto-advance at track end');
    const seek = page.locator('#progress-container');
    const bounds = await seek.boundingBox();
    await seek.click({ position: { x: bounds.width * 0.88, y: bounds.height / 2 } });
    await audioMatches(page, finale, 'playing');
    assert.match(await page.locator('#track-info').innerText(), /02 Finale/);

    step('download the encoded track and verify file bytes');
    const downloadPending = page.waitForEvent('download');
    await first.getByRole('button', { name: 'Download track' }).click();
    const download = await downloadPending;
    assert.equal(download.suggestedFilename(), intro + '.mp3');
    assert.deepEqual(await readFile(await download.path()), bytes);
    await checkVideoSubtitles(page);
    await checkRequestsNavigation(page);
    await require('./request-rows.cjs')(browser, origin, step);
    await checkDirectoryListings(page);
    step('no unexpected external requests');
    assert.equal(blockedOther, 0);
    step('no uncaught JavaScript exceptions');
    if (firstPageError) {
        record({ event: 'page-error', ...firstPageError });
    }
    assert.equal(firstPageError, undefined);
}

(async () => {
    try {
        await check();
        console.log('Browser playback acceptance passed');
    } catch (error) {
        // Keep the CI trace useful without emitting Playwright's raw errors,
        // request URLs, browser console, screenshots, paths or fixture bytes.
        console.error(JSON.stringify({ failedStep: phase, kind: errorKind(error), trace }, null, 2));
        process.exitCode = 1;
    } finally {
        await context?.close();
        await browser?.close();
    }
})();
