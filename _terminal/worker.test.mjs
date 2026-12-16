import test from 'node:test';
import assert from 'node:assert/strict';
import site from './generated.json' with { type: 'json' };
import { route } from './worker.mjs';

const browser = 'Mozilla/5.0';
const curl = 'curl/8.7.1';
function get(path, agent = curl, method = 'GET') {
    const request = new Request(new URL(path, site.profile.source), {
        method, headers: { 'User-Agent': agent }
    });
    return route(request, req => new Response(req.method + ' ' + new URL(req.url).pathname, {
        headers: { 'Vary': 'Accept-Encoding', 'Content-Type': 'text/html' }
    }));
}

test('browser and curl responses stay separate in either order', async () => {
    for (const agent of [curl, browser, 'robot-curl/8.0', '', curl]) {
        const res = await get('/?intro=0', agent);
        assert.match(res.headers.get('vary'), /User-Agent/i);
        if (agent === curl) {
            assert.match(res.headers.get('cache-control'), /no-store/);
            assert.equal(await res.text(), site.header + site.readme + site.papers + site.contacts);
        } else {
            assert.match(res.headers.get('vary'), /Accept-Encoding/i);
            assert.equal(await res.text(), 'GET /');
        }
    }
});

test('existing resources and non-GET methods go to Pages', async () => {
    for (const path of ['/index.html', '/simple.html', '/assets/css/simple.css', '/robots.txt', '/other']) {
        assert.equal(await (await get(path)).text(), 'GET ' + path);
    }
    assert.equal(await (await get('/', curl, 'POST')).text(), 'POST /');
});

test('Pages HTML preserves its cache lifetime and original email links', async () => {
    for (const path of ['/', '/simple.html']) {
        const request = new Request(new URL(path, site.profile.source));
        const body = '<a href="mailto:public@example.org">Email</a>';
        const res = await route(request, () => new Response(body, {
            headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'max-age=600' }
        }));
        assert.equal(res.headers.get('cache-control'), 'max-age=600, no-transform');
        assert.equal(await res.text(), body);
    }
});

test('only bare HTTP curl on the root bypasses HTTPS redirection', async () => {
    const root = 'http://yichongsun.com/?intro=0';
    assert.equal((await get(root)).status, 200);
    const redirect = await get(root, browser);
    assert.equal(redirect.status, 301);
    assert.equal(redirect.headers.get('location'), root.replace('http:', 'https:'));
    assert.equal((await get('http://yichongsun.com/plain')).status, 301);
});

test('text, markdown and JSON are clean with the correct media types', async () => {
    for (const [url, type, key] of [
        ['/plain', 'text/plain', 'plain'], ['/llms.txt', 'text/markdown', 'markdown'],
        ['/api/profile', 'application/json', 'profile'], ['/api/publications', 'application/json', 'publications']
    ]) {
        for (const agent of [browser, curl]) {
            const res = await get(url, agent);
            assert.equal(res.headers.get('content-type'), type + '; charset=utf-8');
            assert.equal(res.headers.get('x-content-type-options'), 'nosniff');
            const body = await res.text();
            assert.ok(!body.includes('\x1b'));
            assert.deepEqual(type === 'application/json' ? JSON.parse(body) : body, site[key]);
        }
    }
});

test('section routes, static demo and HEAD do not start an animation', async () => {
    assert.equal(await (await get('/demo?intro=0')).text(), site.header);
    assert.equal(await (await get('/papers')).text(), site.papers);
    assert.equal(await (await get('/readme')).text(), site.header + site.readme + site.contacts);
    for (const url of ['/demo', '/papers', '/readme']) {
        assert.ok(!(await (await get(url, browser)).text()).includes('\x1b'));
    }
    for (const url of ['/', '/demo', '/api/profile']) {
        assert.equal((await get(url, curl, 'HEAD')).body, null);
    }
});

test('curl streams the same opening, then types the full body at the requested pace', async () => {
    const intro = site.frames.map(([, chunk]) => chunk).join('');
    const body = site.bodyFrames.map(([, chunk]) => chunk).join('');
    const duration = site.bodyFrames.at(-1)[0];
    await Promise.all([
        ['http://yichongsun.com/', 1], ['/?speed=2', 2], ['/?speed=bad', 1],
        ['/?speed=99', 4], ['/demo?speed=2', 0]
    ].map(async ([url, speed]) => {
        const res = await get(url);
        assert.match(res.headers.get('cache-control'), /no-transform/);
        const chunks = [];
        const start = performance.now();
        let bytes = 0;
        let introEnd = 0;
        let updates = 0;
        for await (const chunk of res.body) {
            bytes += chunk.length;
            chunks.push(Buffer.from(chunk));
            if (bytes > Buffer.byteLength(intro)) {
                if (!updates) introEnd = performance.now() - start;
                updates++;
            }
        }
        const elapsed = performance.now() - start;
        assert.ok(chunks.length > 15);
        assert.ok(Math.abs((speed ? introEnd : elapsed) - 1400) <= 100);
        if (speed) {
            assert.ok(updates > 30);
            assert.ok(Math.abs(elapsed - 1400 - duration / speed) < 200, elapsed + 'ms');
        }
        assert.equal(Buffer.concat(chunks).toString(), intro + (speed ? body : ''));
    }));
});

test('an interrupted stream cancels its pending frame timer', async () => {
    const reader = (await get('/demo')).body.getReader();
    assert.ok((await reader.read()).value.byteLength > 0);
    await reader.cancel();
    assert.equal((await reader.read()).done, true);

    const portfolio = (await get('/')).body.getReader();
    const decoder = new TextDecoder();
    while (true) {
        const { value, done } = await portfolio.read();
        assert.ok(!done);
        if (decoder.decode(value).includes('README')) break;
    }
    await portfolio.cancel();
    assert.equal((await portfolio.read()).done, true);
});
