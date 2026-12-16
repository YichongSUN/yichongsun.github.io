import site from './generated.json' with { type: 'json' };

const encoder = new TextEncoder();
const text = 'text/plain; charset=utf-8';
const json = 'application/json; charset=utf-8';
const markdown = 'text/markdown; charset=utf-8';
const introDuration = 1400;

function bodySpeed(value) {
    const speed = Number(value);
    return Number.isFinite(speed) && speed > 0 ? Math.min(4, Math.max(0.5, speed)) : 1;
}

// Keep deadlines relative to the first frame so timer delays do not accumulate.
function animate(includeBody, speed) {
    const start = Date.now();
    let intro = 0;
    let body = 0;
    let timer;
    return new ReadableStream({
        start(controller) {
            function draw() {
                const elapsed = Date.now() - start;
                let chunk = '';
                while (intro < site.frames.length && site.frames[intro][0] <= elapsed) {
                    chunk += site.frames[intro++][1];
                }
                const bodyTime = (elapsed - introDuration) * speed;
                while (includeBody && body < site.bodyFrames.length && site.bodyFrames[body][0] <= bodyTime) {
                    chunk += site.bodyFrames[body++][1];
                }
                if (chunk) controller.enqueue(encoder.encode(chunk));
                if (elapsed >= introDuration && (!includeBody || body === site.bodyFrames.length)) {
                    controller.close();
                    return;
                }
                const next = site.frames[intro]?.[0] ??
                    introDuration + (includeBody ? site.bodyFrames[body][0] / speed : 0);
                timer = setTimeout(draw, Math.max(1, Math.ceil(next - elapsed)));
            }
            draw();
        },
        cancel() {
            clearTimeout(timer);
        }
    });
}

function respond(request, data, type = text) {
    return new Response(request.method === 'HEAD' ? null : data, {
        headers: {
            'Content-Type': type,
            'Cache-Control': 'private, no-store, no-transform',
            'Content-Encoding': 'identity',
            'Vary': 'User-Agent',
            'X-Content-Type-Options': 'nosniff'
        }
    });
}

export async function route(request, origin = fetch) {
    const url = new URL(request.url);
    const curl = /^curl\/\d/i.test(request.headers.get('User-Agent') || '');
    const path = url.pathname;
    if (!['GET', 'HEAD'].includes(request.method)) return origin(request);

    // A bare curl command starts with HTTP and does not follow a redirect.
    if (url.protocol === 'http:' && !(curl && path === '/')) {
        url.protocol = 'https:';
        return new Response(null, { status: 301, headers: {
            Location: url.href, Vary: 'User-Agent', 'Cache-Control': 'no-store'
        }});
    }
    if (path === '/llms.txt') return respond(request, site.markdown, markdown);
    if (path === '/api/profile') return respond(request, JSON.stringify(site.profile) + '\n', json);
    if (path === '/api/publications') return respond(request, JSON.stringify(site.publications) + '\n', json);
    if (path === '/plain') return respond(request, site.plain);
    if (path === '/papers') return respond(request, curl ? site.papers : site.plainPapers);
    if (path === '/readme') return respond(request, curl ? site.header + site.readme + site.contacts : site.plainReadme);
    if (path === '/demo' || (curl && path === '/')) {
        if (!curl) return respond(request, site.plainHeader);
        const play = request.method === 'GET' && url.searchParams.get('intro') !== '0' && site.frames.length;
        if (play) return respond(request, animate(path === '/', bodySpeed(url.searchParams.get('speed'))));
        const tail = path === '/' ? site.readme + site.papers + site.contacts : '';
        return respond(request, site.header + tail);
    }
    const response = await origin(request);
    const html = /^text\/html\b/i.test(response.headers.get('Content-Type') || '');
    if (path !== '/' && !html) return response;

    const headers = new Headers(response.headers);
    if (path === '/') headers.append('Vary', 'User-Agent');
    // Keep the public email links usable without injected decoding scripts.
    if (html) headers.append('Cache-Control', 'no-transform');
    return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

export default { fetch: request => route(request) };
