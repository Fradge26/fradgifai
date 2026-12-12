"""Run a loopback development server with disposable state."""

import os
import signal
from pathlib import Path
from tempfile import TemporaryDirectory

from werkzeug.serving import WSGIRequestHandler, make_server


class PrivateRequestHandler(WSGIRequestHandler):
    def log(self, type, message, *args):
        # Werkzeug request diagnostics include peer addresses and raw URLs.
        pass


def stop_session(signum, frame):
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGTERM, stop_session)
    try:
        with TemporaryDirectory(prefix="fradgifai-") as directory:
            root = Path(directory)
            paths = {
                "FRADGIFAI_MEDIA_DIR": root / "media",
                "FRADGIFAI_CATALOG_PATH": root / "catalog" / "albums.json",
                "FRADGIFAI_SEARCH_INDEX_PATH": root / "catalog" / "search.json",
                "FRADGIFAI_ART_DIR": root / "art",
            }
            for path in (root / "media", root / "catalog", root / "art"):
                path.mkdir()
            os.environ.update({key: str(path) for key, path in paths.items()})

            from .main import app

            with make_server(
                "127.0.0.1", 0, app, request_handler=PrivateRequestHandler
            ) as server:
                print(f"Session state: {root}", flush=True)
                print(f"Listening on http://127.0.0.1:{server.server_port}", flush=True)
                server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
