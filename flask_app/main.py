import re
from pathlib import Path

from flask import Flask, abort, jsonify, send_from_directory
from werkzeug.security import safe_join

from .api import music_bp
from .feedback import configure_feedback
from .home import home_bp
from .owner_admin import configure_owner_admin
from .paths import (
    ALBUM_ART_DIR,
    DEFAULT_ALBUM_ART_DIR,
    DEFAULT_ALBUMS_JSON_PATH,
    STATIC_DIR,
    catalog_file,
    symlink_free,
    unlinked_regular_file,
)
from .pdf import pdf_bp
from .search import search_bp
from .search_index import read_index, rebuild_search
from .video import video_bp

CATALOG_STATIC_PATH = DEFAULT_ALBUMS_JSON_PATH.relative_to(STATIC_DIR)
ART_STATIC_DIR = DEFAULT_ALBUM_ART_DIR.relative_to(STATIC_DIR)


class FradgifApp(Flask):
    def log_exception(self, exc_info):
        # Request paths and exception text may contain private library details.
        self.logger.error("Unhandled application error")

    def send_static_file(self, filename):
        # Classify the same normalized path that Werkzeug would serve.
        normalized = safe_join("", filename)
        if normalized is None:
            abort(404)
        relative = Path(normalized)
        if relative == CATALOG_STATIC_PATH:
            try:
                snapshot = read_index()
            except FileNotFoundError:
                pass
            except OSError, ValueError, RuntimeError:
                abort(503)
            else:
                response = jsonify(albums=snapshot["albums"])
                response.cache_control.private = True
                response.cache_control.no_store = True
                return response
            try:
                catalog = catalog_file()
            except OSError, ValueError:
                abort(404)
            response = send_from_directory(
                catalog.parent,
                catalog.name,
                mimetype="application/json",
                max_age=0,
            )
            response.cache_control.private = True
            response.cache_control.no_store = True
            return response

        if relative.is_relative_to(ART_STATIC_DIR):
            artwork = relative.relative_to(ART_STATIC_DIR).as_posix()
            if artwork == "default_album_art.jpg":
                directory = DEFAULT_ALBUM_ART_DIR
            elif re.fullmatch(r"[0-9a-f]{12}\.jpg", artwork):
                directory = ALBUM_ART_DIR
            else:
                abort(404)
            if not unlinked_regular_file(directory / artwork):
                abort(404)
            response = send_from_directory(directory, artwork, max_age=0)
            response.cache_control.private = True
            response.cache_control.no_store = True
            return response

        # Static symlinks can alias generated state under other URLs.
        if not symlink_free(STATIC_DIR / relative):
            abort(404)
        return super().send_static_file(normalized)


app = FradgifApp(
    __name__,
    static_folder=STATIC_DIR,
    template_folder="templates",
)

app.register_blueprint(home_bp, url_prefix="/")
app.register_blueprint(music_bp, url_prefix="/music")
app.register_blueprint(video_bp, url_prefix="/video")
app.register_blueprint(pdf_bp, url_prefix="/pdf")
app.register_blueprint(search_bp)
configure_feedback(app)
configure_owner_admin(app)
app.cli.add_command(rebuild_search)


if __name__ == "__main__":
    app.run(debug=True)
