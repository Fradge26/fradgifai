const assert = require('node:assert/strict');
const { readFile } = require('node:fs/promises');
const { chromium } = require('playwright-core');

const origin = 'http://127.0.0.1:8080';
const album = 'Café & Friends';
const intro = '01 Intro #%';
const finale = '02 Finale';
const media = '/media/music/complete/';
const trackPath = (name) => media + [album, name + '.mp3'].map(encodeURIComponent).join('/');
const trace = [];
let phase = 'launch';
let context;
let browser;

function step(name) {
    phase = name;
    trace.push({ step: name });
}

// Howler creates detached HTMLAudioElements. Read their native state without
// driving the player through its internals or replacing the media implementation.
async function audioMatches(page, name, condition, minimumTime = 0.25) {
    await page.waitForFunction(({ url, condition, minimumTime }) => {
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
            trace.push({ event: 'cast-loader-blocked' });
        } else {
            blockedOther += 1;
            trace.push({ event: 'unexpected-external-request-blocked' });
        }
        return route.abort();
    });
    const page = await context.newPage();
    page.setDefaultTimeout(8_000);
    page.on('pageerror', () => trace.push({ event: 'page-error' }));
    page.on('response', (response) => {
        const url = new URL(response.url());
        if (url.origin === origin) {
            const target = url.pathname.startsWith(media) ? 'media' :
                url.pathname.startsWith('/static/') ? 'static' : 'application';
            trace.push({ event: 'response', target, status: response.status() });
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

    step('album details, generated art and unavailable Cast');
    await page.waitForFunction(() =>
        document.querySelector('#album-art').naturalWidth === 400 &&
        document.querySelectorAll('#track-list li').length === 2);
    assert.equal(await page.locator('#artist-name').innerText(), 'Fixture ensemble');
    assert.equal(await page.locator('#album-name').innerText(), album);
    const art = await page.locator('#album-art').getAttribute('src');
    assert.match(art, /^\/static\/album-art\/[a-f0-9]{12}\.jpg$/);
    const image = await context.request.get(origin + art, { maxRedirects: 0 });
    assert.equal(image.status(), 200);
    assert.match(image.headers()['content-type'], /^image\/jpeg\b/);
    assert.ok(blockedCast > 0);
    assert.equal(await page.evaluate(() => Boolean(window.cast?.framework)), false);

    step('encoded MP3, MIME, byte range and missing files');
    const request = async (name, path, headers) => {
        const response = await context.request.get(origin + path, { headers, maxRedirects: 0 });
        trace.push({ event: 'http-check', name, status: response.status() });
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
    assert.equal(blockedOther, 0);
    assert.equal(trace.some((entry) => entry.event === 'page-error'), false);
}

(async () => {
    try {
        await check();
        console.log('Browser playback acceptance passed');
    } catch (error) {
        // Keep the CI trace useful without emitting Playwright's raw errors,
        // request URLs, browser console, screenshots, paths or fixture bytes.
        const kind = error.name === 'TimeoutError' ? 'timeout' :
            error instanceof assert.AssertionError ? 'assertion' : 'browser or I/O error';
        console.error(JSON.stringify({ failedStep: phase, kind, trace }, null, 2));
        process.exitCode = 1;
    } finally {
        await context?.close();
        await browser?.close();
    }
})();
