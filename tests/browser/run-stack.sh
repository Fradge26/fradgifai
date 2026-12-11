#!/usr/bin/env bash
set -euo pipefail

BROWSER_STATE=$(mktemp -d)
export BROWSER_STATE
export FRADGIFAI_MEDIA_DIR="$BROWSER_STATE/library/media"
export FRADGIFAI_SEARCH_INDEX_PATH="$BROWSER_STATE/generated/search.json"
export FRADGIFAI_CATALOG_PATH="$BROWSER_STATE/generated/albums.json"
export FRADGIFAI_ART_DIR="$BROWSER_STATE/generated/art"
export PYTHONPATH=/opt/browser/wsgi:/source:/source/tests
python=/opt/venv/bin/python
apache_pid=
wsgi_pid=

cleanup() {
    for pid in "$apache_pid" "$wsgi_pid"; do
        if [[ -n "$pid" ]]; then
            kill "$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        fi
    done
    rm -rf -- "$BROWSER_STATE"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if ! "$python" -c '
import os
from pathlib import Path
from generate_fixtures import generate

generate(Path(os.environ["FRADGIFAI_MEDIA_DIR"]).parent, folder_track_duration=12)
' > "$BROWSER_STATE/setup.log" 2>&1 ||
    ! "$python" -m flask --app flask_app.main rebuild-search >> "$BROWSER_STATE/setup.log" 2>&1; then
    echo "Browser fixture generation or search rebuild failed" >&2
    exit 1
fi

"$python" -c 'from gunicorn.app.wsgiapp import run; run()' --bind 127.0.0.1:8081 flask_app.main:app \
    > "$BROWSER_STATE/wsgi.log" 2>&1 &
wsgi_pid=$!
apache2 -f /source/tests/browser/apache.conf -DFOREGROUND \
    > "$BROWSER_STATE/apache.log" 2>&1 &
apache_pid=$!

for attempt in {1..50}; do
    if curl --silent --fail --max-time 1 http://127.0.0.1:8080/ --output /dev/null; then
        NODE_PATH=/opt/browser/node_modules timeout 120s node tests/browser/playback.cjs
        exit
    fi
    if ! kill -0 "$apache_pid" "$wsgi_pid" 2>/dev/null; then
        break
    fi
    sleep 0.2
done
echo "Loopback Apache and Gunicorn did not become ready" >&2
exit 1
