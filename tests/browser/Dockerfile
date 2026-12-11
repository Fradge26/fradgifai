FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
RUN apt-get update && apt-get install -y --no-install-recommends \
    apache2 ca-certificates curl ffmpeg=7:8.0.1-3ubuntu2 zlib1g
RUN curl -fsSL https://astral.sh/uv/0.13.13/install.sh --output /tmp/install-uv.sh \
    && UV_UNMANAGED_INSTALL=/usr/local/bin sh /tmp/install-uv.sh \
    && rm /tmp/install-uv.sh
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_PROJECT_ENVIRONMENT=/opt/venv \
    PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
WORKDIR /locked
COPY .python-version pyproject.toml uv.lock ./
COPY tests/browser/requirements.txt browser-requirements.txt
RUN uv python install "$(cat .python-version)" \
    && uv sync --locked --no-install-project \
    && uv pip install --python /opt/venv/bin/python --no-deps -r browser-requirements.txt \
    && uv pip check --python /opt/venv/bin/python \
    && /opt/venv/bin/python -m playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*
