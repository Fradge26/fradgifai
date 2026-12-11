# Backend regression baseline

The Runtime checks workflow is the execution environment for issue #2. It installs the locked development dependencies and FFmpeg Ubuntu package `7:8.0.1-3ubuntu2`, then runs pytest twice in fresh Ubuntu 26.04 containers. Each execution has external networking disabled and mounts the checkout read-only. The existing dev-session check uses loopback inside the container.

The versioned input is [the fixture generator](../tests/generate_fixtures.py). It uses FFmpeg's `libmp3lame` encoder for short sine tones and ID3 tags, Pillow for solid-color JPEGs, and Mutagen to attach an embedded JPEG. Album paths and filenames include spaces, Unicode, URL-special characters, and mixed-case extensions. The suite generates fixtures in pytest's temporary directory and copies them into per-test state. To inspect the fixtures with the same locked environment and FFmpeg, run `python tests/generate_fixtures.py /tmp/new-fradgifai-fixtures` using a destination that does not exist.

The Flask test client exercises clean startup, the search page and its catalog, repeated rebuilds, homepage and track ordering, album metadata and artwork, invalid paths, and missing media. It also checks that retired routes and representative removed assets return `404`, and that the shared navigation markup omits both retired links. The runtime tests cover startup path overrides and isolation between development sessions. Mobile menu interaction, Apache media listings, and browser playback remain smoke checks for the deployed development build.

The catalogue regression tests cover lowercase, uppercase and mixed-case MP3 extensions. Albums with lowercase MP3 files keep their existing metadata source. Newly discovered albums use the same metadata and error handling as existing albums.

The album search regression test checks that a catalog path containing quotes, angle brackets, Unicode, and URL-special characters reaches the player and album details after one round of query encoding. For the browser smoke check, serve a synthetic catalog with more than ten rows and include those characters in the artist, album, year, and path fields. Verify that the visible metadata displays literally, the search matches visible metadata and the hidden path, and the artist and year headers sort the rows. Click Play after filtering and again after changing pages. In each case, check that the player opens the selected album and that decoding the `path` query parameter yields the original catalog path.

The album details regression tests check the original filename casing, track duration, album metadata, and default JPEG artwork for a direct request to an uppercase-only MP3 album. They also check that malformed tracks with case-variant extensions and track symlinks resolving outside the library are skipped while valid lowercase tracks remain available. If no tracks survive filtering, the endpoint returns HTTP 404 with `{"error": "No playable tracks found"}`.

The missing-album regression test checks that the album details endpoint returns HTTP 404 with the generic JSON body `{"error": "Album not found"}`.

CI runs `python -P -m coverage run --branch --source=flask_app -m pytest -o addopts= -p no:cacheprovider` followed by `python -P -m coverage report` on each pass. The log reports statements, missing lines, branch counts, partial branches, and missing line and branch locations. Coverage measures the pytest process, so the inherited subprocess checks do not contribute their application execution to these totals. [Coverage.py 7.13.5 release files](https://pypi.org/project/coverage/7.13.5/#files)

## Anonymous gateway verification for #86

| Acceptance criterion | Application evidence | Hosted Ops verification |
| --- | --- | --- |
| Anonymous landing and challenge | The Flask homepage serves the library interface behind the gateway. Challenge issuance and validation are gateway responsibilities under the [access policy](access-policy.md). | Verify the minimal public landing and self-hosted challenge, absence of CAPTCHA or fingerprinting services, server-side expiry, concurrent replay rejection, cookie signing and validation, and fail-closed operation. |
| Protected browsing and media | Existing Flask checks exercise the homepage, search, Latest Media, catalog, artwork and viewers. The HTTP catalog rebuild route returns 410 and CI exercises `rebuild-search` through the Flask CLI. Flask catalog and artwork responses are private and no-store. | Verify the protected route inventory, including alternate URLs, directory listings, media bytes, origin isolation, cache handling and access to the operator CLI. |
| Playback and seeking | Existing video regression tests verify the generated media URL, HTTP 206 with the expected bytes and range headers, and FFmpeg seeking through a synthetic loopback media server. | Exercise browser browse-to-play and seeking after gateway entry. Verify normal use under the configured request, concurrency and bandwidth limits. |
| Filesystem policy | New regressions exercise links at a library root, album directories and tracks, Latest Media inputs, artwork sources and cache paths, and default static delivery. Existing tests cover search scanning and video/PDF viewer containment. Flask rejects links below the resolved media root. The default legacy catalog still permits its documented operator-managed symlinks. | Verify the equivalent policy for direct static and media delivery, including Apache aliases and directory listing behavior, against the active hosted configuration. |
| Location and log privacy | Existing retired-route checks and a synthetic DNS mock cover the removed location route. New diagnostics checks use synthetic request data and a disposable session log. Album diagnostics omit metadata and raw exceptions. Flask's unexpected-error log is generic, and the disposable development server suppresses its request log. | Inspect synthetic proxy, gateway and origin logs and verify redaction and retention together. Confirm that retained records cannot reconstruct individual listening histories. The checked-in Apache files are historical references. |

Source review confirmed the retired location route and lookup are absent from the Flask application. CI run `48681902210` (attempt 1) failed for candidate `1f3c876`. The run traceback was unavailable. Source inspection identified a setup error in the dangling artwork cache link regression. The fallback artwork request leaves the cache absent, so creating `generated/art` without its parent raises `FileNotFoundError` before the symlink assertions. The test now creates the parent directory as part of its setup.

Application regression results for the repair are pending CI. The existing runtime workflow runs the coverage and pytest commands above twice with external networking disabled. No hosted requests or production data are required by these tests. Hosted results remain pending Ops evidence.

The owner administration tests use a synthetic WSGI ingress and test-only
signing key. They cover owner admission, spoofed HTTP identity, anonymous
cookies, missing or invalid CSRF, expired and tampered sessions, audit outcomes,
and snapshot preservation after a failed rebuild. Hosted validation must
exercise the actual Ops proxy, private origin routing and audit destination.
