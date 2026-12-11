# Python 3.14 runtime evaluation on Ubuntu 26.04

## Recommendation

Retain Python 3.14.4 with Ubuntu's packaged Apache/mod_wsgi for issue #12,
subject to the pending ingress checks and owner/Ops review. It matches CT
219's existing topology and passed the measured guest checks. Gunicorn
behind Apache also passed and is a viable alternative if the application
needs an independent restart lifecycle. The two single-run restart times
are too close to establish a performance preference.

This evaluation follows the revised Python 3.14 scope of
[issue #11](https://github.com/Fradge26/fradgifai/issues/11).
[PR #95](https://github.com/Fradge26/fradgifai/pull/95) contains the original
comparison. This record uses observed CT 222 results.

## Test setup

- CT 222 is a disposable, unprivileged amd64 Ubuntu 26.04.1 LTS container.
  Proxmox reported `nesting=1` and no added media mount. The evaluation used
  synthetic fixtures, a local test certificate, and an ALTCHA test key.
- Both stacks used application commit
  `1e151d3a7c42356fa4f1738a3da6d8006e56f2c2`, uv 0.13.13, and Ubuntu's
  `/usr/bin/python3.14`, which reported 3.14.4. The production virtual
  environment installed nine locked dependencies without builds. Dependency
  validation passed. The developer checks used a separate environment.
- The Apache package was 2.4.66-2ubuntu2.10, the distribution mod_wsgi package
  was 5.0.2-1build2 and linked against Python 3.14, and FFmpeg was
  7:8.0.1-3ubuntu2. Gunicorn was pinned to 23.0.0. Browser testing used
  Playwright 1.61.0 with Chromium Headless Shell 149.0.7827.55.
- The mod_wsgi daemon group and Gunicorn service ran as `www-data`. Gunicorn
  listened on loopback behind Apache. Both Apache origins shared the
  synthetic media alias and the same loopback HTTPS Nginx/ALTCHA gateway.
  Test playback ran as `www-data`.

## Observed results

| Check | Apache/mod_wsgi daemon mode | Gunicorn behind Apache |
| --- | --- | --- |
| Startup with locked dependencies | Diagnostic confirmed Python 3.14.4 inside the daemon, then the Flask application returned HTTP 200 | Flask application returned HTTP 200 through Apache using the same Python 3.14.4 environment |
| Restart to readiness, one observation | Full Apache restart to HTTP 200 in 1.027 s | Gunicorn-only restart to HTTP 200 in 1.168 s, after one transient HTTP 503 |
| Configuration rollback rehearsal | Missing WSGI script returned HTTP 404. Restoring the saved configuration and restarting returned HTTP 200 | Invalid application import returned HTTP 503. Restoring the saved unit and restarting returned HTTP 200 after a readiness retry |
| Encoded media through HTTPS gateway | Missing, tampered, and expired sessions returned HTTP 401 for full and range requests. A verified session returned HTTP 206, `audio/mpeg`, and the exact 32 fixture bytes at `Content-Range: bytes 0-31/96703` | Same result |
| Browser playback | Chromium completed ALTCHA, played the encoded same-origin synthetic MP3, and resumed playback after a seek | Same result |
| Forwarded authority and scheme, first qualification run | Failed: WSGI saw `ct222.test` without the test port and scheme `http`. A client-supplied forwarded host reached the application. | Failed: WSGI saw scheme `https` but the host lacked the test port. Apache appended the canonical hostname to the client-supplied forwarded host. |

The locked pytest suite passed **151 tests in 12.19 s**. Ruff's format check
reported 16 files needing formatting on the pinned baseline. The first lint
invocation exited 1 and reported ten source findings. An additional E902
was caused by a stray argument in the probe. A corrected lint invocation
is pending.

## Operational comparison and outstanding evidence

- Packaged mod_wsgi follows the distribution's Apache and libpython ABI.
  Keep the interpreter, module, and compatible virtual environment together
  when patching or rolling back. A full Apache restart affects the
  application and Apache-served media.
- Gunicorn can restart the application without restarting Apache. Apache
  continues to own the media alias, while application requests can see a
  transient 503 during a Gunicorn restart. Check the service and Apache
  proxy independently during upgrades and rollback.
- Pending on CT 222: rerun ingress qualification after pinning the upstream
  test authority to `ct222.test:18443`, stripping the client-supplied
  `X-Forwarded-Host`, and limiting mod_wsgi's scheme trust to the gateway
  peer at `127.0.0.2`. Require HTTPS scheme and the full authority in both
  WSGI environments for normal and spoofed requests. Repeat session denial,
  exact range-byte and browser playback checks on both origins.
- The rollback rehearsal restored service configuration. It did not test
  rolling back a deployable release artifact. Issue #12 owns adoption of
  the selected runtime. The artifact and external consumer contract remains
  in issue #6.
