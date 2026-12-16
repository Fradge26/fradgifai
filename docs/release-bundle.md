# Ubuntu 26.04 qualification bundle

Runtime checks builds the bundle on a successful push to `develop` after
running the locked backend suite and Chromium playback checks. The same
workflow verifies pull requests targeting `develop` and rehearses the build
on pull requests from this repository. The bundle targets
Ubuntu 26.04 amd64 with Python 3.14.4 and packaged Apache/mod_wsgi in daemon
mode. Apache serves media. The application supplies its WSGI entry point,
Apache response policy and media listing configuration. Ops validates those
files and manages the host, private paths, gateway and rollout.

The workflow builds the archive twice in clean Ubuntu 26.04 containers and
requires identical SHA-256 digests. It uploads the archive, its manifest, and
the dependency advisory report together. The manifest identifies the commit,
run and attempt, target, Python version, archive digest and wheel inventory.
Run evidence stays outside the reproducible archive. The archive contains the
application, WSGI entry point, frontend, uv lock and hash-pinned production
wheels. It excludes development packages and deployment data.

Use the exact commit and SHA-256 from the successful Runtime checks run summary
when handing the artifact to Ops. The Ops qualification uses an offline install
from the bundled wheels and retains the previous release and Apache settings
for rollback.

This artifact is for supervised qualification under issue #12. The hosted
playback, access checks and rollback rehearsal remain part of that qualification.
Nightly eligibility and stable promotion have separate release gates.

## Development Apache contract

The release includes exactly three files under `apache/`.

- `fradgifai.wsgi` loads the Flask application from its own release directory.
- `fradgifai.conf` sets the authorization forwarding policy, Requests body
  limit and cache headers. Static files can use `no-cache` or
  `private, max-age=N` with one to four decimal digits.
- `fradgifai-dev-media.conf` defines the media directory listings.

Historical virtual hosts and wrappers stay outside the bundle. The development
updater reads both fragments from the CI-verified Git commit and installs a
validated snapshot outside the checkout. The gateway adapter loads the selected
release's WSGI file with externally configured paths. Only the adapter may
establish the trusted listener flag after gateway validation.

During the initial rollout Ops must install the adapter and update the approved
workflow digest. Subsequent eligible develop deployments restart Apache and
check music search, media listings and Requests availability. A direct origin
GET must return 403 and the authenticated listener probe must return 204.
Activation failure restores the previous release and configuration snapshot.
The separate Ubuntu qualification bundle still requires supervised testing.
