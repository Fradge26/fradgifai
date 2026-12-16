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
from werkzeug.exceptions import BadRequest, Conflict, TooManyRequests

from .feedback_store import (
    PAGE_SIZE,
    STATUSES,
    VOTABLE_STATUSES,
    WINDOW,
    has_public_requests,
    list_requests,
    public_request_page,
    record_write,
    transaction,
    utc_timestamp,
)
from .paths import FEEDBACK_DIRECTORY

feedback_bp = Blueprint("feedback", __name__, url_prefix="/requests")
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

    def old_link(suffix):
        require_listener()
        response = redirect(
            "/requests/"
            + suffix
            + (
                "?" + request.query_string.decode("latin1")
                if request.query_string
                else ""
            )
        )
        return prevent_caching(response)

    for suffix in ("", "new", "availability", "content/", "content/new"):
        app.add_url_rule(
            "/feedback/" + suffix, view_func=old_link, defaults={"suffix": suffix}
        )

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


def number_arg(name, default, minimum=0, maximum=MAX_ID):
    raw = request.args.get(name)
    if raw is None:
        return default
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 19:
        abort(400)
    value = int(raw)
    if not minimum <= value <= maximum:
        abort(400)
    return value


def page_cursor():
    return number_arg("after", 0)


def listing_options():
    status = request.args.get("status", "all")
    sort = request.args.get("sort", "newest")
    if status not in ("all", *STATUSES) or sort not in ("newest", "votes"):
        abort(400)
    page = number_arg("page", 1, minimum=1, maximum=MAX_ID // PAGE_SIZE)
    return {"status": status, "sort": sort, "page": page}


def render_requests(section, view, **context):
    token = g.feedback_token or secrets.token_urlsafe(32)
    response = make_response(
        render_template(
            "feedback.html",
            section=section,
            view=view,
            csrf=token,
            title_limit=TITLE_LIMIT,
            description_limit=DESCRIPTION_LIMIT,
            **context,
        )
    )
    if not g.feedback_token and request.method == "GET":
        response.set_cookie(
            COOKIE_NAME,
            g.feedback_signer.dumps(token),
            max_age=WINDOW,
            path="/requests/",
            secure=True,
            httponly=True,
            samesite="Strict",
        )
    return response


@feedback_bp.get("/availability")
def availability():
    return "", 204


@feedback_bp.get("/")
def index():
    options = listing_options()
    focus = number_arg("focus", None, minimum=1)
    after = page_cursor()
    # Old links use ascending ID cursors. Filter and sort forms start a numbered list.
    legacy_bookmark = (
        after > 0
        and focus is None
        and options == {"status": "all", "sort": "newest", "page": 1}
    )
    with feedback_database() as db:
        if legacy_bookmark:
            rows = list_requests(db, after, public=True)
            options["after"] = after
        else:
            rows, options["page"] = public_request_page(db, **options, focus=focus)
        filter_empty = (
            rows == [] and options["status"] != "all" and has_public_requests(db)
        )
    if rows is None:
        abort(404)
    if not rows and options["page"] > 1:
        return redirect(
            url_for(".index", status=options["status"], sort=options["sort"])
        )
    result = request.args.get("result")
    return render_requests(
        "features",
        "existing",
        requests=rows[:PAGE_SIZE],
        has_next=len(rows) > PAGE_SIZE,
        filter_empty=filter_empty,
        options=options,
        submitted=result == "submitted" and focus is not None,
        voted=result == "voted",
        votable_statuses=VOTABLE_STATUSES,
        statuses=("all", "pending", "approved", "implemented", "rejected"),
    )


@feedback_bp.get("/new")
def new():
    return render_requests("features", "new")


@feedback_bp.get("/content/", defaults={"view": "existing"})
@feedback_bp.get("/content/new", defaults={"view": "new"})
def content(view):
    return render_requests("content", view)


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


@feedback_bp.post("/")
def submit():
    try:
        title = validated_text("title", TITLE_LIMIT)
        description = validated_text("description", DESCRIPTION_LIMIT)
        normalized = [
            " ".join(value.casefold().split()) for value in (title, description)
        ]
        fingerprint = digest("submission", "\n".join(normalized))
        with feedback_database(write=True) as db:
            accept_write(db, "submit", fingerprint)
            request_id = db.execute(
                """
                INSERT INTO requests (title, description, state, submitted_at)
                VALUES (?, ?, 'published', ?)
                """,
                (title, description, utc_timestamp()),
            ).lastrowid
    except (BadRequest, Conflict, TooManyRequests) as error:
        response = render_requests(
            "features",
            "new",
            error=error.description,
            title=request.form.get("title", ""),
            description=request.form.get("description", ""),
        )
        response.status_code = error.code
        return response
    return redirect(
        url_for(
            ".index",
            result="submitted",
            focus=request_id,
            _anchor=f"request-{request_id}",
        ),
        code=303,
    )


@feedback_bp.post("/<int:request_id>/vote")
def vote(request_id):
    options = listing_options()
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
    if after:
        options["after"] = after
    return redirect(url_for(".index", **options, result="voted"), code=303)
