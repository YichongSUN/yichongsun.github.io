import site from './generated.json' with { type: 'json' };

const encoder = new TextEncoder();
const text = 'text/plain; charset=utf-8';
const json = 'application/json; charset=utf-8';
const markdown = 'text/markdown; charset=utf-8';

// Keep a fixed deadline even if the edge timer or a slow reader misses a frame.
function animate(tail) {
    const start = Date.now();
    let index = 0;
    let timer;
    return new ReadableStream({
        start(controller) {
            function draw() {
                const elapsed = Date.now() - start;
                let chunk = '';
                while (index < site.frames.length && site.frames[index][0] <= elapsed) {
                    chunk += site.frames[index++][1];
                }
                if (elapsed >= 1400) {
                    if (chunk || tail) controller.enqueue(encoder.encode(chunk + tail));
                    controller.close();
                    return;
                }
                if (chunk) controller.enqueue(encoder.encode(chunk));
                const next = site.frames[index]?.[0] ?? 1400;
                timer = setTimeout(draw, Math.max(1, next - elapsed));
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
        const tail = path === '/' ? site.readme + site.papers + site.contacts : '';
        const play = request.method === 'GET' && url.searchParams.get('intro') !== '0' && site.frames.length;
        return respond(request, play ? animate(tail) : site.header + tail);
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
