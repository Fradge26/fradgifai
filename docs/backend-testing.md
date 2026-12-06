# Backend regression baseline

The Runtime checks workflow is the execution environment for issue #2. It installs the locked development dependencies and FFmpeg Ubuntu package `7:8.0.1-3ubuntu2`, then runs pytest twice in fresh Ubuntu 26.04 containers. Each execution has external networking disabled and mounts the checkout read-only. The existing dev-session check uses loopback inside the container.

The versioned input is [the fixture generator](../tests/generate_fixtures.py). It uses FFmpeg's `libmp3lame` encoder for short sine tones and ID3 tags, Pillow for solid-color JPEGs, and Mutagen to attach an embedded JPEG. Album paths and filenames include spaces, Unicode, URL-special characters, and mixed-case extensions. Scratch logs use fixed dates and documentation-range addresses. The suite generates fixtures in pytest's temporary directory and copies them into per-test state. To inspect the fixtures with the same locked environment and FFmpeg, run `python tests/generate_fixtures.py /tmp/new-fradgifai-fixtures` using a destination that does not exist.

The Flask test client exercises clean startup, the search page and its catalog, repeated rebuilds, homepage and track ordering, album metadata and artwork, invalid paths, missing media, log selection, and geolocation failures. The inherited runtime tests also exercise startup path overrides and isolation between live dev sessions. Browser playback and Cast are outside this backend baseline.

| Strict expected failure | Follow-up |
| --- | --- |
| An absent album currently returns a server error where the test expects HTTP 404. | [#7](backlog.md#7-stabilise-album-details-artwork-and-name-handling) |
| The catalog currently omits an album whose only track has an uppercase MP3 extension. | [#7](backlog.md#7-stabilise-album-details-artwork-and-name-handling) |
| Album details currently returns HTTP 500 for an album whose only track has an uppercase MP3 extension. | [#7](backlog.md#7-stabilise-album-details-artwork-and-name-handling) |

CI runs `python -P -m coverage run --branch --source=flask_app -m pytest -o addopts= -p no:cacheprovider` followed by `python -P -m coverage report` on each pass. The log reports statements, missing lines, branch counts, partial branches, and missing line and branch locations. Coverage measures the pytest process, so the inherited subprocess checks do not contribute their application execution to these totals. [Coverage.py 7.13.5 release files](https://pypi.org/project/coverage/7.13.5/#files)
