#!/usr/bin/env bash
set -euo pipefail

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
artifact_dir=$(mktemp -d "${RUNNER_TEMP:-/tmp}/fradgifai-browser.XXXXXXXX")
image=fradgifai-browser-ci

docker build --tag "$image" --file "$repo/tests/browser/Dockerfile" - < <(
    tar -C "$repo" -cf - .python-version pyproject.toml uv.lock tests/browser/requirements.txt
)
printf 'Browser failure traces directory %s\n' "$artifact_dir"
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" \
    --mount "type=bind,src=$repo,dst=/source,readonly" \
    --mount "type=bind,src=$artifact_dir,dst=/traces" \
    --workdir /source --env HOME=/tmp --env PYTHONDONTWRITEBYTECODE=1 \
    --env FRADGIFAI_BROWSER_TRACES=/traces \
    "$image" /opt/venv/bin/python -m pytest -p no:cacheprovider tests/browser/playback.py
