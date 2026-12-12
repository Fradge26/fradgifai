#!/usr/bin/env bash
set -euo pipefail

python=/opt/venv/bin/python
test "$(uname -m)" = x86_64
test "$("$python" --version)" = 'Python 3.14.4'
uv export --locked --no-default-groups --no-emit-project --no-header \
    --output-file /build/requirements-release.txt
uv tool run --python "$python" --from pip==25.3 pip download \
    --require-hashes --only-binary=:all: --dest /build/wheelhouse \
    -r /build/requirements-release.txt
"$python" scripts/build_release.py /source /build /build/release \
    "$GITHUB_SHA" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT"
uv tool run --python "$python" --from pip-audit==2.10.0 pip-audit \
    --require-hashes --disable-pip --strict --format json \
    --output /build/release/advisories.json -r /build/requirements-release.txt
