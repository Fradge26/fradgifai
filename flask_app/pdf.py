from flask import Blueprint, make_response, render_template

from .media_viewer import viewer_file
from .paths import MEDIA_DIR

pdf_bp = Blueprint("pdf", __name__)


@pdf_bp.get("/viewer")
def viewer():
    filename, media_url = viewer_file(MEDIA_DIR, {".pdf"})
    response = make_response(
        render_template("pdf-viewer.html", filename=filename, media_url=media_url)
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
