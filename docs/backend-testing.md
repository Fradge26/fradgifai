# Backend regression baseline

The Runtime checks workflow is the execution environment for issue #2. It installs the locked development dependencies and FFmpeg Ubuntu package `7:8.0.1-3ubuntu2`, then runs pytest twice in fresh Ubuntu 26.04 containers. Each execution has external networking disabled and mounts the checkout read-only. The existing dev-session check uses loopback inside the container.

The versioned input is [the fixture generator](../tests/generate_fixtures.py). It uses FFmpeg's `libmp3lame` encoder for short sine tones and ID3 tags, Pillow for solid-color JPEGs, and Mutagen to attach an embedded JPEG. Album paths and filenames include spaces, Unicode, URL-special characters, and mixed-case extensions. The suite generates fixtures in pytest's temporary directory and copies them into per-test state. To inspect the fixtures with the same locked environment and FFmpeg, run `python tests/generate_fixtures.py /tmp/new-fradgifai-fixtures` using a destination that does not exist.

The Flask test client exercises clean startup, the search page and its catalog, repeated rebuilds, homepage and track ordering, album metadata and artwork, invalid paths, and missing media. It also checks that retired routes and representative removed assets return `404`, and that the shared navigation markup omits both retired links. The runtime tests cover startup path overrides and isolation between development sessions. Mobile menu interaction, Apache media listings, and browser playback remain smoke checks for the deployed development build.

The catalogue regression tests cover lowercase, uppercase and mixed-case MP3 extensions. Albums with lowercase MP3 files keep their existing metadata source. Newly discovered albums use the same metadata and error handling as existing albums.

The album details regression tests check the original filename casing, track duration, album metadata, and default JPEG artwork for a direct request to an uppercase-only MP3 album. They also check that malformed tracks with case-variant extensions and track symlinks resolving outside the library are skipped while valid lowercase tracks remain available. If no tracks survive filtering, the endpoint returns HTTP 404 with `{"error": "No playable tracks found"}`.

The missing-album regression test checks that the album details endpoint returns HTTP 404 with the generic JSON body `{"error": "Album not found"}`.

CI runs `python -P -m coverage run --branch --source=flask_app -m pytest -o addopts= -p no:cacheprovider` followed by `python -P -m coverage report` on each pass. The log reports statements, missing lines, branch counts, partial branches, and missing line and branch locations. Coverage measures the pytest process, so the inherited subprocess checks do not contribute their application execution to these totals. [Coverage.py 7.13.5 release files](https://pypi.org/project/coverage/7.13.5/#files)
