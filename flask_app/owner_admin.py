"""Owner-only routes for requests authenticated by the private Ops ingress."""

import logging
import os
import secrets

from click import ClickException
from flask import Blueprint, abort, current_app, g, jsonify, request
from itsdangerous import BadData, URLSafeTimedSerializer

from .feedback import MAX_ID, feedback_database, page_cursor
from .feedback_store import PAGE_SIZE, list_requests
from .search_index import rebuild_snapshot

owner_admin_bp = Blueprint("owner_admin", __name__, url_prefix="/admin")
AUDIT_LOG = logging.getLogger("fradgifai.owner_audit")
COOKIE_NAME = "__Secure-fradgifai-owner"
SESSION_SECONDS = 900


def configure_owner_admin(app):
    app.config.update(
        OWNER_ADMIN_PRINCIPAL=os.environ.get("FRADGIFAI_OWNER_ADMIN_PRINCIPAL"),
        OWNER_ADMIN_SIGNING_KEY=os.environ.get("FRADGIFAI_OWNER_ADMIN_SIGNING_KEY"),
    )
    app.register_blueprint(owner_admin_bp)


@owner_admin_bp.before_request
def authorize_owner():
    principal = current_app.config["OWNER_ADMIN_PRINCIPAL"]
    signing_key = current_app.config["OWNER_ADMIN_SIGNING_KEY"]
    # The origin adapter sets these WSGI variables after authenticating the
    # owner. HTTP headers only populate HTTP_* entries and are never trusted.
    if (
        not principal
        or not signing_key
        or request.environ.get("fradgifai.owner_ingress") is not True
        or request.environ.get("REMOTE_USER") != principal
    ):
        abort(403)

    g.owner_principal = principal
    g.owner_signer = URLSafeTimedSerializer(signing_key, salt="fradgifai-owner-v1")

    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        try:
            session = g.owner_signer.loads(
                request.cookies.get(COOKIE_NAME, ""), max_age=SESSION_SECONDS
            )
        except BadData:
            abort(403)
        csrf = request.headers.get("X-CSRF-Token", "")
        if (
            session["owner"] != principal
            or not csrf.isascii()
            or not secrets.compare_digest(session["csrf"], csrf)
        ):
            abort(403)


@owner_admin_bp.after_request
def prevent_caching(response):
    response.cache_control.no_store = True
    return response


@owner_admin_bp.get("/")
def start_session():
    if request.method == "HEAD":
        return "", 200

    csrf = secrets.token_urlsafe(32)
    session = g.owner_signer.dumps({"owner": g.owner_principal, "csrf": csrf})
    response = jsonify(csrf_token=csrf)
    response.set_cookie(
        COOKIE_NAME,
        session,
        max_age=SESSION_SECONDS,
        path="/admin/",
        secure=True,
        httponly=True,
        samesite="Strict",
    )
    return response


@owner_admin_bp.post("/rebuild-search")
def rebuild():
    try:
        rebuild_snapshot()
    except ClickException:
        AUDIT_LOG.warning("owner action=rebuild-search outcome=failed")
        return jsonify(error="Search rebuild unavailable"), 503

    AUDIT_LOG.warning("owner action=rebuild-search outcome=succeeded")
    return jsonify(status="rebuilt")


@owner_admin_bp.get("/feedback")
def feedback_queue():
    with feedback_database() as db:
        rows = list_requests(db, page_cursor(), public=False)
    return jsonify(
        requests=[dict(row) for row in rows[:PAGE_SIZE]],
        next_after=rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None,
    )


@owner_admin_bp.post("/feedback/<int:request_id>/<action>")
def moderate_feedback(request_id, action):
    if request_id > MAX_ID or action not in {"publish", "hide", "delete"}:
        abort(404)
    with feedback_database(write=True) as db:
        if action == "delete":
            result = db.execute("DELETE FROM requests WHERE id = ?", (request_id,))
        else:
            state = "published" if action == "publish" else "hidden"
            result = db.execute(
                "UPDATE requests SET state = ? WHERE id = ?", (state, request_id)
            )
        if not result.rowcount:
            abort(404)
    AUDIT_LOG.warning("owner action=feedback-%s outcome=succeeded", action)
    return jsonify(status=action)
