"""Owner-only routes for requests authenticated by the private Ops ingress."""

import logging
import os
import secrets

from click import ClickException
from flask import Blueprint, abort, current_app, g, jsonify, request
from itsdangerous import BadData, URLSafeTimedSerializer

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
