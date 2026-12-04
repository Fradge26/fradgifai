# Baseline and audit findings

## Scope and comparison

The baseline is the commit reached by `pre-ai^{commit}`, `7f75023beab0d74ea16f234644bdee55c18125b2`. The audited `develop` source is `1d0e99ad89f52ca3bd3462c149da0dba451023e5`. Local `master` points to the baseline commit. `git diff --name-status pre-ai HEAD` showed deletion of the two legacy workflows only. All committed application and hosting-reference files are identical between the revisions. The observations below describe the inherited application. The documentation from this assignment is excluded from the counts.

| Indicator | `pre-ai` | Audited `develop` |
| --- | ---: | ---: |
| Tracked paths | 71 | 69 |
| Python files, including package initialisers | 8 | 8 |
| Python physical lines / nonblank lines | 488 / 400 | 488 / 400 |
| First-party browser JS files and physical lines | 5 files, 723 lines | 5 files, 723 lines |
| Jinja templates and physical lines | 9 files, 240 lines | 9 files, 240 lines |
| First-party application text lines (Python, JS, HTML, custom CSS and SCSS) | 1,913 | 1,913 |
| First-party source and operational text lines (adds Apache, WSGI, shell and workflow YAML) | 2,262 | 2,124 |
| Vendor/generated JS and CSS lines | 22,344 | 22,344 |
| Direct Python requirements | 4 unpinned | 4 unpinned |
| Flask blueprints / explicit route decorators | 2 / 8 | 2 / 8 |
| Python function definitions / data stores requiring schema migrations | 21 / 0 | 21 / 0 |
| Tracked automated tests or coverage configuration | 0 | 0 |
| Measured line/branch coverage | Unmeasured | Unmeasured |
| Checked-in Actions workflows | 2 legacy deployment workflows | 0 |

To reproduce the counts, enumerate tracked paths using `git ls-tree -r --name-only <rev>`. Read blobs using `git show <rev>:<path>`, decode UTF-8 and count physical lines with Python `splitlines()`, including comments and blank lines. Python functions and explicit routes come from the AST. Exclude Markdown, SVGs, other binary assets and dotfiles from source line counts. Vendor/generated lines count five JS files (Cast loader, DataTables, Howler, jQuery and Leaflet) and four CSS files (DataTables, Leaflet and the two generated homepage stylesheets). These metrics track source size and structure. Runtime state and total system complexity also depend on the media server and browser.

The browser assets identify jQuery 3.7.1, DataTables 2.1.8, Howler 2.2.3 and Leaflet 1.9.4. Bulma is the SCSS dependency and is compiled into checked-in assets. Its build version and Sass compiler are unpinned. There is also a vendored Cast loader with no observed application reference, while the active template loads the network SDK. The repository declares no locked transitive count or dependency audit tooling. The one-time Windows install resolved 14 Python packages including the four direct dependencies. Dependency advisory status of any deployed environment is unknown.

## Verification

- **Confirmed by source or Git** means the repository shows the behavior or dependency directly.
- **Observed in smoke check** means a limited execution against audited `develop` with Flask's test client on Windows/Python 3.14.3. The install resolved Flask 3.1.3, Werkzeug 3.1.9, Mutagen 1.48.1, Requests 2.34.2 and Pillow 13.0.0. Paths were redirected to scratch storage with one album, two generated tagged MP3s, a synthetic cover and no access logs. The check used the existing runtime dependencies and no browser or production services.
- **Needs validation** indicates an inference or open question. No tests were run against an Apache runtime, live Cast receiver, third-party integration or deployed service.

The smoke check returned HTTP 200 for homepage, search, player, report and the no-log location page. The catalog returned 404 before rebuild, then returned a one-row JSON object afterwards. The rebuild itself returned a JSON array whose second item was `200`. Album details returned two sorted filenames and durations of 1.042 seconds each plus a generated artwork URL. A missing album returned 500. Flask returned 404 for the direct audio URL. Under a temporary app root where the legacy favicon handler could find a file, its `type` argument raised a `TypeError`. Windows-native backslashes appeared in catalog paths and artwork URLs. The check does not establish browser behavior, service health under load, or reproducible coverage.

Python and WSGI files passed syntax parsing, and all five first-party JavaScript files passed `node --check`.

## Synthetic timing sample

The Windows Flask test client timed each route in-process on audited `develop`. Each size used five short tagged MP3s per album, one artist directory, an empty set of non-music libraries and one album with a synthetic cover. Each route had one warm-up request followed by nine serial requests. Fixture generation and dependency installation were excluded. Album detail used the same five-track album shape and a warm cover cache for each size.

| Albums / tracks | Catalog bytes | Homepage median | Rebuild median | Album detail median |
| --- | ---: | ---: | ---: | ---: |
| 10 / 50 | 1,152 | 1.5 ms | 5.1 ms | 4.9 ms |
| 100 / 500 | 11,412 | 9.3 ms | 44.1 ms | 2.4 ms |
| 500 / 2,500 | 57,012 | 45.3 ms | 210.6 ms | 2.5 ms |

Homepage and rebuild times grew with the fixture size in this sample. The nine serial observations per route provide a local baseline only. Capacity planning needs concurrent requests, cold-cache runs, production-like storage and a separate HTTP/browser/media profile.

## Security and privacy

| Priority for review | Finding and evidence | Impact / boundary |
| --- | --- | --- |
| Critical before exposure | **Confirmed by source.** No app authentication or authorisation. The inherited media alias enables directory indexes and includes libraries beyond music. The static catalog exposes metadata and relative paths when generated. | Who can reach these surfaces in an actual deployment is unknown. Establish the policy across media delivery as well as Flask. |
| High | **Confirmed by source.** Unauthenticated GET rebuild does full synchronous filesystem and metadata work, rewrites the public catalog and has no rate limit or concurrency guard. Album detail can also write generated art. | Accidental triggers and request amplification can degrade service, and clients can read an incomplete catalog. |
| High | **Confirmed by source.** Album browsing interpolates catalog paths directly into button HTML and passes external tag values into DataTables without an explicit text renderer. | Stored HTML injection risk if imported names or tags contain markup. Script execution and effective CSP impact require browser validation. Existing policy differs between Flask-only and historical Apache operation. |
| High | **Confirmed by source.** The location feature reads personal access data, sends an IP to an external service, and on success publishes IP, request details, time and estimated location. Some values are also printed. | Consent, access policy and retention are unknown. Restrict exposure or disable the feature pending an owner decision. The inherited vhost log format includes a forwarded header and additional fields, while the application parser expects a leading single IP followed by two dashes. Correct attribution under actual proxy/log behavior is unverified. |
| High | **Confirmed by source.** Album directory resolution has a real-path containment guard, while music file, artwork, index and direct media paths have separate access flows. Individual file reads lack the same guard. Directory enumeration can inspect symlinked children. | Review containment and symlink policy across scanner, detail and media serving. Exposure depends on who can write the library and the serving configuration. |
| Medium | **Confirmed by source.** API exception strings are returned to clients. Direct module invocation enables debug mode. Artwork is decoded on request and processing limits are delegated to Pillow defaults. | Internal path disclosure and resource usage need coverage. Keep debug out of builds and set app-level media limits under an approved ticket. |
| Medium | **Confirmed by source.** Requirements are unpinned, vendored files have no maintained inventory, Cast loads remote code, and historical CSP permits inline styles and allows inline scripts through its fallback directive. | Reproducibility and patch verification are limited. Perform advisory checks on the locked build and review network/script policy by surface. |

## Reliability, performance and maintenance

| Evidence | Observation |
| --- | --- |
| Confirmed by source | A clean checkout has no catalog. The historical scheduler calls the predecessor's old endpoint. Setup, refresh and recovery paths are manual or unspecified in this checkout. |
| Confirmed by source | Rebuild holds all rows in memory and publishes by truncating and rewriting the serving file. Artwork is also written directly. Concurrent requests, a failed parse or interrupted writes warrant explicit tests. A corrupt album can abort the whole rebuild. |
| Confirmed by source | Homepage walks four libraries on every request, deduplicates matching folders via list membership and sorts all matches for ten results per library. For many matching folders, membership can approach quadratic work and sorting is O(F log F) for F folders. |
| Confirmed by source | Rebuild cost grows with files and directories walked, representative tag reads and catalog size. Search sends all rows to each browser. Album detail parses each track's duration, reopens one track for tags and may decode an image. Inherited Apache serves media outside Python. |
| Confirmed by source | The catalog and player expect lowercase MP3. Homepage matches audio suffixes case-insensitively from a wider subtree. Filename decoding and malformed or empty tag handling can fail, and the first track selected for metadata is not deterministic. Missing album handling and Windows serialization were observed in smoke. |
| Confirmed by source | The artwork cache depends on the absolute checkout path, has no freshness policy and treats embedded images differently from directory covers. Paths for immutable assets and writable state are coupled. |
| Confirmed by source | The location route can read full current/rotated logs on each request and retains matching lines, then may block on an outbound request. Site traffic reporting is a placeholder. Alternate footer templates, local Cast loader and unminified generated homepage CSS have no observed runtime references. |
| Confirmed by source | Both Apache vhosts and WSGI launchers carry near-duplicate configuration. Some navigation is repeated between the homepage and shared navbar. Album file selection duplicates suffix logic, and the audio helper has an overwritten multi-format extension declaration. Several unused imports and stale comments are present. |
| Needs validation | Player state combines asynchronous Howler, Cast media listeners and polling. Autoplay plus explicit play, load failure after stopping local playback, and Cast queue completion are regression candidates. Browser and device tests are needed to establish actual user-facing results. |
| Needs validation | Throughput under concurrency, startup, peak memory, playback startup/seek and capacity on production-like storage remain unmeasured. |

For longitudinal comparison, record host/container and dependency versions, revision, fixture size and hashes. Capture catalog rebuild time and peak memory, catalog bytes, homepage and album detail p50/p95 at fixed concurrency, browser search and time to audible playback or a confirmed playing event, and Range responses. Run cold and warm artwork cases with multiple album/track cardinalities. Record route-contract pass counts and measured backend line/branch coverage. Track open defect and security counts by severity, review effort and escaped regressions once the issue workflow exists. Claims of improvement should cite repeatable runs under comparable conditions.

These findings describe the inherited code. See the [proposed anonymous access policy](access-policy.md) for the target, the [backlog](backlog.md) for work sequencing and [product-owner decisions](development.md#product-owner-decisions) for remaining choices.
