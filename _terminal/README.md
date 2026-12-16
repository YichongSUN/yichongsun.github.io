# Terminal portfolio

Edit the content in `../simple.html`. The build reads the site title, README paragraphs, recruitment note, ordered paper list, portrait, contacts and footer. It resolves links against `../CNAME`. Keep each paper in an `li` with one link and a `.venue` span. The generated JSON is bundled into the Worker and ignored by Git. The browser pages have no new runtime dependencies.

## Build and test

Run these commands here with Python 3.12 and Node 24 or newer.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 build.py
python3 -m unittest -v
node --test worker.test.mjs
npx --yes wrangler@4.173.1 deploy --dry-run
```

The 35-column, 20-row avatar in `profile1-web.json` contains Unicode blocks and RGB colours. Empty cells preserve the terminal background. To regenerate it from the original 1254 × 1254 pixel art, run `python3 encode_portrait.py /path/to/original.png > profile1-web.json`. The grid in the encoder follows the glasses, eyes and chin in this artwork. Only the encoded cells are checked in. If a different Simple photo has no matching avatar file, the build downsamples the photo. The browser, text links and profile API keep the original photo.

For the optional browser test, run `npm install --no-save --no-package-lock --prefix . playwright@1.66.0`, `npx playwright install chromium --only-shell` and `node --test browser.test.mjs`. This test serves the page from the checkout in an isolated browser context.

To see the animation locally, run `npx --yes wrangler@4.173.1 dev --local --ip 127.0.0.1 --port 8787 --upstream-protocol https`. In another terminal, use `curl -N http://127.0.0.1:8787/demo`. Use the port Wrangler prints if it changes. Stop the server with Ctrl+C.

## Deployment and verification

For an authorized manual release, activate the Python environment above and run `npx --yes wrangler@4.173.1 deploy` from this directory with a signed-in Wrangler session. Run `python3 verify_live.py` on Linux or macOS to compare the public streams with this build. The script records actual curl output and timing in three local asciicast files. It runs the commands without redirect flags or DNS overrides.

Manual runs of **Terminal portfolio** also run this check on a GitHub-hosted machine and keep the recordings for three days. With automatic deployment disabled, run it after publishing the matching Worker version.

1. Keep the existing GitHub Pages source, custom domain and HTTPS enforcement. To use a [Worker route](https://developers.cloudflare.com/workers/configuration/routing/routes/), activate the zone in Cloudflare, preserve all DNS records including mail and verification records, and proxy the apex to the existing Pages origin. Verify the edge certificate and use Full (strict) TLS. Review DNSSEC and any existing redirects before changing DNS.
2. The bare command starts over unencrypted HTTP. Only curl GET/HEAD on the root receives a direct HTTP response. The Worker redirects other HTTP page requests to HTTPS. A zone-wide [Always Use HTTPS](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/always-use-https/) rule or an earlier redirect would intercept the bare command. Preserve HTTPS redirects on all other hosts. Prefer the explicit HTTPS command on untrusted networks. Leave response buffering and cache overrides off for these routes.
3. Add repository secrets `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` with the [Worker deployment permissions](https://developers.cloudflare.com/workers/ci-cd/external-cicd/github-actions/) scoped to this account and zone. After approval, enable the repository variable `TERMINAL_DEPLOY=true` and run **Terminal portfolio** on `main`. The workflow only builds and tests until enabled. Subsequent changes to the Simple page and its inputs on main rebuild and deploy the Worker. GitHub Pages continues publishing the site independently.
4. Check the commands below from an actual terminal. A browser on the same URL must still display the original homepage. Repeat in both orders and inspect `Vary: User-Agent`. Check the Simple copy button, full-site navigation and video playback. To roll back, disable the variable, remove this Worker route and revert the Simple control if the endpoint is unavailable.

```sh
curl yichongsun.com
curl https://yichongsun.com
curl 'https://yichongsun.com/?speed=0.5'
curl 'https://yichongsun.com/?speed=2'
curl -N https://yichongsun.com/demo
curl 'https://yichongsun.com/?intro=0'
curl https://yichongsun.com/readme
curl https://yichongsun.com/papers
curl https://yichongsun.com/plain
curl https://yichongsun.com/llms.txt
curl https://yichongsun.com/api/profile
curl https://yichongsun.com/api/publications
```

The opening lasts 1.4 seconds. The root then types short groups of words and pauses when the portrait is complete. The `speed` multiplier affects only the body. Positive values are limited to 0.5 through 4, with 1 as the default. Use `?intro=0` for instant output or `/readme` for a static view with the portrait.

The 80-column animation reserves ten rows and never clears the screen or hides the cursor. Use a UTF-8 terminal with 80 columns and at least 14 rows. In terminals with OSC 8 support the name opens the portrait and the paper numbers open the articles. Use `/plain` for pipes or narrower windows. [curl -N](https://curl.se/docs/manpage.html#-N) disables client-side output buffering. An upstream proxy may still coalesce frames. The wildcard route also handles normal website requests, so check total traffic against the [Workers Free limits](https://developers.cloudflare.com/workers/platform/pricing/).
