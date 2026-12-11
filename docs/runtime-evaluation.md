# Python 3.14 runtime evaluation on Ubuntu 26.04

## Recommendation

Retain Python 3.14.4 with Ubuntu's packaged Apache/mod_wsgi for issue #12,
subject to owner and Ops review. It matches CT 219's existing topology and
passed the guest checks with the qualified proxy configuration. Gunicorn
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
  The verifier ran as a systemd dynamic user. The checkout was root-owned
  with mode 0755 and synthetic state was owned by `www-data` with mode 0750.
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
| Forwarded authority and scheme, corrected configuration | Passed: WSGI saw `ct222.test:18443` and scheme `https` for both normal and spoofed requests. No forwarded host reached the application. | Passed: WSGI saw the same authority and scheme. The forwarded host contained only the canonical authority for both requests. |

The locked pytest suite passed **151 tests in 12.19 s**. The corrected Ruff
lint check exited 1 with **10 source findings**, and the format check
reported **16 files needing formatting** on the pinned baseline. The first
lint probe's extra E902 was caused by a stray argument and did not recur.

## Qualified proxy configuration and operational comparison

Nginx supplied the fixed HTTPS test authority `ct222.test:18443`, overwrote
`X-Forwarded-Proto` with `https`, and stripped the incoming
`X-Forwarded-Host`. The mod_wsgi vhost trusted the scheme header only from
the Nginx peer at `127.0.0.2`. After these changes, both origins again
passed session denial, exact range delivery, and Chromium playback and
seek. The test proxy settings were retained on CT 222 and the temporary
diagnostic was removed.

- Packaged mod_wsgi follows the distribution's Apache and libpython ABI.
  Keep the interpreter, module, and compatible virtual environment together
  when patching or rolling back. A full Apache restart affects the
  application and Apache-served media.
- Gunicorn can restart the application without restarting Apache. Apache
  continues to own the media alias, while application requests can see a
  transient 503 during a Gunicorn restart. Check the service and Apache
  proxy independently during upgrades and rollback.
- The rollback rehearsal covered service configuration. Issue #12 owns
  adoption of the selected runtime and proxy configuration, using the
  deployment's actual HTTPS authority. Release artifact rollback and the
  external consumer contract remain in issue #6.
