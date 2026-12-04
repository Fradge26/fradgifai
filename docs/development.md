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

These are target decisions. The checkout still uses the inherited runtime described below.

## What runs today

The checkout needs Python and the four packages in [requirements.txt](../requirements.txt). No Python version is declared in project metadata yet. The audit exercised Python 3.14.3 on Windows, while the historical Apache wrapper references Python 3.10. That smoke check does not qualify the Ubuntu runtime. There is no required frontend build to serve the checked-in CSS and JS. Regenerating the homepage stylesheet additionally needs Sass and Bulma, whose versions are currently unspecified.

In a disposable Ubuntu guest with Python and venv support installed, the current checkout can run Flask on loopback for template and metadata checks. Use synthetic media and keep personal logs out of the guest.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m flask --app flask_app.main:app run --host 127.0.0.1
```

These installs are currently unpinned. Keep the location route out of a smoke run if the guest has real logs at the fixed path. A fresh search requires a generated catalog and audio playback requires a local media server that supplies the `/media/` URLs at the same origin. The bare Flask server exercises neither live media delivery nor the Apache directory listings. Keep the scratch checkout disposable because there are no ignore rules for the virtual environment, catalog, media tree or artwork cache. The audited branch contains no tracked test suite or build runner.

## Proposed isolated environment

Use versioned Ubuntu 26.04 LTS VM images for agent sessions and build verification. Expose documented commands for bootstrap, seed, test, browser, benchmark and build from each checkout. Validate the hosting candidates in disposable unprivileged Ubuntu 26.04 LXCs with synthetic data. Have ops provide the guests or record the checks that need its involvement. The inherited Apache settings are references for observable behavior.

| Concern | Proposed design |
| --- | --- |
| Work isolation | One Git worktree per ticket and unique scratch paths, loopback ports and browser contexts per run within the agent VMs. Build from a read-only source snapshot. Provide idempotent setup and scoped cleanup. Verify simultaneous runs cannot read or overwrite each other's state. Application LXCs run under an unprivileged container mapping and dedicated service identities, with independently scoped writable state and read-only source media where required. |
| Media fixtures | Use pinned FFmpeg to generate short distinguishable MP3 tones with deterministic ID3 tags. Add Unicode, spaces, URL metacharacters permitted by the host, duplicate names across albums, missing/invalid tags, multi-disc folders, first-folder JPEG, embedded art and corrupt media. Generate small images and dummy movie, TV and sheet entries. Standard fixture sizes should support fast smoke tests and separately configurable benchmark runs. |
| Disposable state | Per test or run, supply a temporary media root, catalog, artwork cache and synthetic logs. Use temporary module-constant overrides while establishing characterization tests, then introduce approved configurable paths. No database service is needed today. If an approved ticket introduces a database, add isolated per-run instances or temporary DB files using the production engine/version where relevant, seed through migrations and verify clean reset and upgrade from a previous schema. |
| HTTP parity | Use a loopback-only Apache frontend for browser checks, with the Flask app and `/media/` on the same origin. Verify Range handling, media MIME types, encoded paths and errors across both components. Cover autoindex only if the owner retains it. |
| External services | Deny external egress during tests after dependency bootstrap. Mock IPinfo success, timeout, malformed responses and missing data. Provide synthetic current and rotated logs. Block the Cast loader during browser playback checks and fulfill map tile requests locally if needed. Fresh browser contexts and blocked service workers make routing interception predictable. [Playwright network interception](https://playwright.dev/python/docs/network) |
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
| Security | The ops-controlled [anonymous access gateway](access-policy.md) protects Flask routes, catalogs, artwork and direct media, with no origin bypass. Verify challenge replay protection, cookie expiry, abuse limits and separate owner administration. Keep rebuild restricted and resource-bounded and disable legacy location disclosure. Catalog rendering handles untrusted values, path containment and symlink policy are consistent, and diagnostics omit credentials and individual listening activity. |
| Exceptions and rollback | Known functional issues have a tracked scope and visible release note. The consumer can retain or restore a previous eligible artifact. Ops owns delivery, health verification in target environments and rollback. |

Anonymous entry, abuse mitigation and protected browser playback are required for nightly and stable eligibility. Cast availability, device testing and signed media URLs are optional and do not influence gateway policy or release eligibility.

Keep build CI separate from deployment. Third-party CI actions, if introduced, should be pinned and run with minimal token permissions. CI changes from untrusted contributions must never acquire release authority or infrastructure secrets. The ops-side handoff contract should define artifact format, identity verification, compatibility and retention with the owner before any deployment work.

## Product-owner decisions

1. Which challenge settings, cookie lifetimes, bandwidth and request limits, retention windows and owner authentication mechanism should ops configure? See the [anonymous access proposal](access-policy.md).
2. Should Movies, TV, Sheets and the report placeholder be retained? The hosted location lookup is excluded under the proposed privacy policy. What moderation and vote handling should anonymous feedback use?
3. Which user-facing browsers and media layouts are in scope beyond the automated Chromium reference? Confirm expected scale, filename/encoding requirements and browser playback semantics.
4. Which trusted signal authorises work on an issue, how should disputes or high-risk changes be reviewed, and who records approval of a stable release?
5. What artifact and provenance contract can the external consumer accept? Which readiness checks, functional exceptions, security thresholds and rollback expectations apply to each channel?
6. How should rebuilds be triggered in the product, and how fresh must homepage/catalog results be? Confirm whether serving near-real-time updates is a requirement before choosing caching or indexing changes.
