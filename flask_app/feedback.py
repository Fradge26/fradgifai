"""Anonymous feature requests on the listener ingress."""

import hashlib
import hmac
import os
import secrets
import sqlite3
import time
import unicodedata
from contextlib import contextmanager

from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    make_response,
    redirect,
    render_template,
    request,
    url_for,
)
from itsdangerous import BadData, URLSafeTimedSerializer

from .feedback_store import (
    PAGE_SIZE,
    VOTABLE_STATUSES,
    WINDOW,
    list_requests,
    record_write,
    transaction,
    utc_timestamp,
)
from .paths import FEEDBACK_DIRECTORY

feedback_bp = Blueprint("feedback", __name__, url_prefix="/feedback")
COOKIE_NAME = "__Secure-fradgifai-feedback"
TITLE_LIMIT = 120
DESCRIPTION_LIMIT = 2000
MAX_ID = 2**63 - 1


def configure_feedback(app):
    app.config.update(
        FEEDBACK_SIGNING_KEY=os.environ.get("FRADGIFAI_FEEDBACK_SIGNING_KEY"),
        FEEDBACK_DIRECTORY=FEEDBACK_DIRECTORY,
    )
    app.register_blueprint(feedback_bp)

    @app.cli.command("prune-feedback-abuse")
    def prune_feedback_abuse():
        with feedback_database(write=True):
            pass


@contextmanager
def feedback_database(*, write=False):
    try:
        with transaction(current_app.config["FEEDBACK_DIRECTORY"], write=write) as db:
            yield db
    except OSError, ValueError, sqlite3.Error:
        abort(503, "Feedback is temporarily unavailable.")


@feedback_bp.before_request
def require_listener():
    key = current_app.config["FEEDBACK_SIGNING_KEY"]
    if request.environ.get("fradgifai.listener_ingress") is not True:
        abort(403)
    if not key:
        abort(503, "Feedback is temporarily unavailable.")
    g.feedback_signer = URLSafeTimedSerializer(key, salt="fradgifai-feedback-v1")
    try:
        g.feedback_token = g.feedback_signer.loads(
            request.cookies.get(COOKIE_NAME, ""), max_age=WINDOW
        )
    except BadData:
        g.feedback_token = None

    if request.method == "POST":
        request.max_content_length = 32768
        request.max_form_memory_size = 32768
        if request.mimetype != "application/x-www-form-urlencoded":
            abort(415)
        token = request.form.get("csrf", "")
        if (
            not g.feedback_token
            or not token.isascii()
            or not secrets.compare_digest(g.feedback_token, token)
        ):
            abort(403)


@feedback_bp.after_request
def prevent_caching(response):
    response.cache_control.no_store = True
    return response


def page_cursor():
    cursor = request.args.get("after", "0")
    if not cursor.isascii() or not cursor.isdecimal() or len(cursor) > 19:
        abort(400)
    value = int(cursor)
    if value > MAX_ID:
        abort(400)
    return value


@feedback_bp.get("/")
def index():
    with feedback_database() as db:
        rows = list_requests(db, page_cursor(), public=True)
    token = g.feedback_token or secrets.token_urlsafe(32)
    response = make_response(
        render_template(
            "feedback.html",
            requests=rows[:PAGE_SIZE],
            next_cursor=rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None,
            csrf=token,
            submitted=request.args.get("result") == "submitted",
            voted=request.args.get("result") == "voted",
            votable_statuses=VOTABLE_STATUSES,
            title_limit=TITLE_LIMIT,
            description_limit=DESCRIPTION_LIMIT,
        )
    )
    if not g.feedback_token and request.method == "GET":
        response.set_cookie(
            COOKIE_NAME,
            g.feedback_signer.dumps(token),
            max_age=WINDOW,
            path="/feedback/",
            secure=True,
            httponly=True,
            samesite="Strict",
        )
    return response


def validated_text(field, limit):
    value = unicodedata.normalize("NFC", request.form.get(field, "")).strip()
    if not 1 <= len(value) <= limit or any(
        unicodedata.category(char) == "Cc"
        and not (field == "description" and char in "\t\r\n")
        for char in value
    ):
        abort(400, f"Enter a {field} of 1 to {limit} characters.")
    return value


def digest(label, value):
    key = current_app.config["FEEDBACK_SIGNING_KEY"].encode()
    return hmac.new(key, f"{label}:{value}".encode(), hashlib.sha256).hexdigest()


def accept_write(db, action, duplicate_key):
    status = record_write(
        db, action, digest("browser", g.feedback_token), duplicate_key, int(time.time())
    )
    if status == 409:
        abort(status, "This request or vote has already been recorded recently.")
    if status == 429:
        abort(status, "Feedback write limit reached. Try again later.")


@feedback_bp.post("/requests")
def submit():
    title = validated_text("title", TITLE_LIMIT)
    description = validated_text("description", DESCRIPTION_LIMIT)
    normalized = [" ".join(value.casefold().split()) for value in (title, description)]
    fingerprint = digest("submission", "\n".join(normalized))
    with feedback_database(write=True) as db:
        accept_write(db, "submit", fingerprint)
        db.execute(
            """
            INSERT INTO requests (title, description, state, submitted_at)
            VALUES (?, ?, 'published', ?)
            """,
            (title, description, utc_timestamp()),
        )
    return redirect(url_for(".index", result="submitted"), code=303)


@feedback_bp.post("/requests/<int:request_id>/vote")
def vote(request_id):
    # Preserve the page when voting on older requests.
    after = page_cursor()
    if request_id > MAX_ID:
        abort(404)
    with feedback_database(write=True) as db:
        item = db.execute(
            "SELECT status FROM requests WHERE id = ? AND state = 'published'",
            (request_id,),
        ).fetchone()
        if item is None or item["status"] not in VOTABLE_STATUSES:
            abort(404)
        accept_write(db, "vote", digest("vote", f"{request_id}:{g.feedback_token}"))
        db.execute("UPDATE requests SET votes = votes + 1 WHERE id = ?", (request_id,))
    return redirect(url_for(".index", after=after, result="voted"), code=303)
