const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');

async function disclosureState(session) {
    const { root } = await session.send('DOM.getDocument');
    const { nodeId } = await session.send('DOM.querySelector', {
        nodeId: root.nodeId, selector: '.request-row summary',
    });
    const { nodes } = await session.send('Accessibility.getPartialAXTree', { nodeId });
    return nodes[0].properties.find(property => property.name === 'expanded')?.value.value;
}

module.exports = async function checkRequestRows(browser, origin, step) {
    step('render request fixtures');
    const pages = JSON.parse(execFileSync('/opt/venv/bin/python', ['tests/browser/request_pages.py']));
    step('Requests has no underline after navbar navigation');
    const navigation = await browser.newPage();
    await navigation.route(origin + '/requests/availability', route => route.fulfill({ status: 204 }));
    await navigation.route(origin + '/requests/', route => route.fulfill({
        contentType: 'text/html', body: pages['/requests/'],
    }));
    await navigation.goto(origin + '/static/autoindex/header.html');
    await navigation.locator('.navbar-requests').click();
    await navigation.waitForURL(origin + '/requests/');
    const current = navigation.locator('.navbar-requests[aria-current="page"]');
    assert.equal(await current.evaluate(link => getComputedStyle(link).textDecorationLine), 'none');
    await navigation.close();

    for (const [path, body] of Object.entries(pages)) {
        const owner = path.startsWith('/admin/');
        const page = await browser.newPage({ javaScriptEnabled: owner, hasTouch: true });
        page.setDefaultTimeout(5000);
        await page.route('**/*', route => {
            const url = new URL(route.request().url());
            if (url.origin !== origin) return route.abort();
            if (url.pathname === path) return route.fulfill({ contentType: 'text/html', body });
            return route.continue();
        });
        await page.goto(origin + path);
        const rows = page.locator('.request-row');
        const first = rows.first();
        const summary = first.locator('summary');
        assert.equal(await page.locator('details[open]').count(), 0);
        for (const width of [320, 375, 768, 1024, 1440]) {
            step(`request disclosures ${path} at ${width}px`);
            await page.setViewportSize({ width, height: 800 });
            assert.equal(await summary.locator('.request-category').isVisible(), width >= 640);
            assert.equal(await summary.locator('.request-date').isVisible(), width >= 960);
            assert.equal(await summary.locator('.request-votes').isVisible(), !owner || width >= 960);
            assert.ok(await rows.evaluateAll(items => items.every(item => {
                const heading = item.querySelector('summary');
                return heading.offsetHeight >= 44 && heading.scrollWidth <= heading.clientWidth &&
                    item.querySelector('.request-title').clientWidth > 0;
            })));
            await summary.press('Enter');
            assert.ok(await summary.evaluate(node => node.matches(':focus-visible') &&
                getComputedStyle(node).outlineStyle !== 'none'));
            assert.ok(await first.locator('.request-body').isVisible());
            assert.ok(await page.evaluate(() =>
                document.documentElement.scrollWidth <= document.documentElement.clientWidth));
            await summary.press('Space');
            assert.equal(await first.locator('.request-body').isVisible(), false);
        }

        const session = await page.context().newCDPSession(page);
        assert.equal(await disclosureState(session), false);
        await summary.tap();
        assert.equal(await disclosureState(session), true);
        await rows.nth(1).locator('summary').tap();
        assert.equal(await page.locator('details[open]').count(), 2);
        if (owner) {
            step('retain unsaved owner edits and confirm moderation');
            const response = first.locator('textarea');
            await response.fill('Unsaved reply');
            await summary.click();
            await summary.click();
            assert.equal(await response.inputValue(), 'Unsaved reply');
            let prompt;
            page.once('dialog', dialog => {
                prompt = dialog.message();
                return dialog.dismiss();
            });
            await first.locator('[data-status="approved"]').click();
            assert.match(prompt, /Discard unsaved details/);
        } else {
            step('public voting and fragment navigation without scripts');
            assert.ok(await first.locator('form button').isVisible());
            const target = rows.last().locator('.request-body');
            await page.goto(origin + path + '#' + await target.getAttribute('id'));
            await target.waitFor({ state: 'visible' });
        }
        await page.close();
    }
};
