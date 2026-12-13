import re
import sqlite3
from contextlib import closing

import pytest

from flask_app import main
from flask_app.feedback import COOKIE_NAME
from flask_app.feedback_store import WINDOW

LISTENER = {"fradgifai.listener_ingress": True}
OWNER = {"fradgifai.owner_ingress": True, "REMOTE_USER": "owner"}
LISTENER_URL = "https://listener.example.test"
OWNER_URL = "https://admin.example.test"


@pytest.fixture
def feedback(backend, monkeypatch, tmp_path):
    for key, value in {
        "FEEDBACK_SIGNING_KEY": "synthetic-feedback-key",
        "FEEDBACK_DIRECTORY": tmp_path / "feedback",
        "OWNER_ADMIN_PRINCIPAL": "owner",
        "OWNER_ADMIN_SIGNING_KEY": "synthetic-admin-key",
    }.items():
        monkeypatch.setitem(main.app.config, key, value)
    return backend


def listener(client, method, route="/feedback/", **kwargs):
    return client.open(
        route,
        method=method,
        base_url=LISTENER_URL,
        environ_overrides=LISTENER,
        **kwargs,
    )


def owner(client, method, route="/admin/feedback", **kwargs):
    return client.open(
        route, method=method, base_url=OWNER_URL, environ_overrides=OWNER, **kwargs
    )


def browser_token(client):
    response = listener(client, "GET")
    assert response.status_code == 200
    assert "no-store" in response.headers["Cache-Control"]
    cookie = response.headers.get("Set-Cookie")
    if cookie:
        for flag in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/feedback/"):
            assert flag in cookie
    return re.search(rb'name="csrf" value="([^"]+)"', response.data)[1].decode()


def submit(client, token, title="<script>unsafe</script>", description="A request."):
    return listener(
        client,
        "POST",
        "/feedback/requests",
        data={"csrf": token, "title": title, "description": description},
    )


def vote(client, token):
    return listener(
        client,
        "POST",
        "/feedback/requests/1/vote",
        data={"csrf": token},
    )


def owner_headers(client):
    entry = owner(client, "GET", "/admin/")
    return {"X-CSRF-Token": entry.json["csrf_token"]}


def test_feedback_moderation_and_voting(feedback):
    csrf = browser_token(feedback)
    assert submit(feedback, csrf).status_code == 303
    assert submit(feedback, csrf, title=" <SCRIPT>unsafe</script>").status_code == 409
    assert b"unsafe" not in listener(feedback, "GET").data
    assert vote(feedback, csrf).status_code == 404

    rows = owner(feedback, "GET").json["requests"]
    assert rows == [
        {
            "id": 1,
            "title": "<script>unsafe</script>",
            "description": "A request.",
            "state": "pending",
            "votes": 0,
        }
    ]
    publish = "/admin/feedback/1/publish"
    assert owner(feedback, "POST", publish).status_code == 403
    headers = owner_headers(feedback)
    assert owner(feedback, "POST", publish, headers=headers).status_code == 200

    page = listener(feedback, "GET").data
    assert b"&lt;script&gt;unsafe&lt;/script&gt;" in page
    assert b"<script>unsafe</script>" not in page
    assert vote(feedback, csrf).status_code == 303
    assert vote(feedback, csrf).status_code == 409
    assert b"1 votes" in listener(feedback, "GET").data

    for action in ("hide", "delete"):
        route = f"/admin/feedback/1/{action}"
        assert owner(feedback, "POST", route, headers=headers).status_code == 200
        assert b"unsafe" not in listener(feedback, "GET").data
        assert vote(feedback, csrf).status_code == 404
    assert owner(feedback, "GET").json["requests"] == []


def test_feedback_boundaries_and_validation(feedback):
    assert (
        feedback.get(
            "/feedback/",
            headers={"Fradgifai-Listener-Ingress": "true"},
            environ_overrides=OWNER,
        ).status_code
        == 403
    )
    admin = feedback.get("/admin/feedback", environ_overrides=LISTENER)
    assert admin.status_code == 403
    csrf = browser_token(feedback)
    assert submit(feedback, "").status_code == 403
    assert submit(feedback, "different").status_code == 403
    assert submit(feedback, csrf, title=" ").status_code == 400
    assert submit(feedback, csrf, title="a" * 121).status_code == 400
    assert submit(feedback, csrf, description="a" * 2001).status_code == 400
    assert submit(feedback, csrf, description="a\x00b").status_code == 400
    assert submit(feedback, csrf, description="a" * 33000).status_code == 413
    assert owner(feedback, "GET").json["requests"] == []


def test_limits_expiry_and_separate_state(feedback, monkeypatch):
    now = 100_000
    monkeypatch.setattr("itsdangerous.timed.time.time", lambda: now)
    csrf = browser_token(feedback)
    for title in ("One", "Two", "Three"):
        assert submit(feedback, csrf, title=title).status_code == 303
    assert submit(feedback, csrf, title="Four").status_code == 429

    # The submission fingerprint is shared across browser sessions.
    second_browser = main.app.test_client()
    second_token = browser_token(second_browser)
    assert submit(second_browser, second_token, title="One").status_code == 409

    now += WINDOW + 1
    assert submit(feedback, csrf, title="One").status_code == 403
    result = main.app.test_cli_runner().invoke(args=["prune-feedback-abuse"])
    assert result.exit_code == 0
    directory = main.app.config["FEEDBACK_DIRECTORY"]
    with closing(sqlite3.connect(directory / "feedback-abuse.sqlite3")) as db:
        assert db.execute("SELECT COUNT(*) FROM writes").fetchone() == (0,)
    assert len(owner(feedback, "GET").json["requests"]) == 3
    new_token = browser_token(feedback)
    assert submit(feedback, new_token, title="One").status_code == 303


def test_vote_window_and_aggregate_limit(feedback, monkeypatch):
    from flask_app.feedback_store import LIMITS

    now = 100_000
    monkeypatch.setattr("itsdangerous.timed.time.time", lambda: now)
    monkeypatch.setitem(LIMITS, "vote", (20, 1))
    csrf = browser_token(feedback)
    assert submit(feedback, csrf).status_code == 303
    assert (
        owner(
            feedback,
            "POST",
            "/admin/feedback/1/publish",
            headers=owner_headers(feedback),
        ).status_code
        == 200
    )
    assert vote(feedback, csrf).status_code == 303
    second_browser = main.app.test_client()
    assert vote(second_browser, browser_token(second_browser)).status_code == 429

    now += WINDOW + 1
    assert vote(feedback, csrf).status_code == 403
    assert vote(feedback, browser_token(feedback)).status_code == 303
    assert owner(feedback, "GET").json["requests"][0]["votes"] == 2


def test_tampered_cookie_cannot_write(feedback):
    csrf = browser_token(feedback)
    cookie = feedback.get_cookie(
        COOKIE_NAME, domain="listener.example.test", path="/feedback/"
    )
    feedback.set_cookie(
        COOKIE_NAME,
        cookie.value + "!",
        domain="listener.example.test",
        path="/feedback/",
    )
    assert submit(feedback, csrf).status_code == 403
