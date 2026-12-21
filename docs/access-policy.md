# Proposed anonymous access policy

FradgifAI remains an anonymous, accountless music streaming application. Listeners can browse, play music, request features and vote without registering or supplying an email address or password. The service creates no persistent listener profiles or individual listening histories. The product owner has a separate authenticated administrative entry point.

## Access by surface

| Surface | Proposed access |
| --- | --- |
| Landing page | Public. A minimal page explains anonymous entry and loads the self-hosted challenge and its required assets. It publishes no catalog or library details. |
| Search, music pages, APIs, Latest Media, catalog, art and browser media | Require a valid signed anonymous cookie in both Legacy Mode and the evolving interface. Apply the same policy to direct URLs, including `/search`, `/music/search`, `/static/json/albums.json` and `/latest-media/<library>`, and alternate static and media paths. Keep origin services private and directory autoindex disabled by default. Mode preference is local presentation state and grants no access. |
| Chromecast media | Apply the ordinary protected-media policy. A receiver without valid access cannot fetch tracks. Cast can be disabled in hosted releases. |
| Feature requests and votes | Accept anonymous submissions after gateway entry. Apply separate write limits, duplicate suppression and moderation. Review submissions as untrusted input. Approved work still enters GitHub Issues through the trusted ticket authorisation workflow. |
| Administration | Separate owner-only authenticated access for catalogue rebuilds, moderation and other administrative actions. Use a distinct credential and session scope. Anonymous cookies convey no admin authority. |
| Operational logs | Limit operational logging to diagnostic and abuse-control needs. |

## Anonymous entry and abuse controls

- Self-host ALTCHA or an equivalent open-source proof-of-work solution on ops-controlled infrastructure. Serve the challenge assets locally, with no third-party CAPTCHA, fingerprinting or device identification. Proof-of-work makes automated access more expensive. It cannot establish whether a visitor is human or enforce one vote per person. Test for usability on low-power devices and under shared-network conditions. [ALTCHA security recommendations](https://altcha.org/docs/integration/security-recommendations/)
- Issue bounded, expiring challenges for the intended action. Verify the solution, signature and expiry on the server. Atomically consume each accepted challenge once across replicas, including concurrent submissions. Keep replay state only for the necessary validity window. Rate-limit challenge issuance and verification, and fail closed on protected requests when verification or replay state is unavailable.
- After verification, issue a signed, expiring anonymous cookie over HTTPS with host-only scope, `Secure`, `HttpOnly` and an appropriate `SameSite` policy. Enforce expiry on the server and plan signing-key rotation. Keep claims minimal and omit personal data and durable identifiers. A short-lived random session value can support abuse limits within its validity window.
- Apply separate request, concurrency and bandwidth limits where relevant to challenge endpoints, catalog browsing, media delivery and feedback writes. Combine short-lived counters and aggregate limits where practical so rotating cookies cannot reset every limit. If network signals are needed, use trusted proxy information, minimise stored data and expire it promptly. Tune limits to allow normal playback, seeks and shared networks.
- Retain aggregate operational metrics without a listener timeline. Redact cookies, signed URLs and challenge payloads from application, proxy and error logs. Avoid linking IPs or temporary access identifiers with track paths in retained logs. Keep abuse counters and replay state purpose-limited, time-bounded and separate from feedback records.

## Chromecast access

The existing Cast implementation is a secondary feature with known reliability limitations. A receiver may connect successfully yet fail to play because it fetches media separately and cannot be assumed to have the browser's anonymous access cookie. Preserve the implementation where practical and disable Cast when it conflicts with protected delivery. Keep direct media behind the gateway and document any unavailable Cast controls or playback, with browser playback as the supported path. Signed media URLs, receiver tests and playback repairs are deferred P2 work. Any future proposal must preserve the gateway's security and privacy guarantees.

## Anonymous feedback and owner administration

Use bounded input, output escaping, short-term duplicate suppression and action-specific limits for requests and votes. Escalate to another challenge or moderation when abuse warrants it. Protect cookie-authorised writes against CSRF. Store request text, moderation state and vote totals, with ephemeral deduplication state separate from the public records. Avoid collecting email, reusable voter identifiers or playback activity. Rate limits and time-bounded deduplication reduce abuse and permit repeat voting across distinct anonymous windows. The owner sets moderation and retention policy.

The owner signs in through a separate ops-controlled administrative boundary. Authenticated admin actions require server-side authorisation and CSRF protection where applicable. Record administrative changes separately from listening traffic. Never use a public submission or vote to authorise autonomous application changes.

## Owner ingress application contract

Ops can expose `/admin/` on a dedicated HTTPS owner host. Keep the Flask origin private and deny the admin prefix on listener ingress, including aliases and requests whose paths normalize to that prefix. Ops owns owner authentication, credentials and recovery. After successful authentication on the owner ingress, a trusted origin-side WSGI adapter sets `fradgifai.owner_ingress` to the Python boolean `True` and `REMOTE_USER` to the authenticated principal. Strip client-supplied identity and forwarding headers at the edge. The adapter must establish the authenticated ingress independently of client-controlled headers, hostnames and cookies. Requests reaching Flask without both trusted values are denied on the owner endpoints.

Set `FRADGIFAI_OWNER_ADMIN_PRINCIPAL` to the exact authorised principal and `FRADGIFAI_OWNER_ADMIN_SIGNING_KEY` to an independent high-entropy secret shared by the application's workers. Both are required at startup to enable owner access. Removing either setting disables Flask owner access after restart. Rotating the key invalidates existing owner sessions.

- `GET /admin/` returns JSON with a `csrf_token` and a signed 15-minute owner cookie. The cookie is host-only, scoped to `/admin/`, and uses Secure, HttpOnly and SameSite=Strict. Owner responses use `Cache-Control: no-store`.
- `POST /admin/rebuild-search` requires the trusted owner ingress, the owner cookie and the matching `X-CSRF-Token` header. It returns 200 after publishing a complete snapshot, 403 when authorisation or CSRF validation fails, and 503 when the rebuild fails or another rebuild holds the lock. The scan runs synchronously under the same non-blocking lock as the operator CLI and publishes by atomic replacement. Before exposing the route, Ops must bound rebuild request frequency and resource use for the hosted library.
- `GET /music/album_list` remains retired with HTTP 410. The operator CLI and its scheduling continue to work independently of owner ingress. Feedback moderation uses the same admin blueprint and its authorisation and CSRF checks.
- HTTP rebuild outcomes emit fixed action and result fields through the `fradgifai.owner_audit` logger. Configure a dedicated restricted log destination with propagation disabled before exposing owner ingress. Keep those records separate from access logs. They contain no principal name, cookies, token values, media paths or listener activity.

## Requests application contract

`GET /requests/` opens Requests at Features > Existing. The listing accepts
`status`, `sort` and `page` parameters and defaults to All and Newest on page 1.
Old `after` cursor bookmarks map onto numbered pages. A `focus` request ID opens
the page containing that published request and expands its row.
Each row can be toggled independently without JavaScript. Unknown, hidden and
deleted IDs return 404. `GET /requests/new` opens the submission form. `/requests/content/` and
`/requests/content/new` support browsing and submission. Posting to
/requests/content/ publishes a Pending request. Filter by category, status and
q, with the same sorting and paging as features. Both lists support text search.
The shared navbar shows Requests when the listener-only `GET /requests/availability` returns 204. Old listener GET links under /feedback/ redirect with their query parameters.

`POST /requests/` accepts a title up to 120 characters and a description up
to 2,000 characters. It redirects to the expanded request using the default sort and
filter. `POST /requests/<id>/vote` votes on a published Pending or Approved
request and redirects with the current filter, sort and page. Forms require a
matching CSRF token and feedback cookie. Invalid input returns 400, missing
access or CSRF returns 403, an unavailable vote target returns 404, a duplicate
returns 409, and a write limit returns 429. Recoverable submission errors
redisplay the form with the entered text.

After validating anonymous access, the trusted listener-side WSGI adapter sets
`fradgifai.listener_ingress` to the Python boolean `True` for both the
`/requests/` prefix and the legacy `/feedback/` redirects. Apply the gateway
policy to both prefixes and establish the flag
independently of client headers. Maintain gateway request limits, including for
invalid attempts and clients that repeatedly request fresh cookies. The feedback
cookie is host-only, Secure, HttpOnly, SameSite=Strict and scoped to
`/requests/`. It expires after one hour and carries only a random feedback
token. The application does not read the gateway cookie or record IP addresses
or playback information for feedback.

Set `FRADGIFAI_FEEDBACK_SIGNING_KEY` to an independent high-entropy secret
shared by application workers to enable the listener routes. Rotating this key
invalidates feedback cookies and resets duplicate matching against existing
abuse rows. Set `FRADGIFAI_FEEDBACK_DIRECTORY` to a private persistent directory
outside served trees. The default is `.fradgifai-state/feedback`. Workers must
share the same local filesystem with SQLite locking and rollback journals.
`feedback.sqlite3` stores request text, visibility, development status, UTC
timestamps, owner responses, GitHub issue numbers and aggregate votes.
`feedback-abuse.sqlite3` separately stores keyed fingerprints and expiry
times. Back up the feedback records with a SQLite-consistent backup and omit
the disposable abuse database. Schedule `flask --app flask_app.main
prune-feedback-abuse` at least hourly so expired rows are removed during idle
periods. Committed writes also prune expired rows.

Each successful write counts for one hour. The defaults allow three submissions
and twenty votes per feedback cookie, with deployment-wide limits of sixty
submissions and three hundred votes. Equivalent submissions (case and whitespace
normalised) are suppressed across browsers for one hour. A feedback cookie can
vote once per request during its lifetime. A subsequent cookie can vote again.
The aggregate limits constrain cookie rotation and one-person-one-vote remains
unenforceable with anonymous access.

New submissions are published immediately as Pending. Visible Pending and
Approved requests accept eligible votes. Rejected and Implemented requests
remain visible until hidden or deleted and voting is closed. Status and
visibility changes preserve the vote total. The submission timestamp is recorded
once. Entering Implemented records the completion timestamp, and reopening
clears it. Public dates are shown in UTC when known.

Open /admin/requests/manage on the private owner ingress for the moderation UI.
For API access, use `GET /admin/requests` to view all requests,
following `next_after` via `?after=<id>`. Obtain the owner cookie and CSRF token
from `GET /admin/`. Send both the cookie and `X-CSRF-Token` for every change.
Use `PATCH /admin/requests/<id>` with a JSON object containing any of these
fields. Omitted fields retain their current values.

- `status` accepts `pending`, `approved`, `rejected` or `implemented` for features.
  Content uses fulfilled instead of implemented, with the same completion timestamp rules.
- `state` accepts `published` or `hidden`. Hidden requests are private and cannot
  receive votes. Restoring a request retains its lifecycle data.
- `owner_response` accepts up to 2,000 characters of plain text. Send `null` or
  an empty string to clear it.
- `github_issue` accepts a feature-only positive JSON integer up to SQLite's signed 64-bit
  limit. Send `null` to clear it. The public link targets the Fradge26/fradgifai
  repository and appears for Approved and Implemented requests.

The existing POST actions at `/admin/requests/<id>/publish`, `/hide` and
`/delete` still publish or restore, hide and delete respectively. Deletion
removes the request and its vote total. Existing backups and unexpired abuse
records follow their own retention. Moderation logs contain fixed action and
outcome fields.

Before upgrading, take a SQLite-consistent backup of the durable feedback
database. The first access upgrades the schema in a transaction. Existing rows default to feature with empty metadata. Rows without a lifecycle
status start with Pending status and retain their previous visibility, IDs,
text and vote totals. Previously unreviewed and hidden requests stay private
until published. Deleted requests stay deleted and unknown dates stay unset.
The migration can be rerun safely. If an upgrade fails, SQLite rolls back the
schema transaction and the next access can retry after the underlying problem
is corrected. To recover from a backup, stop feedback writers before restoring
the durable database. Restoring an earlier snapshot replaces later changes and
can restore requests deleted after the backup.

The owner creates and authorises work through the trusted ticket workflow.
Submissions, votes, lifecycle changes and GitHub references do not create or
synchronise issues or authorise development work.

## Ownership and validation

Prefer enforcement in an independent gateway under `fradgifai-ops`. Ops owns challenge verification, cookie signing keys, replay and rate-limit state, admin authentication, private origin routing and hosted enforcement. Application tickets can define route contracts, handle expired access and implement feedback workflows. Test these interfaces locally using synthetic media and a gateway double or disposable local instance with test-only keys. Agent VMs and app build CI require no hosted gateway credentials or management access.

Before hosted exposure, validate public versus protected surfaces, origin and alias bypass prevention, expired or tampered cookies, concurrent challenge replay, rate limits, logging redaction, and anonymous versus admin separation. Verify normal browser playback through the gateway. Cast compatibility does not gate nightly or stable releases. Open decisions include challenge provider and accessibility settings, lifetimes and quotas, moderation rules, operational retention windows and the owner's administrative authentication mechanism.
