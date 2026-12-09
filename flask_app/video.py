from pathlib import Path
from urllib.parse import quote

from flask import Blueprint, abort, make_response, render_template, request

from .paths import MEDIA_DIR, VIDEO_DIRECTORIES, VIDEO_EXTENSIONS

video_bp = Blueprint("video", __name__)
PLAYER_EXTENSIONS = VIDEO_EXTENSIONS | {".m4v"}


@video_bp.get("/player")
def player():
    files = request.args.getlist("file")
    if len(files) != 1:
        abort(400)

    # Flask has already decoded the query parameter. Encode the media URL only
    # after validating the filesystem path.
    media_path = files[0]
    parts = media_path.split("/")
    if (
        len(parts) < 4
        or parts[:2] != ["", "media"]
        or parts[2] not in VIDEO_DIRECTORIES
        or any(part in {"", ".", ".."} for part in parts[3:])
        or "\\" in media_path
        or any(ord(char) < 32 or ord(char) == 127 for char in media_path)
        or Path(parts[-1]).suffix.lower() not in PLAYER_EXTENSIONS
    ):
        abort(400)

    try:
        root = MEDIA_DIR.resolve(strict=True)
        target = root.joinpath(*parts[2:])
        if target.resolve(strict=True) != target or not target.is_file():
            abort(404)
    except (OSError, ValueError, RuntimeError):
        abort(404)

    response = make_response(
        render_template("video-player.html", filename=target.name, media_url=quote(media_path))
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
