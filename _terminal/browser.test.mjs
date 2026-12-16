// Optional, local Playwright checks. All requests are fulfilled from this checkout.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { chromium } from 'playwright';

const pages = {
    '/simple.html': 'text/html',
    '/assets/css/simple.css': 'text/css',
    '/assets/js/simple.js': 'text/javascript',
    '/assets/js/theme.js': 'text/javascript',
    '/assets/images/profile1-web.jpg': 'image/jpeg'
};
const url = 'https://localhost/simple.html';

test('Simple header, clipboard and existing views', async t => {
    const browser = await chromium.launch();
    t.after(() => browser.close());
    async function open(options) {
        const context = await browser.newContext({ ...options, permissions: ['clipboard-read', 'clipboard-write'] });
        await context.route('**/*', async route => {
            const target = new URL(route.request().url());
            if (target.host !== 'localhost' || !Object.hasOwn(pages, target.pathname)) return route.abort();
            const file = new URL('..' + target.pathname, import.meta.url);
            await route.fulfill({ body: await readFile(file), contentType: pages[target.pathname] + (target.pathname.endsWith('.jpg') ? '' : '; charset=utf-8') });
        });
        const page = await context.newPage();
        await page.goto(url);
        return page;
    }

    for (const [width, touch] of [[1280, false], [390, true], [320, true]]) {
        const page = await open({
            viewport: { width, height: 800 }, isMobile: touch, hasTouch: touch,
            colorScheme: touch ? 'dark' : 'light'
        });
        const command = page.locator('#terminalCommand button');
        const feedback = page.getByRole('status');
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        const box = await command.boundingBox();
        assert.ok(box.x >= 0 && box.x + box.width <= width && (!touch || box.height >= 44));
        if (touch) {
            await command.tap({ position: { x: 5, y: 10 } });
        } else {
            for (let i = 0; i < 6; i++) await page.keyboard.press('Tab');
            assert.ok(await command.evaluate(el => el.matches(':focus-visible')));
            await page.clock.install({ time: new Date(0) });
            await page.clock.pauseAt(new Date(1000));
            await page.keyboard.press('Enter');
        }
        await page.getByText('Copied!', { exact: true }).waitFor();
        assert.equal(await page.evaluate(() => navigator.clipboard.readText()), 'curl yichongsun.com');
        assert.ok(await command.locator('.terminal-copy-done').isVisible());
        if (!touch) {
            await page.clock.runFor(1499);
            assert.equal(await feedback.textContent(), 'Copied!');
            await page.clock.runFor(1);
            assert.equal(await feedback.textContent(), '');
            await page.clock.resume();
        }
        await page.locator('header a[href="#papers"]').click();
        assert.equal(await page.locator('h1').innerText(), 'SELECTED PAPERS');
        assert.equal(await page.locator('aside').isVisible(), false);
        await page.goBack();
        await page.locator('aside').waitFor();
        assert.equal(await page.locator('h1').innerText(), 'README');
        await page.locator('#themeToggle').click();
        await page.reload();
        assert.equal(await page.locator('html').getAttribute('data-theme'), touch ? 'light' : 'dark');
        await page.context().close();
    }
    const plain = await open({ javaScriptEnabled: false });
    assert.equal(await plain.locator('#terminalCommand').isVisible(), false);
    assert.equal(await plain.locator('.view:visible').count(), 2);
});
