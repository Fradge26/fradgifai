# Browser playback acceptance

The **Run browser playback acceptance tests** step in Runtime checks invokes
`bash tests/browser/run-ci.sh` on the candidate checkout. It extends the
workflow's `fradgifai-ci:<sha>` image, which supplies Ubuntu 26.04, the locked
Python environment and FFmpeg 8.0.1-3ubuntu2. Browser-only dependencies are
Gunicorn 23.0.0 from PyPI, Apache and system libraries from Ubuntu, and
`playwright-core@1.61.0` from npm. The Playwright package's browser manifest
pins the Chromium headless shell revision. Dependency installation and the
Chromium download occur during image build.

The test container starts without external networking, as an unprivileged
user with a read-only checkout. Apache listens on loopback and serves
`/media/` from a generated library. It proxies application and static routes
to Gunicorn on a separate loopback listener. This exercises the provisional
Gunicorn and Apache serving stack. Hosted gateway and release-stack
verification are covered by their own tickets.

The harness rebuilds the search index through the Flask CLI. It checks
anonymous entry, search, filtering and album selection, browser-visible tags
and artwork, and MP3 response bytes, MIME type, byte ranges and missing-file
responses. Chromium drives playback through the normal player controls and
reads native audio state to verify playback, pause, seek, volume, skip and
auto-advance. It compares the downloaded track with the bytes from Apache.
Chromium blocks the Google Cast loader and all other external requests.
Unexpected external requests fail the acceptance run.

A browser failure records a scrubbed JSON trace in the CI step log with the
failed check, failure category and up to 80 recent events. Album details and
artwork have their own response categories. Browser exceptions are reported
using a fixed set of categories. Polling for rendered artwork and native
audio state runs in the harness with the player's content security policy active.
The trace excludes raw URLs, query strings, console output, raw exceptions,
request headers and bodies, screenshots and downloads. Per-run state,
including server diagnostics and browser downloads, is disposable. No
production media, credentials, gateway services or Cast receivers are needed.
