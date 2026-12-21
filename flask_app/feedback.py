"""Anonymous requests on the listener ingress."""

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from urllib.parse import urlsplit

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
    CONTENT_STATUSES,
    PAGE_SIZE,
    STATUSES,
    VOTABLE_STATUSES,
    WINDOW,
    has_public_requests,
    list_requests,
    record_write,
    request_page,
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
        abort(503, "Requests are temporarily unavailable.")


@feedback_bp.before_request
def require_listener():
    key = current_app.config["FEEDBACK_SIGNING_KEY"]
    if request.environ.get("fradgifai.listener_ingress") is not True:
        abort(403)
    if not key:
        abort(503, "Requests are temporarily unavailable.")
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


CATEGORIES = {
    "film": "Film",
    "tv": "TV",
    "music": "Music",
    "sheet_music": "Sheet Music",
}
FIELDS = {
    "film": ("year", "imdb"),
    "tv": ("year", "season", "episode", "imdb", "thetvdb"),
    "music": ("artist", "year", "catalogue_number", "discogs"),
    "sheet_music": (
        "instrument",
        "composer",
        "arranger",
        "difficulty",
        "key",
        "musescore",
    ),
}
PROVIDERS = {
    "imdb": "IMDb",
    "thetvdb": "TheTVDB",
    "discogs": "Discogs",
    "musescore": "MuseScore",
}


def listing_options(section="features"):
    extra = {}
    statuses = STATUSES
    if section != "features":
        category = request.args.get("category", "all")
        categories = ["all", *CATEGORIES]
        statuses = CONTENT_STATUSES
        if section == "owner":
            statuses = (*STATUSES, "fulfilled")
            categories.append("feature")
            state = request.args.get("state", "all")
            if state not in ("all", "published", "hidden", "pending"):
                abort(400)
            extra["state"] = state
        if category not in categories:
            abort(400)
        extra["category"] = category
    q = request.args.get("q", "").strip()
    if len(q) > 120:
        abort(400)
    if q:
        extra["q"] = q
    status = request.args.get("status", "all")
    sort = request.args.get("sort", "newest")
    if status not in ("all", *statuses) or sort not in ("newest", "votes"):
        abort(400)
    page = number_arg("page", 1, minimum=1, maximum=MAX_ID // PAGE_SIZE)
    return {"status": status, "sort": sort, "page": page, **extra}


def render_requests(section, view, **context):
    token = g.feedback_token or secrets.token_urlsafe(32)
    response = make_response(
        render_template(
            "feedback.html",
            section=section,
            categories=CATEGORIES,
            fields=FIELDS,
            providers=PROVIDERS,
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
            rows, options["page"] = request_page(db, **options, focus=focus)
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


@feedback_bp.get("/content/new")
def new_content():
    return render_requests("content", "new")


@feedback_bp.get("/content/")
def content():
    return browse("content")


def browse(section):
    options = listing_options(section)
    focus = number_arg("focus", None, minimum=1)
    with feedback_database() as db:
        rows, options["page"] = request_page(
            db, section=section, focus=focus, **options
        )
    if rows is None:
        abort(404)
    items = [dict(row) for row in rows[:PAGE_SIZE]]
    for item in items:
        item["metadata"] = json.loads(item["metadata"])
    result = request.args.get("result")
    context = dict(
        requests=items,
        has_next=len(rows) > PAGE_SIZE,
        options=options,
        submitted=result == "submitted" and focus is not None,
        voted=result == "voted",
        votable_statuses=VOTABLE_STATUSES,
        statuses=("all", *CONTENT_STATUSES),
    )
    if section == "owner":
        context.update(
            statuses=("all", *STATUSES, "fulfilled"),
            categories={"feature": "Feature", **CATEGORIES},
            providers=PROVIDERS,
            section=section,
        )
        return render_template("manage_requests.html", **context)
    return render_requests(section, view="existing", **context)


def content_details(category):
    if category not in CATEGORIES:
        abort(400, "Choose a content category.")
    details = {}
    for field in FIELDS[category]:
        if not request.form.get(field, "").strip() and field != "artist":
            continue
        value = validated_text(field, 500 if field in PROVIDERS else TITLE_LIMIT)
        if field in PROVIDERS:
            try:
                url = urlsplit(value)
                domain = field + ".com"
                valid = (
                    url.scheme in ("http", "https")
                    and url.netloc.lower() in (domain, "www." + domain)
                    and not any(c.isspace() for c in value)
                )
            except ValueError:
                valid = False
            if not valid:
                abort(400, f"Enter a valid {PROVIDERS[field]} URL.")
        if field in ("year", "season", "episode"):
            if (
                not value.isascii()
                or not value.isdecimal()
                or len(value) > 4
                or (field == "year" and len(value) != 4)
                or (field != "season" and int(value) == 0)
            ):
                abort(400, f"Check the {field} number.")
            value = str(int(value))
        details[field] = value
    if "episode" in details and "season" not in details:
        abort(400, "Enter a season for this episode.")
    return details


def validated_text(field, limit):
    value = unicodedata.normalize("NFC", request.form.get(field, "")).strip()
    if not 1 <= len(value) <= limit or any(
        unicodedata.category(char) == "Cc"
        and not (field in ("description", "notes") and char in "\t\r\n")
        for char in value
    ):
        if field == "artist":
            abort(400, "Enter an artist name of up to 120 characters.")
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
        abort(status, "Request limit reached. Try again later.")


@feedback_bp.post("/content/")
def submit_content():
    return submit("content")


@feedback_bp.post("/")
def submit(section="features"):
    try:
        title = validated_text("title", TITLE_LIMIT)
        category = "feature"
        details = {}
        if section == "content":
            category = request.form.get("category", "")
            details = content_details(category)
            description = (
                validated_text("notes", DESCRIPTION_LIMIT)
                if request.form.get("notes", "").strip()
                else ""
            )
        else:
            description = validated_text("description", DESCRIPTION_LIMIT)
        normalized = [
            " ".join(value.casefold().split()) for value in (title, description)
        ]
        if section == "content":
            normalized = [
                category,
                *normalized,
                json.dumps(details, sort_keys=True).casefold(),
            ]
        fingerprint = digest("submission", "\n".join(normalized))
        with feedback_database(write=True) as db:
            accept_write(db, "submit", fingerprint)
            request_id = db.execute(
                """
                INSERT INTO requests (title, description, state, submitted_at, category, metadata)
                VALUES (?, ?, 'published', ?, ?, ?)
                """,
                (title, description, utc_timestamp(), category, json.dumps(details)),
            ).lastrowid
    except (BadRequest, Conflict, TooManyRequests) as error:
        response = render_requests(
            section,
            "new",
            error=error.description,
            title=request.form.get("title", ""),
            description=request.form.get("description", ""),
        )
        response.status_code = error.code
        return response
    return redirect(
        url_for(
            ".content" if section == "content" else ".index",
            result="submitted",
            focus=request_id,
            _anchor=f"request-{request_id}",
        ),
        code=303,
    )


@feedback_bp.post("/<int:request_id>/vote")
def vote(request_id):
    after = page_cursor()
    if request_id > MAX_ID:
        abort(404)
    with feedback_database(write=True) as db:
        item = db.execute(
            "SELECT status, category FROM requests WHERE id = ? AND state = 'published'",
            (request_id,),
        ).fetchone()
        if item is None or item["status"] not in VOTABLE_STATUSES:
            abort(404)
        content_vote = item["category"] != "feature"
        options = listing_options("content" if content_vote else "features")
        try:
            accept_write(db, "vote", digest("vote", f"{request_id}:{g.feedback_token}"))
        except (Conflict, TooManyRequests) as error:
            message = (
                "You already voted for this request recently."
                if error.code == 409
                else "Vote limit reached. Please try again later."
            )
            listing = ".content" if content_vote else ".index"
            if after:
                options["after"] = after
            return render_template(
                "vote_error.html",
                message=message,
                back=url_for(listing, **options, _anchor=f"request-{request_id}"),
            ), error.code
        db.execute("UPDATE requests SET votes = votes + 1 WHERE id = ?", (request_id,))
    if after:
        options["after"] = after
    return redirect(
        url_for(".content" if content_vote else ".index", **options, result="voted"),
        code=303,
    )
