# Ubuntu 26.04 runtime and WSGI evaluation

Issue #11, reviewed 2026-12-11 against application base
`a8cba52be9d4e8901c00319e1e15af355b5ab5d6`.

Carry **Python 3.14.4 with Gunicorn behind Apache** forward as the provisional
fallback for issue #12. This is the reference interpreter and the hosting
topology already exercised by the design of the browser CI harness. Gunicorn
also lets ops patch or replace the application interpreter independently of
Apache. Keep distro Python 3.14 with mod_wsgi daemon mode as a comparison
candidate. Promote 3.15 only after a supported installation passes the complete
stack checks in an unprivileged LXC under the agreed access policy.

## Evidence and gaps

| WSGI host | Python 3.14 | Python 3.15 |
| --- | --- | --- |
| Apache with Ubuntu's mod_wsgi in daemon mode | Package-compatible with Ubuntu's Python 3.14 installation. Locked install, daemon startup, browser and LXC results are pending. | Packaged path ruled out by the dependency on `libpython3.14` and `python3 << 3.15`. A module built against a supported 3.15 installation would be a separate candidate. No such build was tested. |
| Gunicorn behind Apache | Existing CI target uses uv-managed 3.14.4 and Gunicorn 23.0.0 with Apache in an Ubuntu 26.04 Docker image. CI run results were not supplied. Guest service and LXC results are pending. | Independent of Apache's Python ABI. Managed interpreter, locked install, browser and LXC results are pending. |

Ubuntu's package dependencies establish the packaged mod_wsgi constraint.
A mod_wsgi daemon's virtual environment must come from the same Python
installation used to build the module, so a uv-managed 3.14 environment is
also unsuitable for the distro module. [Ubuntu package metadata](https://packages.ubuntu.com/resolute/libapache2-mod-wsgi-py3)
· [mod_wsgi virtual environments](https://modwsgi.readthedocs.io/en/master/user-guides/virtual-environments.html)

Python 3.15.3 is listed as released on December 8. The available managed
interpreter builds depend on the uv release and target architecture.
Upstream Python release status alone leaves availability in the repo's
uv 0.13.13 pin open. Record the patch available with that pin and whether
qualification requires a routine uv update. [Python 3.15 release schedule](https://peps.python.org/pep-0790/)
· [uv managed Python versions](https://docs.astral.sh/uv/concepts/python-versions/#installing-a-python-version)

The checked-in lock lists regular CPython 3.14 and 3.15 x86-64 manylinux wheels
for Pillow 12.3.0 and MarkupSafe 3.0.4, and a pure Python wheel for coverage
7.13.5. These are artifact listings. Import, codec, instrumentation and test
results still require execution. Compare on the actual guest architecture.

The [runtime workflow](../.github/workflows/runtime.yml) specifies a locked
install including development dependencies and two pytest runs, followed by
the [browser harness](browser-testing.md). That harness builds synthetic
media with FFmpeg 8.0.1-3ubuntu2 and uses Playwright 1.61.0 Chromium to check
MP3 playback, an encoded path, MIME and byte ranges through Apache. The
loopback fixture alias allows access without a gateway. A Docker run would
give application and playback evidence for that configuration. Guest
service management, Apache policy enforcement and LXC compatibility require
separate evidence. No guest execution, CI results or gateway evidence were
available for this evaluation.

## Operational comparison

| Check | Apache with mod_wsgi daemon mode | Gunicorn behind Apache |
| --- | --- | --- |
| Python updates | Use the distro interpreter and matching module for package-managed updates. Update or replace them as a compatible set and restart Apache when the loaded module or libpython changes. A separate 3.15 build adds a module build and patching obligation. | Pin the managed interpreter and Gunicorn separately from Apache. Build a fresh locked environment for an interpreter update, switch the service to it and restart Gunicorn. |
| Startup and restart | Use a dedicated daemon group and run Apache config validation before startup or restart. Measure application and media availability during an Apache reload and a full restart. | Validate the Apache config and Gunicorn service independently. Measure application recovery during a Gunicorn restart and verify authorised static media remains available during it. |
| Service permissions | Give the daemon a dedicated service identity and generated-state write access. Check Apache can read media and that serving processes cannot write source or media. | Use a dedicated app identity and a private socket with directory and socket permissions granting Apache access. Check origin reachability separately from service readiness. The loopback CI listener is only a fixture transport. |
| Forwarded headers | Apply the ingress trust policy at Apache. Verify Flask receives the intended external host and scheme where a gateway forwards requests to Apache. | Apply the same ingress policy and verify the Apache-to-Gunicorn hop. Accept proxy metadata only from the configured trusted hop and check normal redirects and URLs preserve the public HTTPS origin. |
| Readiness | Check an application response through Apache and a separate authorised media range response. | Check the same two paths through Apache. An open backend socket or a successful static response alone leaves app readiness unknown. |
| Rollback | Retain the prior compatible Apache config, module, interpreter and environment as a set and confirm readiness after restoring it. | Retain the prior app environment and service definition. Restore and restart Gunicorn, then confirm readiness through Apache. Restore the prior proxy config too if it changed. |

[mod_wsgi virtual environments](https://modwsgi.readthedocs.io/en/master/user-guides/virtual-environments.html)
· [Gunicorn deployment guidance](https://gunicorn.org/deploy/)

## Qualification on disposable Ubuntu 26.04 guests

1. Record checkout SHA, guest image and architecture, package versions,
   service identities, LXC privilege mode and any required guest features.
   Compare on clean disposable guests with synthetic state. Use the same
   fixture and test revision in every row.
2. For each managed interpreter, record `uv --version`,
   `uv python list --managed-python --all-versions 3.15` for 3.15 discovery,
   and the result of `uv python install <exact-version>`. Resolve the exact
   interpreter with `uv python find --managed-python <exact-version>`.
   For packaged mod_wsgi pass Ubuntu's `/usr/bin/python3.14` instead.
   Verify the effective interpreter and its base prefix inside the WSGI
   worker with a disposable diagnostic that stays off the public origin.
3. Use separate scratch `UV_PROJECT_ENVIRONMENT` paths for
   `uv sync --locked --no-dev --python <interpreter-path>` and
   `uv sync --locked --python <interpreter-path>`. Capture whether native
   dependencies install from wheels or require builds. In the runtime
   environment verify Flask, Mutagen, Pillow and MarkupSafe imports and
   exercise artwork decoding and encoding. In the development environment
   use an authorised CI run for the normal pytest entry point and both
   `ruff check` and `ruff format --check`. Record Ruff compatibility
   separately from findings already present on the pinned base.
4. Reuse the fixture generator, Flask search rebuild and Chromium assertions
   from the browser harness. Point the browser at the candidate Apache
   instance on loopback port 8080 for the smoke check. For mod_wsgi, load
   `flask_app.main:app` through a disposable WSGI script in daemon mode.
   For Gunicorn, use the same WSGI callable and keep Apache's media alias
   outside the catch-all application proxy. Record FFmpeg, Apache, WSGI
   host and Chromium versions. Instrument the app response and media
   response separately during startup, restart and rollback.
5. Repeat through the approved gateway in an unprivileged LXC for each
   viable candidate. With valid anonymous access, confirm browser playback
   stays same-origin and Apache serves the encoded fixture path with
   `audio/mpeg`. Verify `206`, `Content-Range` and the matching bytes for
   a range request. With missing, expired or invalid access, verify both
   full and range requests disclose no media bytes. Check protected app
   routes, alias and origin isolation, directory indexing policy and the
   effective forwarded scheme and host. Perform policy checks with
   test-only keys and the ops-approved origin topology.
   [Anonymous access policy](access-policy.md)
6. Record each row's first failing step, command status, minimal diagnostics
   and rollback result. Record skipped checks as pending. A VM-only result
   leaves LXC qualification pending. If 3.15 requires a custom interpreter
   or module maintenance, unsupported dependencies or additional LXC
   privileges, retain the 3.14 fallback subject to its own guest checks.

Issue #12 owns the runtime implementation once the owner and ops agree on
the qualified stack. Application CI can supply the interpreter and playback
results. The guest service and protected-media results require an authorised
disposable environment and the applicable gateway configuration.
