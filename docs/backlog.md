# Proposed development backlog

Review these proposals before filing or authorising GitHub Issues. The numbers are document references for dependencies. P0 enables isolated work or blocks nightly eligibility, P1 provides core regression and reliability coverage, and P2 follows measurement or a product decision. Complexity is relative within this list.

The [development proposal](development.md) sets Ubuntu 26.04 LTS on Proxmox VE 9.2 as the reference, with isolated VMs for agents and separate unprivileged LXCs for application instances. Start the Python 3.14 bootstrap in ticket 1, evaluate hosting and 3.15 in ticket 11 alongside harness work, then implement the selected runtime in ticket 12 with owner and ops agreement. Windows-native development is optional and does not gate releases.

Tickets 18–20 establish permanent [Legacy Mode](architecture.md#legacy-mode-architecture-proposal) and must be accepted before substantial AI-driven frontend development starts. Baseline capture and asset isolation can begin alongside gateway and browser harness work.

## 1. Make the development runtime reproducible

- **Priority and complexity** P0 · Medium
- **Problem** Runtime dependencies are unpinned and the app couples mutable data to the checkout. There is no supported bootstrap or session isolation.
- **Outcome** A repeatable Ubuntu 26.04 LTS agent VM environment with uv and disposable per-session paths.
- **Acceptance criteria** Declare Python 3.14 as the minimum in `pyproject.toml` and establish a pinned 3.14 bootstrap with a checked-in `uv.lock`. Fresh setup uses `uv sync --locked` and CI rejects stale locks. Separate dev tooling from runtime dependencies and document Ruff lint and format check commands. Two independent sessions start on distinct loopback ports and cannot share writable state. Setup and cleanup are documented and verified. Inventory runtime and public assets. Accept separate media, catalog, art and log paths, with inherited defaults preserved pending a compatibility decision.
- **Dependencies** A disposable Ubuntu 26.04 VM or equivalent reference guest supplied through the approved environment.
- **Risks and uncertainties** Ticket 11 may identify an interpreter or native package constraint for 3.15. Serve generated content separately only with URL compatibility tests.

## 2. Create synthetic fixtures and characterize the backend

- **Priority and complexity** P0 · Medium
- **Problem** No tracked regression tests, deterministic media or coverage baseline exist.
- **Outcome** An FFmpeg fixture generator and pytest suite using Flask's test client with external egress blocked at execution time.
- **Acceptance criteria** Use pinned FFmpeg to generate synthetic tagged MP3s. Produce folder and embedded art, mixed filename cases and synthetic logs from versioned inputs. Use disposable filesystem state. Cover clean bootstrap, rebuild, search catalog and album details, selection/ordering, invalid inputs, missing media and external failures using test doubles. Record existing defects as specific tracked expectations and publish Python line and branch coverage. Run the locked pytest suite twice from fresh Ubuntu 26.04 state.
- **Dependencies** 1. Fixture prototyping can start with local path overrides.
- **Risks and uncertainties** Encoder availability and fixture portability affect repeatability. Preserve intended contracts without cementing known defects.

## 3. Protect hosted access with an anonymous gateway

- **Priority and complexity** P0 · Large
- **Problem** App routes and legacy media listings lack explicit access control. The location feature can disclose log and location data, and file reads apply inconsistent containment rules.
- **Outcome** An ops-owned gateway preserving accountless access, with the app repository owning only the interface and synthetic acceptance checks described in the [access policy](access-policy.md).
- **Acceptance criteria** Serve a minimal public landing page and self-hosted open-source ALTCHA or equivalent, without external CAPTCHA or fingerprinting. Verify challenges server-side, enforce expiry and reject concurrent replay. Issue signed expiring anonymous cookies and reject missing, expired or tampered credentials on app, catalog, artwork and direct media routes. Verify request, concurrency and bandwidth controls for scraping and excess consumption without breaking ordinary streaming. Prevent bypass through origin access, aliases, autoindex or shared caches. Align filesystem containment and symlink policy across scanner, metadata, artwork and serving. Disable the hosted log-derived location page and outbound lookup, redact sensitive request data, and verify retained logs cannot reconstruct individual listening histories. Use local test keys only in agent checks and require ops verification before hosted exposure.
- **Dependencies** 1, 2 and ops agreement on gateway interface, limits and retention. Coordinate protected browser playback checks with 5.
- **Risks and uncertainties** Proof-of-work can be automated and can penalise slower devices. Shared networks and playback seeks can hit poorly tuned limits. Ops must verify all hosted delivery paths and fail-closed behavior.

## 4. Render catalog data safely and publish consistent snapshots

- **Priority and complexity** P0 · Large
- **Problem** Catalog data enters HTML, the rebuild runs as an unauthenticated synchronous GET, and writes can publish partial files or fail on a single malformed album.
- **Outcome** A restricted rebuild control, predictable responses and reader-safe publication while retaining the catalog format required by search.
- **Acceptance criteria** Browser renders tag and path values as data. An authorized trigger has documented semantics, bounds and a concurrency policy. Under simultaneous rebuild and read, clients receive the last complete catalog or the new complete catalog. An interrupted rebuild preserves the prior valid result. Problem files produce actionable, redacted diagnostics with an explicit skip/fail policy. Normalize URL path separators, retain album compatibility and cover the changes with backend and browser regression tests.
- **Dependencies** 1, 2 and owner decision on scheduling. Use the gateway contract from 3, the browser harness from 5 and the separate owner access in 15 for acceptance.
- **Risks and uncertainties** Existing clients may depend on the old trigger or assume native filenames. Atomic replacement and open file behavior differ by OS.

## 5. Add same-origin browser and playback regression tests

- **Priority and complexity** P0 · Large
- **Problem** The Flask app alone cannot exercise media delivery and there is no deterministic browser playback harness.
- **Outcome** A loopback Apache HTTP stack and Playwright Chromium checks covering search to playback on Ubuntu 26.04 LTS.
- **Acceptance criteria** Check anonymous entry, search/filter/select, album metadata and art, real playback of FFmpeg-generated MP3s from a user gesture, pause, seek, volume, skip, auto-advance and download. Check Range, MIME, URL encoding and missing-file errors. Run with pinned Playwright and Chromium without outside network. Capture scrubbed failure traces. Run acceptance checks against the selected WSGI stack with Cast unavailable or disabled.
- **Dependencies** 1, 2. Agree on the media contract with 3. Begin harness work in parallel with policy and hosting evaluation. Use 11 and 12 for release-stack verification.
- **Risks and uncertainties** Browser build codec support and timing vary by platform.

## 6. Build and verify artifacts in unprivileged CI

- **Priority and complexity** P0 · Medium
- **Problem** No repeatable release artifact, build CI, dependency/advisory or release eligibility mechanism exists.
- **Outcome** Application-only CI and provenance for the trusted external service. The product owner retains stable approval.
- **Acceptance criteria** PR checks run on Ubuntu 26.04 and verify the uv lock, Ruff lint and format, and isolated pytest suites. Run Playwright Chromium at the agreed gate. Use the validated Python runtime and locked production dependencies for artifacts targeting Ubuntu 26.04 LXCs, with development tools excluded. Two clean builds from the same inputs yield comparable artifact digests or documented provenance-only differences. Artifacts include commit identity, dependency inventory, integrity data and test evidence, and exclude credentials, personal data, logs, media and cache state. CI identifies eligible `develop` artifacts using agreed operational and security gates. `master` promotion records approval of the candidate. Agree artifact format and rollback requirements with ops. CI requires zero deployment credentials and uses no privileged runners.
- **Dependencies** 1, 2 for initial CI. 3–5, 11, 12 and 15 plus owner/ops agreement for nightly eligibility. Cast tickets 13, 16 and 17 are outside nightly and stable release eligibility.
- **Risks and uncertainties** External consumer format and runner policy remain to be agreed. Dev packages and vendor license provenance need review.

## 7. Stabilise album details, artwork and name handling

- **Priority and complexity** P1 · Medium
- **Problem** Missing albums return 500, metadata and artwork paths have platform and malformed-input edge cases, and cached art has no freshness policy.
- **Outcome** Predictable lightweight album details and a bounded, reliable artwork cache.
- **Acceptance criteria** Define client errors and compatibility for missing, empty and malformed albums without exposing filesystem paths. Define deterministic representative track and cover selection. Use consistent URL serialization and exercise supported Unicode and filename edge cases. Verify bounded cover decoding, fallback behavior, interrupted/concurrent writes and cache refresh when source artwork changes. Keep fallback art available in fresh runs.
- **Dependencies** 1, 2, 4 and owner-supported platform/filename decisions.
- **Risks and uncertainties** Changing representative metadata or artwork keys can change previously visible results. Specify cache rebuild and compatibility.

## 8. Measure and establish performance budgets

- **Priority and complexity** P1 · Medium
- **Problem** Filesystem walks, repeated tag parsing and full catalog download have known cost drivers without a reproducible capacity baseline.
- **Outcome** Comparable benchmarks and an owner-approved target library size before optimisation.
- **Acceptance criteria** Add parameterized synthetic fixture sizes. Record catalog rebuild time and peak memory, payload bytes, homepage and album p50/p95, and browser load/playback startup. Test cold/warm artwork caches and defined concurrency. Document environment, sample count and variance, and record results from the reference build. Create measurable follow-up criteria for bottlenecks.
- **Dependencies** 1, 2 for backend measurements, 5 for playback, owner target scale for budgets.
- **Risks and uncertainties** Shared runners introduce noise. Synthetic I/O may differ from network storage and large real directories.

## 9. Resolve verified browser playback state regressions

- **Priority and complexity** P1 · Medium
- **Problem** Browser playback state transitions lack a verified contract, including when the optional Cast integration is unavailable.
- **Outcome** Consistent playback control and clear recovery from failures.
- **Acceptance criteria** Reproduce each accepted browser defect in the harness. Assert local playback starts once, queue indexes and controls remain consistent during transitions, and media load failures follow approved recovery behavior. Confirm documented wrap and end-of-album rules. Keep Cast-specific changes in ticket 17.
- **Dependencies** 5 and owner decisions on browser playback behavior.
- **Risks and uncertainties** Some static concerns may turn out to be benign. Triage using measurements before changing working behavior.

## 10. Decide and remove obsolete legacy surfaces

- **Priority and complexity** P2 · Small to medium
- **Problem** Broken cron and favicon paths, duplicate hosting references, unused assets/templates and a report stub obscure supported behavior.
- **Outcome** A smaller supported surface with historical reference and compatibility needs explicit.
- **Acceptance criteria** Establish which pages, assets and routes have consumers, including Legacy Mode. Preserve the legacy core flows and obtain explicit owner approval for non-essential changes to its user experience. For each affected item, retire it under an approved compatibility plan or repair it and test its entry point. Update the architecture and setup reference. Keep privileged deployment orchestration outside this repository.
- **Dependencies** 2, 3 and owner decision on legacy feature scope.
- **Risks and uncertainties** External bookmarks, scripts or consumers are not represented in this checkout. Preserve externally necessary behavior until verified.

## 11. Evaluate Python 3.15 and WSGI hosting on Ubuntu 26.04

- **Priority and complexity** P0 · Medium
- **Problem** The historical Apache wrappers depend on a Python 3.10 layout. The compatible and maintainable installation path for the target stack is unverified.
- **Outcome** An evidence-based runtime and WSGI recommendation for the owner and ops, preserving Flask, Jinja and the existing frontend.
- **Acceptance criteria** Compare Apache mod_wsgi daemon mode and Gunicorn behind Apache on disposable Ubuntu 26.04 guests, recording which combinations run on 3.14 and 3.15. Verify uv interpreter availability, locked runtime and development dependencies, native dependencies, Ruff, pytest, and the FFmpeg and Chromium playback path. Compare Python coupling, patching, startup and restart, service and proxy permissions, forwarded headers, readiness and rollback. Under both viable candidates, confirm Apache retains same-origin `/media/` delivery with Range, MIME, encoded paths and the agreed access policy in an unprivileged LXC. Prefer 3.15 if the full stack passes without bespoke maintenance or elevated LXC privileges. Record failed combinations and the selected or fallback option.
- **Dependencies** 1 for the provisional 3.14 lock and VM setup. Coordinate with 2 and 5 for test cases and with ops for disposable LXC verification. The evaluation can use smoke fixtures before the full harness lands.
- **Risks and uncertainties** Native packages, browser tooling and mod_wsgi packaging may lag the interpreter. A VM-only result cannot qualify LXC deployment.

## 12. Adopt the validated application runtime

- **Priority and complexity** P0 · Medium
- **Problem** A hosting decision alone leaves the inherited startup and build inputs tied to the old environment.
- **Outcome** An application artifact and startup contract for the selected Python and WSGI stack, consumable by the trusted external service.
- **Acceptance criteria** Record the selected version and serving option. Verify the application installs and starts from the locked release artifact in an ops-provided unprivileged Ubuntu 26.04 LXC. Preserve the Flask entry point, templates, frontend and media URL contract. Run readiness, browser playback and access checks and confirm the documented rollback contract with ops. Keep VM and LXC provisioning, production configuration and deployment in `fradgifai-ops`.
- **Dependencies** 11 and owner approval. Use 3 and 5 for full security and playback acceptance. Coordinate artifact handoff with 6.
- **Risks and uncertainties** LXC mount permissions, writable paths and the external consumer may drive packaging details. Keep nightly eligibility pending until these are verified.

## 13. Evaluate signed media URLs for Chromecast

- **Priority and complexity** P2 · Medium
- **Problem** A Chromecast receiver cannot be assumed to have the browser's anonymous access cookie. Opening direct media URLs would bypass the gateway.
- **Outcome** A decision on whether scoped, short-lived media URLs are viable within the established gateway policy. Keep Cast disabled if the design would need access exceptions or disproportionate security complexity.
- **Acceptance criteria** After the browser gateway is accepted, evaluate the candidate with ops. Assess expiry, tamper and wrong-path rejection, origin isolation, cache rules, logging redaction and repeated Range requests. Record a decision and resulting limitations. Any implementation requires explicit approval and must preserve the established protected-media boundary.
- **Dependencies** 3 and 5 for the accepted browser gateway. Coordinate any receiver validation with 16 and ops.
- **Risks and uncertainties** URLs are bearer credentials until expiry. Receiver networking and long queues may call for on-demand renewal or a different compatible grant design.

## 14. Add anonymous feature requests and voting

- **Priority and complexity** P1 · Medium
- **Problem** Feedback needs an accountless route with moderation and abuse prevention, separate from ticket authorisation.
- **Outcome** Anonymous feature requests and votes with proportionate friction and minimal retained data.
- **Acceptance criteria** Submit and vote without registration, email, a profile or listening identifiers. Verify request validation, safe rendering, CSRF protection, write limits, time-bounded duplicate suppression and challenge escalation or moderation. Store feedback and aggregate votes separately from expiring abuse controls. Owner can moderate through the separate admin surface. A vote never authorises agent work. Document the owner review path into GitHub Issues.
- **Dependencies** 3, 15 and owner decisions on moderation, retention and voting rules.
- **Risks and uncertainties** Anonymous duplicate suppression cannot guarantee one vote per person. Avoid durable identifiers and tune limits for shared networks.

## 15. Separate product-owner administration from listener access

- **Priority and complexity** P0 · Medium
- **Problem** Rebuild and moderation need an authenticated owner boundary that does not add accounts for listeners.
- **Outcome** Ops-controlled owner authentication and an application contract for privileged actions.
- **Acceptance criteria** Define a distinct entry point and admin session scope. Verify that anonymous cookies cannot enter or trigger admin actions. Test owner authentication, server-side authorisation and CSRF checks for administrative writes using local synthetic credentials. Verify the inherited GET rebuild has no public write path before release. Keep administrative audit records separate from listening traffic.
- **Dependencies** 3 for the route boundary and owner/ops selection of the authentication mechanism. Coordinate rebuild changes with 4 and moderation with 14.
- **Risks and uncertainties** Proxy trust and service routing must prevent bypass by direct origin access. Hosted admin credentials and recovery remain with the owner and ops.

## 16. Characterise Cast behavior and add optional regression tests

- **Priority and complexity** P2 · Medium
- **Problem** The existing Cast integration is unreliable and lacks a dedicated regression harness. Sender checks alone cannot establish receiver playback.
- **Outcome** A separately run Cast suite and a record of supported and unsupported behavior.
- **Acceptance criteria** Use sender doubles for session transitions, queue behavior, load failure and disconnect. Record receiver checks separately for an approved device environment. Document behavior when the gateway denies a receiver's media request and when Cast is disabled. Keep the suite outside nightly and stable gates.
- **Dependencies** 5 for browser fixtures, and an approved device environment for optional receiver validation.
- **Risks and uncertainties** Receiver behavior can vary with network, device and SDK. Some hosted cases may remain unsupported under the gateway policy.

## 17. Repair verified Cast playback defects

- **Priority and complexity** P2 · Medium
- **Problem** Cast load failure, session disconnect and queue completion are known areas of uncertainty.
- **Outcome** Targeted fixes for reproduced issues in compatible environments, with browser playback available when Cast fails or is disabled.
- **Acceptance criteria** Reproduce each accepted defect with 16. Verify the agreed queue and session behavior and recovery to browser playback where applicable. Document remaining limitations and when to disable Cast. Keep access controls and release gates independent of the repair.
- **Dependencies** 16 and owner approval of the defects to address. Use 13 only if the repair involves a separately approved media authorisation design.
- **Risks and uncertainties** Some defects may require hardware or an SDK version outside the supported test environment.

## 18. Establish the secured baseline-derived Legacy Mode

- **Priority and complexity** P0 · Large
- **Problem** The original human-designed interface needs an enduring place in the product as the evolving frontend changes.
- **Outcome** A Legacy Mode derived from `pre-ai`, with isolated Jinja templates and frontend assets on the current secured stack.
- **Acceptance criteria** Record the source commit and capture visual and behavioral references with synthetic media. Preserve original styling, navigation, album search and browser playback where practical. Define the baseline core flows with the owner. Isolate mode-specific templates and assets and verify evolving frontend changes cannot accidentally alter them. Use the same Flask backend, catalog, media library and anonymous gateway as the evolving interface. Apply necessary security, privacy, reliability and compatibility fixes, and record deviations and owner approval for non-essential UX changes. Keep `pre-ai` unchanged.
- **Dependencies** 2 and 5 for synthetic fixtures and browser checks. Verify the shared hosted security contract through 3 and 4 before acceptance.
- **Risks and uncertainties** Inherited features such as directory indexes or log-derived location cannot be restored through a security exception. Older assets may require compatibility or security updates with visible effects.

## 19. Add an accountless interface switch

- **Priority and complexity** P0 · Medium
- **Problem** Listeners need a discoverable way to choose and return to either interface.
- **Outcome** A visible two-way mode switch and a local preference stored without a listener account.
- **Acceptance criteria** Both interfaces expose a labelled, keyboard-operable switch indicating the active mode. The choice survives browser reload and revisit when local storage is available. With storage blocked or cleared, both manual switching and a predictable default work. Preserve page or album context when an equivalent view exists. Verify that changing mode, using direct links or editing local preference cannot grant protected access.
- **Dependencies** 18. Define the first-visit default and any navigation fallback with the owner.
- **Risks and uncertainties** Some routes may lack an equivalent view. A shared browser shares the local preference.

## 20. Gate frontend evolution on Legacy Mode regression coverage

- **Priority and complexity** P0 · Medium
- **Problem** Changes to shared code or evolving frontend assets can silently regress the original interface.
- **Outcome** Maintained Legacy Mode regressions in release checks and an explicit handoff before substantial frontend evolution.
- **Acceptance criteria** Run browser checks with synthetic media for original navigation and visual references, protected search and album playback, mode switching, local persistence, keyboard access and failure cases. Verify gateway parity for both modes and direct catalog and media URLs. Require the checks on shared-interface changes and release candidates. Record deviations caused by required fixes and explicit owner approval for other legacy UX changes. Record passing checks and owner acceptance of the secured legacy interface before substantial evolving-interface work starts.
- **Dependencies** 3, 4, 5, 18 and 19. Wire into application CI from 6.
- **Risks and uncertainties** Visual checks can vary with platform fonts and rendering. Pin the reference browser and viewport and review intentional deviations explicitly.
