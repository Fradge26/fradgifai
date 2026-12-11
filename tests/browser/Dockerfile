ARG runtime_image
FROM ${runtime_image}

# Keep browser tooling out of the application environment and runtime lock.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       apache2 media-types nodejs npm fonts-liberation libasound2t64 libatk-bridge2.0-0t64 \
       libatk1.0-0t64 libcairo2 libcups2t64 libdbus-1-3 libdrm2 libgbm1 \
       libglib2.0-0t64 libnspr4 libnss3 libpango-1.0-0 libx11-6 libxcb1 \
       libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 libxrandr2 \
    && rm -rf /var/lib/apt/lists/*

ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browser/chromium
RUN uv pip install --python /opt/venv/bin/python --no-deps \
      --target /opt/browser/wsgi gunicorn==23.0.0 \
    && npm install --prefix /opt/browser --no-audit --no-fund --ignore-scripts \
      playwright-core@1.58.2 \
    && /opt/browser/node_modules/.bin/playwright-core install --only-shell chromium
