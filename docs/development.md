# Development environment and delivery proposal

## Target platform and tooling

| Area | Decision |
| --- | --- |
| Infrastructure | Proxmox VE 9.2. Autonomous coding agents run in isolated Ubuntu 26.04 LTS VMs. Application instances run in separate unprivileged Ubuntu 26.04 LTS LXCs. `fradgifai-ops` owns provisioning, guest configuration, media mounts, networking and deployment. Agent VMs use synthetic data and have no Proxmox management credentials, access to deployment LXCs, or production mounts. |
| Python | Python 3.14 is the minimum and the initial reference runtime. Evaluate 3.15 on Ubuntu and prefer it if the full dependency, test and hosting stack works with a maintainable install and upgrade path. Keep 3.14 as the compatibility floor and fallback. |
| Python tooling | Prefer uv for interpreter and environment management, dependency resolution and build inputs. Use `pyproject.toml` and a checked-in `uv.lock`, with development tools in a separate dependency group. Use pytest for backend tests and Ruff for lint and formatting checks. |
| Application | Retain Flask, Jinja and the current frontend architecture. Evaluate the WSGI serving process separately from the app and the Apache media URL contract. |
| Legacy Mode | Keep the baseline-derived interface available alongside the evolving interface. Establish secured Legacy Mode and its regression suite before substantial frontend redesign. See the [architecture proposal](architecture.md#legacy-mode-architecture-proposal). |
| Browser and media | Use Playwright with its pinned Chromium revision and generate synthetic media with a pinned FFmpeg build. Windows-native development is optional and outside the release gate. |

## Ubuntu 26.04 development bootstrap

Run these commands from the checkout root in an approved disposable Ubuntu 26.04 LTS guest with Bash and the `curl`, `ca-certificates` and `zlib1g` packages installed. The first install needs access to Astral's releases and managed Python downloads, and to PyPI.

```bash
set -o pipefail
curl -fsSL https://astral.sh/uv/0.13.13/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv python install "$(cat .python-version)"
uv sync --locked
```

The project supports Python 3.14 and later. The reference bootstrap pins Python 3.14.4 and uv 0.13.13. CI checks the lock with `uv sync --locked`. For deliberate dependency changes, regenerate the lock using `uv lock` and review both dependency inputs together. For a runtime-only environment use `uv sync --locked --no-dev`.

Before running pytest, install the Ubuntu 26.04 package `ffmpeg=7:8.0.1-3ubuntu2` and make it available on `PATH`. The two-session test uses the generated media library, whose fixture requires `ffmpeg -version` to report `8.0.1-3ubuntu2`.

```bash
uv run --locked python -m pytest
uv run --locked ruff check
uv run --locked ruff format --check
```

Use the module invocation above locally and in CI. Pytest adds the checkout root to its import path for either entry point. The runtime CI job runs inside an Ubuntu 26.04 Docker container with a read-only checkout, disables pytest's cache provider and uses writable temporary locations for the virtual environment and test state. The two-session test requires IPv4 loopback sockets.

The Ruff commands cover the full checkout. At the issue #1 baseline, `develop` reported 35 lint violations and seven files needing formatting. The current checkout reports 31 inherited violations and five files with inherited formatting debt. The runtime CI job gates the locked install and runtime regression tests. Repository-wide Ruff gating is part of the proposed build checks.

### Isolated sessions

Start `uv run --locked python -m flask_app.dev_session` in each of two terminals. Each process prints its scratch directory and an OS-assigned loopback port. Put synthetic media under the printed directory's `media/`. For example, place synthetic MP3s under `media/music/Example Album/`. In the rebuild command's terminal, set `FRADGIFAI_MEDIA_DIR` to the printed session's `media/` and `FRADGIFAI_SEARCH_INDEX_PATH` to its `catalog/search.json`. Run the command below, then open `/search` on the session's address.

### Music root migration

Mount only the sorted library read-only at `$FRADGIFAI_MEDIA_DIR/music`.
Keep downloads and staging directories outside the served tree. Update the
protected Apache alias and deployment checks together with the application.
Rebuild search after switching roots. Album paths stay relative to the library.
Old direct URLs under `/media/music/complete/` need updating. To roll back,
restore the old mount, alias, checks and application together and rebuild search.

### Global Search rebuild

```sh
uv run --locked --no-dev python -m flask --app flask_app.main:app rebuild-search
```

For the hourly schedule, `fradgifai-ops` runs this command under the
application service identity with a read-only media mount. Give the service
write access to the directory containing `FRADGIFAI_SEARCH_INDEX_PATH`. Run
the command once after mounting the libraries and before exposing Search.
Check the command exit code and group counts each run. A failed rebuild keeps
the previous snapshot, and a parallel rebuild exits without publishing.
Search rebuilds skip filenames and directory names that cannot be UTF-8
encoded. Rebuild once after updating to remove any such paths from an existing
snapshot.
Keep the index directory outside the web server's static and media aliases.
Verify access to `/search`, `/music/search`, and
`/static/json/albums.json` through the existing gateway before hosted rollout.
Do not run the inherited cron script.

Stop each process with Ctrl+C or SIGTERM. Normal shutdown removes its scratch directory and releases its port. If abruptly killed, remove the specific printed scratch directory after confirming the process has exited. The worktree's `.venv` and uv's dependency cache can be reused. Remove the worktree's `.venv` to reset the environment.

The session launcher isolates application state by creating fresh paths. Processes under the same OS identity can access files that identity owns. Separate VM or OS identities provide isolation from other processes acting outside the launcher.

### Runtime and public assets

| Component | Source and serving contract |
| --- | --- |
| Python runtime | PyPI packages declared in `pyproject.toml`. Flask provides WSGI and Jinja rendering, Mutagen reads tags and durations and Pillow processes JPEGs. Ruff and pytest are development tools. |
| HTML and application frontend | `flask_app/templates/`, first-party scripts in `static/js/`, styles in `static/css/`, and checked-in images and icons under `static/`. Flask serves public assets at `/static/`. |
| Vendored browser assets | Howler 2.2.3, jQuery 3.7.1 and DataTables 2.1.8, including the checked-in DataTables CSS. Versions come from the vendored files. |
| Stylesheet sources | `scss/homepage.scss` depends on Sass and Bulma. Serve the checked-in CSS directly. The Sass and Bulma versions used to regenerate it remain unspecified. |
| Remote browser resources | The music player loads the Google Cast sender script from an external host. |
| State and media | See the path table below. Apache historically served the media and directory listings under `/media/`. The session launcher serves Flask routes, catalog and artwork. Browser playback still needs a same-origin local media server. |

Paths are read when the app imports. Use absolute overrides for direct Flask or WSGI launches. Relative overrides resolve against the launch directory. Without an override, the app uses these inherited disk locations.

| Variable | Default | Browser contract |
| --- | --- | --- |
| `FRADGIFAI_MEDIA_DIR` | `media/` | Homepage links retain the `media/` prefix. Music stays under `music/` within the root. Configure the HTTP media server for the same media root. |
| `FRADGIFAI_SEARCH_INDEX_PATH` | `.fradgifai-state/search.json` | Private snapshot used by `/search` and the Music Search JSON endpoint. |
| `FRADGIFAI_CATALOG_PATH` | `static/json/albums.json` | Read-only fallback for `/static/json/albums.json` until the first successful Global Search rebuild. |
| `FRADGIFAI_ART_DIR` | `static/album-art/` | Flask serves generated JPEGs at `/static/album-art/<name>.jpg`. The bundled default artwork keeps its existing URL. |

Set paths before startup and use a fresh process for each configuration. The legacy catalog fallback supports operator-managed file and directory symlinks at its default path. An explicit legacy catalog override must have a symlink-free path. The new index requires a private, symlink-free path. The inherited `GET /music/album_list` returns 410. Use the rebuild command above.

Flask applies the configured catalog and artwork paths across equivalent static URLs, including when the session file is missing. Other static URLs through symlinks return 404 in every configuration. Flask sends catalog and artwork responses with private, no-store caching. The bundled default artwork remains available at its existing URL. Use regular artwork files under the configured directory. Generated artwork uses the existing 12-character hash filenames and is replaced atomically. To roll back overrides, stop the process, unset the variables and restart. A deployment that maps `/static/` directly in Apache needs an explicit routing decision before enabling catalog or artwork overrides.

## Proposed isolated environment

Use versioned Ubuntu 26.04 LTS VM images for agent sessions and build verification. Expose documented commands for bootstrap, seed, test, browser, benchmark and build from each checkout. Validate the hosting candidates in disposable unprivileged Ubuntu 26.04 LXCs with synthetic data. Have ops provide the guests or record the checks that need its involvement. The inherited Apache settings are references for observable behavior.

| Concern | Proposed design |
| --- | --- |
| Work isolation | One Git worktree per ticket and unique scratch paths, loopback ports and browser contexts per run within the agent VMs. Build from a read-only source snapshot. Provide idempotent setup and scoped cleanup. Verify simultaneous runs cannot read or overwrite each other's state. Application LXCs run under an unprivileged container mapping and dedicated service identities, with independently scoped writable state and read-only source media where required. |
| Media fixtures | Use pinned FFmpeg to generate short distinguishable MP3 tones with deterministic ID3 tags. Add Unicode, spaces, URL metacharacters permitted by the host, duplicate names across albums, missing/invalid tags, multi-disc folders, first-folder JPEG, embedded art and corrupt media. Generate small images and dummy movie, TV and sheet entries. Standard fixture sizes should support fast smoke tests and separately configurable benchmark runs. |
| Disposable state | Per test or run, supply a temporary media root, catalog and artwork cache. Use the configurable paths above for characterization and regression tests. No database service is needed today. If an approved ticket introduces a database, add isolated per-run instances or temporary DB files using the production engine/version where relevant, seed through migrations and verify clean reset and upgrade from a previous schema. |
| HTTP parity | Use a loopback-only Apache frontend for browser checks, with the Flask app and `/media/` on the same origin. Verify Range handling, media MIME types, encoded paths and errors across both components. Cover autoindex only if the owner retains it. |
| External services | Deny external egress during tests after dependency bootstrap. Block the Cast loader during browser playback checks. Fresh browser contexts and blocked service workers make routing interception predictable. [Playwright network interception](https://playwright.dev/python/docs/network) |
| Dependencies and builds | Pin the uv version and interpreter patch version used by each build. Resolve direct and transitive dependencies through `uv.lock` and use `uv sync --locked` for setup and `uv sync --locked --no-dev` for the runtime environment. Record Ubuntu image and system package inputs, including FFmpeg and Chromium libraries, and the matching Chromium revision. Inventory vendored assets. Build a versioned artifact from a clean commit with an inventory and digest. Compare builds from identical inputs and record any provenance-only differences. Keep generated catalog, caches, logs, media and dev credentials out of artifacts. [uv locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/) |

## WSGI hosting evaluation

| Criterion | Apache with mod_wsgi daemon mode | Gunicorn behind Apache |
| --- | --- | --- |
| Python independence | mod_wsgi is built against a specific Python installation. Its virtual environment must use that installation. Check distro package availability for 3.14 and whether 3.15 would require a separately built and patched module. [mod_wsgi virtual environments](https://modwsgi.readthedocs.io/en/master/user-guides/virtual-environments.html) | Gunicorn runs under the app's locked interpreter independently of Apache. Verify availability and updates for the chosen interpreter and all dependencies. |
| Deployment simplicity | Apache manages WSGI daemon processes and media in one service. Python changes can require a matching module build and Apache restart. | Adds a Gunicorn service and an Apache proxy configuration. App worker restarts and Python upgrades can be handled separately from Apache. |
| Security | Run Flask in a dedicated unprivileged daemon process and verify file permissions and error handling. The media alias requires its own access checks in either design. | Run Gunicorn under a dedicated identity on a permissioned Unix socket or a loopback-only listener. Verify socket permissions or peer restrictions and which forwarded headers Apache sets and Flask trusts. [Gunicorn deployment guidance](https://gunicorn.org/deploy/) |
| Media delivery | Apache serves authorised media directly under `/media/`. Verify same-origin playback, Range requests, MIME types, path encoding and access policy. | Apache keeps the same media role. Proxy Flask routes only and verify aliases cannot bypass the approved policy or be shadowed by proxy rules. |

Gunicorn behind Apache is the provisional preference because the app can change Python independently of Apache. Retaining mod_wsgi in daemon mode remains viable if the matching package and upgrade path are straightforward and the single-service setup wins in practice. Before choosing, compare clean installs, start/restart, readiness, logs, proxy or process trust, file permissions, media behavior and rollback in disposable guests. Prove locked resolution and install on Python 3.14 and 3.15, including native dependencies, pytest, Ruff, Playwright and the Chromium/FFmpeg playback path. Prefer 3.15 if it passes without unsupported packages, a bespoke interpreter or module maintenance, or special LXC privileges. Record the evidence and any blocker. [Python 3.15 release schedule](https://peps.python.org/pep-0790/) · [Playwright system requirements](https://playwright.dev/python/docs/intro)

## Test and regression layers

- Backend tests use pytest with a disposable Flask test client and synthetic state. Exercise route contracts, generated data and rebuild behavior, album path validation, representative failures, artwork variants and homepage selection. Parallel rebuild and read tests should enforce consistent catalog snapshots after the writer is fixed. Track Python line and branch coverage. Run `ruff check` and `ruff format --check` in development and CI. [Flask test client](https://flask.palletsprojects.com/en/stable/testing/)
- Browser tests start the local HTTP stack and use pinned Playwright Chromium. Verify fresh search after seeding, filtering, selecting an album, showing metadata, and track URL and download behavior. Drive a real user gesture and assert audio actually plays and advances, can pause, seek, change volume and skip. Check end-of-album behavior, media errors and range responses. Assert audio state or events as well as UI labels.
- Cast is a secondary feature with known reliability limitations. Keep its regression harness, repairs and signed media URL evaluation in separate P2 tickets. Preserve the existing implementation where practical. A hosted release can disable Cast if receivers cannot fetch protected media. Document availability and direct listeners to browser playback.
- Run fast deterministic tests for each PR. On `develop`, also run the full browser suite and record benchmark trends for increasing fixture sizes. Preserve test reports and scrubbed failure traces. Add a failing regression test for each resolved defect when practical. Establish meaningful coverage and latency targets from repeated fixture runs and the intended library size.

## Proposed nightly and release gates

Use the branch workflow in [AGENTS.md](../AGENTS.md). A PR check builds and tests its candidate without deployment privileges. A successful `develop` build produces an immutable artifact identified by commit and digest. The trusted external consumer verifies provenance and selects eligible builds for `dev.fradgifai.com`. A stable candidate from `master` requires recorded human approval and successful checks for that artifact before it is eligible for `fradgifai.com`.

| Gate | Minimum for nightly eligibility |
| --- | --- |
| Build and provenance | Artifact produced in an unprivileged environment, digest and source commit recorded, contents exclude private or generated state. Checks secret-scan the artifact and review actionable dependency findings. |
| Operational smoke | App startup, ready response, synthetic rebuild and search, album details and playback over same-origin HTTP including Range handling. Failed checks keep the artifact ineligible. |
| Legacy Mode | Once introduced, both modes are reachable through a visible switch. Verify local preference, protected legacy browse-to-play behavior and gateway parity. Record product-owner approval for non-essential legacy UX changes. |
| Security | The ops-controlled [anonymous access gateway](access-policy.md) protects Flask routes, catalogs, artwork and direct media, with no origin bypass. Verify challenge replay protection, cookie expiry, abuse limits and separate owner administration. Keep rebuild restricted and resource-bounded. Catalog rendering handles untrusted values, path containment and symlink policy are consistent, and diagnostics omit credentials and individual listening activity. |
| Exceptions and rollback | Known functional issues have a tracked scope and visible release note. The consumer can retain or restore a previous eligible artifact. Ops owns delivery, health verification in target environments and rollback. |

Anonymous entry, abuse mitigation and protected browser playback are required for nightly and stable eligibility. Cast availability, device testing and signed media URLs are optional and do not influence gateway policy or release eligibility.

Keep build CI separate from deployment. Third-party CI actions, if introduced, should be pinned and run with minimal token permissions. CI changes from untrusted contributions must never acquire release authority or infrastructure secrets. The ops-side handoff contract should define artifact format, identity verification, compatibility and retention with the owner before any deployment work.

## Product-owner decisions

1. Which challenge settings, cookie lifetimes, bandwidth and request limits, retention windows and owner authentication mechanism should ops configure? See the [anonymous access proposal](access-policy.md).
2. Should Movies, TV and Sheets be retained? What moderation and vote handling should anonymous feedback use?
3. Which user-facing browsers and media layouts are in scope beyond the automated Chromium reference? Confirm expected scale, filename/encoding requirements and browser playback semantics.
4. Which trusted signal authorises work on an issue, how should disputes or high-risk changes be reviewed, and who records approval of a stable release?
5. What artifact and provenance contract can the external consumer accept? Which readiness checks, functional exceptions, security thresholds and rollback expectations apply to each channel?
6. How should rebuilds be triggered in the product, and how fresh must homepage/catalog results be? Confirm whether serving near-real-time updates is a requirement before choosing caching or indexing changes.

### Development media directory listings on CT 219

The application release ships `apache/fradgifai-dev-media.conf` and the header
at `static/autoindex/header.html` alongside the existing Fradgify styles and
navigation scripts. The fragment is scoped to the development media directory
so its settings apply to the libraries beneath it.

The fragment uses Apache's compact fancy index table. Its shared HTML header
loads the Fradgify navigation and favicon. In movie and TV listings it also
loads a script that sends supported video filename links to the player page.
The player page includes a direct link to the original file.

The installed CT 219 updater, managed in `fradgifai-ops`, validates the
release fragment, including its `HeaderName` directive, stages the released
HTML header for Apache's autoindex subrequest, and generates the root-owned
Apache include for the existing media directory configuration. The managed
development vhost must also carry the video MIME types, range handling and
player-page Content Security Policy from
`apache/dev.fradgify.kozow.com.conf`. Keep the existing development access
rules and read-only media mounts in place.

Deployment runs `apache2ctl configtest`. The current CT 219 configuration
passed this check and the music mount was confirmed read-only. After an
automated deployment, verify that all four mounts are read-only and open
`/media/music/`, `/media/movies/`, `/media/tv/` and `/media/sheets/`
with development access. Check a nested listing in each. At desktop and mobile
widths, check
that rows are compact, columns stay aligned, and long listings can scroll
horizontally. Check that each heading identifies the current directory, that
the Fradgify styles, navigation and favicon load, and that parent and sort links
work. Open a PDF directly in the browser and play and seek a video from each
video library through its filename link. Use an authorised development session
to confirm that a video request with `Range: bytes=0-15` returns HTTP 206 and
`Content-Range`, and verify that an unauthorised session is still denied access.
Roll back through managed provisioning by restoring the previous release and
its development Apache configuration.
