# Ubuntu 26.04 qualification bundle

Runtime checks builds the bundle on a successful push to `develop` after
running the locked backend suite and Chromium playback checks. The same
workflow verifies pull requests targeting `develop` and rehearses the build
on pull requests from this repository. The bundle targets
Ubuntu 26.04 amd64 with Python 3.14.4 and packaged Apache/mod_wsgi in daemon
mode. Apache owns media delivery and deployment configuration remains in Ops.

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
