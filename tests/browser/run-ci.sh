#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
revision=${GITHUB_SHA:-$(git rev-parse HEAD)}
image="fradgifai-browser:$revision"

docker build --build-arg "runtime_image=fradgifai-ci:$revision" \
    --tag "$image" --file tests/browser/Dockerfile tests/browser
docker run --rm --init --network none --cap-drop ALL \
    --security-opt no-new-privileges --user 65534:65534 \
    --mount "type=bind,src=$PWD,dst=/source,readonly" --workdir /source \
    --env HOME=/tmp --env PYTHONDONTWRITEBYTECODE=1 --env LC_ALL=C.UTF-8 \
    "$image" bash tests/browser/run-stack.sh
