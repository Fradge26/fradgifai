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
| Encoded media through HTTPS gateway | Anonymous range returned HTTP 401 HTML. With a verified session, the same range returned HTTP 206, `audio/mpeg`, and 32 bytes | Same result |
| Browser playback | Chromium completed ALTCHA, played the encoded same-origin synthetic MP3, and resumed playback after a seek | Same result |

The locked pytest suite passed **151 tests in 12.19 s**. Ruff's format check
reported 16 files needing formatting on the pinned baseline. The captured
output does not establish the lint exit status.

## Operational comparison and outstanding evidence

- Packaged mod_wsgi follows the distribution's Apache and libpython ABI.
  Keep the interpreter, module, and compatible virtual environment together
  when patching or rolling back. A full Apache restart affects the
  application and Apache-served media.
- Gunicorn can restart the application without restarting Apache. Apache
  continues to own the media alias, while application requests can see a
  transient 503 during a Gunicorn restart. Check the service and Apache
  proxy independently during upgrades and rollback.
- Pending on CT 222: Ruff lint exit status, effective WSGI HTTPS scheme and
  host, forwarded-header handling, and confirmation that the returned range
  matches the exact requested fixture bytes and Content-Range. Also pending:
  absence of media bytes for full and range requests with tampered or expired
  sessions. Record the observed results for both origins before accepting
  the ingress comparison.
- The rollback rehearsal restored service configuration. It did not test
  rolling back a deployable release artifact. Issue #12 owns adoption of
  the selected runtime. The artifact and external consumer contract remains
  in issue #6.
