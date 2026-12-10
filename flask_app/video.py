from flask import Blueprint, make_response, render_template

from .media_viewer import viewer_file
from .paths import MEDIA_DIR, VIDEO_DIRECTORIES, VIDEO_PLAYER_EXTENSIONS

video_bp = Blueprint("video", __name__)
@video_bp.get("/player")
def player():
    filename, media_url = viewer_file(MEDIA_DIR, VIDEO_PLAYER_EXTENSIONS, VIDEO_DIRECTORIES)
    response = make_response(
        render_template("video-player.html", filename=filename, media_url=media_url)
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
