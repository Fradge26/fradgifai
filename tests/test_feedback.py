import re
import sqlite3
from contextlib import closing
from urllib.parse import parse_qs, urlsplit

import pytest

from flask_app import main
from flask_app.feedback import COOKIE_NAME
from flask_app.feedback_store import PAGE_SIZE, WINDOW, transaction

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


def listener(client, method, route="/requests/", **kwargs):
    return client.open(
        route,
        method=method,
        base_url=LISTENER_URL,
        environ_overrides=LISTENER,
        **kwargs,
    )


def owner(client, method, route="/admin/requests", **kwargs):
    return client.open(
        route, method=method, base_url=OWNER_URL, environ_overrides=OWNER, **kwargs
    )


def browser_token(client):
    response = listener(client, "GET", "/requests/new")
    assert response.status_code == 200
    assert "no-store" in response.headers["Cache-Control"]
    cookie = response.headers.get("Set-Cookie")
    if cookie:
        for flag in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/requests/"):
            assert flag in cookie
    return re.search(rb'name="csrf" value="([^"]+)"', response.data)[1].decode()


def submit(client, token, title="<script>unsafe</script>", description="A request."):
    return listener(
        client,
        "POST",
        "/requests/",
        data={"csrf": token, "title": title, "description": description},
    )


def vote(client, token):
    return listener(
        client,
        "POST",
        "/requests/1/vote",
        data={"csrf": token},
    )


def owner_headers(client):
    entry = owner(client, "GET", "/admin/")
    return {"X-CSRF-Token": entry.json["csrf_token"]}


def test_feedback_moderation_and_voting(feedback, monkeypatch):
    now = 100_000
    monkeypatch.setattr("itsdangerous.timed.time.time", lambda: now)
    csrf = browser_token(feedback)
    submission = submit(feedback, csrf)
    assert submission.status_code == 303
    destination = urlsplit(submission.location)
    assert destination.path == "/requests/"
    assert parse_qs(destination.query) == {"result": ["submitted"], "focus": ["1"]}
    assert destination.fragment == "request-1"
    page = listener(feedback, "GET", submission.location).data
    assert row_ids(page) == [1]
    assert re.search(rb'<details class="request-row"\s+open', page)
    assert b"published with Pending status" in page
    assert b"Status: Pending" in page
    assert b"&lt;script&gt;unsafe&lt;/script&gt;" in page
    assert b"<script>unsafe</script>" not in page
    assert b"Submitted" in page
    assert submit(feedback, csrf, title=" <SCRIPT>unsafe</script>").status_code == 409
    assert vote(feedback, csrf).status_code == 303
    assert vote(feedback, csrf).status_code == 409

    route = "/admin/requests/1"
    response = owner(feedback, "PATCH", route, json={"status": "approved"})
    assert response.status_code == 403
    headers = owner_headers(feedback)
    assert (
        feedback.patch(
            route,
            base_url=OWNER_URL,
            environ_overrides=LISTENER,
            headers=headers,
            json={"status": "approved"},
        ).status_code
        == 403
    )

    def update(**fields):
        response = owner(feedback, "PATCH", route, headers=headers, json=fields)
        assert response.status_code == 200
        return owner(feedback, "GET").json["requests"][0]

    pending = owner(feedback, "GET").json["requests"][0]
    assert pending["submitted_at"] == "1970-01-02T03:46:40+00:00"
    assert pending["completed_at"] is None
    assert update(status="approved")["github_issue"] is None
    update(github_issue=123, owner_response="<b>Owner text</b>")
    page = listener(feedback, "GET").data
    assert b"Status: Approved" in page
    assert b'href="https://github.com/Fradge26/fradgifai/issues/123">#123</a>' in page
    assert b"Owner response" in page and b"&lt;b&gt;Owner text&lt;/b&gt;" in page

    second_browser = main.app.test_client()
    second_token = browser_token(second_browser)
    assert vote(second_browser, second_token).status_code == 303
    rejected = update(status="rejected")
    page = listener(feedback, "GET").data
    assert b"Status: Rejected" in page and b"2 votes" in page
    assert b"Owner text" in page and b"#123" not in page
    assert b"/requests/1/vote" not in page
    assert vote(feedback, csrf).status_code == 404
    assert rejected["votes"] == 2

    now += 1
    implemented = update(status="implemented")
    assert implemented["completed_at"] == "1970-01-02T03:46:41+00:00"
    page = listener(feedback, "GET").data
    assert b"Status: Implemented" in page and b"Completed" in page and b"#123" in page
    assert b"/requests/1/vote" not in page
    assert vote(feedback, csrf).status_code == 404

    moderation = owner(feedback, "POST", route + "/hide", headers=headers)
    assert moderation.status_code == 200
    assert b"unsafe" not in listener(feedback, "GET").data
    denied = vote(feedback, csrf)
    assert denied.status_code == 404 and b"unsafe" not in denied.data
    moderation = owner(feedback, "POST", route + "/publish", headers=headers)
    assert moderation.status_code == 200
    assert owner(feedback, "GET").json["requests"][0] == implemented

    now += 1
    edited = update(owner_response=None, github_issue=None)
    assert edited["completed_at"] == implemented["completed_at"]
    assert edited["owner_response"] is None and edited["github_issue"] is None
    page = listener(feedback, "GET").data
    assert b"Owner response" not in page and b"#123" not in page
    reopened = update(status="pending")
    assert reopened["completed_at"] is None
    assert b"Completed" not in listener(feedback, "GET").data
    finished = update(status="implemented")
    assert finished["completed_at"] == "1970-01-02T03:46:42+00:00"
    assert finished["submitted_at"] == pending["submitted_at"]
    assert finished["votes"] == 2
    moderation = owner(feedback, "POST", route + "/delete", headers=headers)
    assert moderation.status_code == 200
    assert owner(feedback, "GET").json["requests"] == []
    assert vote(feedback, csrf).status_code == 404


@pytest.mark.parametrize(
    "fields",
    [
        {"status": "published"},
        {"state": "pending"},
        {"votes": 99},
        {"owner_response": 1},
        {"owner_response": "a" * 2001},
        {"owner_response": "bad\x00text"},
        {"github_issue": "https://example.test/123"},
        {"github_issue": "123"},
        {"github_issue": True},
        {"github_issue": 1.5},
        {"github_issue": -1},
        {"github_issue": 0},
        {"github_issue": 2**63},
    ],
)
def test_invalid_owner_updates_leave_request_unchanged(feedback, fields):
    assert submit(feedback, browser_token(feedback)).status_code == 303
    before = owner(feedback, "GET").json
    response = owner(
        feedback,
        "PATCH",
        "/admin/requests/1",
        headers=owner_headers(feedback),
        json=fields,
    )
    assert response.status_code == 400
    assert owner(feedback, "GET").json == before


def test_migrate_legacy_feedback(feedback):
    from flask_app.feedback_store import migrate_requests

    directory = main.app.config["FEEDBACK_DIRECTORY"]
    directory.mkdir()
    with closing(sqlite3.connect(directory / "feedback.sqlite3")) as db, db:
        db.execute("""
            CREATE TABLE requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'pending',
                votes INTEGER NOT NULL DEFAULT 0
            )
        """)
        rows = [
            (1, "Old public request", "old description", "published", 7),
            (2, "Old unreviewed request", "private description", "pending", 0),
            (3, "Old hidden request", "hidden description", "hidden", 2),
            (4, "Old deleted request", "deleted description", "published", 3),
        ]
        db.executemany("INSERT INTO requests VALUES (?, ?, ?, ?, ?)", rows)
        db.execute("DELETE FROM requests WHERE id = 4")

    page = listener(feedback, "GET").data
    assert b"Old public request" in page and b"Status: Pending" in page
    assert b"7 votes" in page and b"Submitted" not in page
    for private in rows[1:]:
        assert private[1].encode() not in page
        assert private[2].encode() not in page
    migrated = owner(feedback, "GET").json["requests"]
    assert [
        tuple(item[key] for key in ("id", "title", "description", "state", "votes"))
        for item in migrated
    ] == rows[:3]
    assert all(item["status"] == "pending" for item in migrated)
    assert all(
        item["submitted_at"] is None and item["completed_at"] is None
        for item in migrated
    )

    with closing(sqlite3.connect(directory / "feedback.sqlite3")) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        migrate_requests(db)
    assert owner(feedback, "GET").json["requests"] == migrated
    csrf = browser_token(feedback)
    for request_id in (2, 3, 4):
        response = listener(
            feedback,
            "POST",
            f"/requests/{request_id}/vote",
            data={"csrf": csrf},
        )
        assert response.status_code == 404
    assert submit(feedback, csrf, title="New request").status_code == 303
    assert owner(feedback, "GET").json["requests"][-1]["id"] == 5

    headers = owner_headers(feedback)
    response = owner(
        feedback,
        "PATCH",
        "/admin/requests/2",
        headers=headers,
        json={"state": "published"},
    )
    assert response.status_code == 200
    assert b"Old unreviewed request" in listener(feedback, "GET").data


def test_feedback_boundaries_and_validation(feedback):
    assert (
        feedback.get(
            "/requests/",
            headers={"Fradgifai-Listener-Ingress": "true"},
            environ_overrides=OWNER,
        ).status_code
        == 403
    )
    admin = feedback.get("/admin/requests", environ_overrides=LISTENER)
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
        COOKIE_NAME, domain="listener.example.test", path="/requests/"
    )
    feedback.set_cookie(
        COOKIE_NAME,
        cookie.value + "!",
        domain="listener.example.test",
        path="/requests/",
    )
    assert submit(feedback, csrf).status_code == 403


@pytest.mark.parametrize(
    ("path", "section", "view"),
    [
        ("/requests/", "Features", "Existing"),
        ("/requests/new", "Features", "New"),
        ("/requests/content/", "Content", "Existing"),
        ("/requests/content/new", "Content", "New"),
    ],
)
def test_requests_navigation(feedback, path, section, view):
    response = listener(feedback, "GET", path)
    assert response.status_code == 200
    page = response.data
    assert b"<h1>Requests</h1>" in page
    assert b"/static/js/add-navbar.js" in page
    assert b"/static/js/custom-navbar.js" in page
    assert f'aria-current="page">{section}</a>'.encode() in page
    assert f'aria-current="page">{view}</a>'.encode() in page
    assert page.count(b'aria-current="page"') == 2
    if section == "Content":
        assert b"Content requests are not available yet." not in page
        assert b"<form" in page and b"Feature requests" not in page
    elif view == "New":
        assert b'for="title"' in page and b'for="description"' in page
        assert b"Leave out personal information." in page
    else:
        assert b"Submit the first feature request" in page
        assert b'for="title"' not in page


def test_feedback_availability(feedback, monkeypatch):
    path = "/requests/availability"
    response = listener(feedback, "GET", path)
    assert response.status_code == 204
    assert "no-store" in response.headers["Cache-Control"]
    assert "Set-Cookie" not in response.headers
    assert feedback.get(path).status_code == 403

    monkeypatch.setitem(main.app.config, "FEEDBACK_SIGNING_KEY", None)
    for path in (
        "/requests/availability",
        "/requests/",
        "/requests/new",
        "/requests/content/",
        "/requests/content/new",
    ):
        assert listener(feedback, "GET", path).status_code == 503
    assert b">Feature requests</a>" not in feedback.get("/").data


def row_ids(page):
    pattern = rb'<div class="request-body" id="request-(\d+)"'
    return [int(i) for i in re.findall(pattern, page)]


def test_legacy_pagination_bookmark(feedback):
    token = browser_token(feedback)
    with transaction(main.app.config["FEEDBACK_DIRECTORY"], write=True) as db:
        db.executemany(
            """
            INSERT INTO requests (id, title, description, state)
            VALUES (?, 'Request', 'Description', ?)
            """,
            [(i, "published") for i in range(1, 2 * PAGE_SIZE + 1)]
            + [(2 * PAGE_SIZE + 1, "hidden"), (2 * PAGE_SIZE + 2, "published")],
        )

    # The base application used the last ID on its ascending first page.
    bookmark = f"/requests/?after={PAGE_SIZE}"
    expected_ids = list(range(PAGE_SIZE + 1, 2 * PAGE_SIZE + 1))
    response = listener(feedback, "GET", bookmark)
    assert response.status_code == 200
    assert row_ids(response.data) == expected_ids

    next_url = f"/requests/?after={2 * PAGE_SIZE}"
    assert f'href="{next_url}">Next page'.encode() in response.data
    assert row_ids(listener(feedback, "GET", next_url).data) == [2 * PAGE_SIZE + 2]

    vote_path = re.search(rb'action="(/requests/\d+/vote\?[^"]+)"', response.data)
    assert vote_path is not None
    response = listener(
        feedback,
        "POST",
        vote_path[1].decode().replace("&amp;", "&"),
        data={"csrf": token},
    )
    assert response.status_code == 303
    result = listener(feedback, "GET", response.location)
    assert row_ids(result.data) == expected_ids
    assert b"Your vote was recorded." in result.data


def test_filter_order_and_pagination(feedback):
    token = browser_token(feedback)
    with transaction(main.app.config["FEEDBACK_DIRECTORY"], write=True) as db:
        db.executemany(
            """
            INSERT INTO requests (id, title, description, state, status, votes, submitted_at)
            VALUES (?, ?, 'Description', ?, ?, ?, ?)
            """,
            [
                (i, f"Request {i}", "published", "approved", 3, None)
                for i in range(1, PAGE_SIZE + 2)
            ]
            + [
                (90, "High votes", "published", "approved", 9, "2026-10-12"),
                (91, "Newest", "published", "approved", 1, "2026-10-13"),
                (92, "Pending example", "published", "pending", 99, None),
                (93, "Private example", "hidden", "approved", 99, None),
                (94, "Deleted example", "published", "approved", 99, None),
            ],
        )
        db.execute("DELETE FROM requests WHERE id = 94")

    listing = "/requests/?status=approved&sort=votes"
    first = listener(feedback, "GET", listing).data
    assert row_ids(first) == [90, *range(PAGE_SIZE + 1, 2, -1)]
    assert b"/requests/?status=approved&amp;sort=votes&amp;page=2" in first
    assert b"Private example" not in first and b"Deleted example" not in first
    second = listener(feedback, "GET", listing + "&page=2").data
    assert row_ids(second) == [2, 1, 91]
    assert b"Previous page" in second and b"Next page" not in second
    newest = listener(feedback, "GET", "/requests/?status=approved").data
    assert row_ids(newest)[:3] == [91, 90, PAGE_SIZE + 1]
    assert row_ids(listener(feedback, "GET", "/requests/?focus=1").data)[-1] == 1
    for request_id in (93, 94):
        response = listener(feedback, "GET", f"/requests/?focus={request_id}")
        assert response.status_code == 404

    no_matches = listener(feedback, "GET", "/requests/?status=rejected&sort=votes").data
    assert b"No feature requests match this status." in no_matches
    assert b'href="/requests/?sort=votes">Clear the status filter' in no_matches
    response = listener(
        feedback,
        "POST",
        "/requests/1/vote?status=approved&sort=votes&page=2",
        data={"csrf": token},
    )
    assert response.status_code == 303
    assert parse_qs(urlsplit(response.location).query) == {
        "status": ["approved"],
        "sort": ["votes"],
        "page": ["2"],
        "result": ["voted"],
    }
    result = listener(feedback, "GET", response.location)
    assert b"Your vote was recorded." in result.data


def test_submission_errors_keep_input(feedback):
    token = browser_token(feedback)
    invalid = submit(feedback, token, title=" ", description="<b>Keep this text</b>")
    assert invalid.status_code == 400
    assert b'role="alert">Enter a title of 1 to 120 characters.' in invalid.data
    assert b"&lt;b&gt;Keep this text&lt;/b&gt;" in invalid.data
    assert b'aria-current="page">New</a>' in invalid.data

    original = submit(feedback, token, title="First request")
    assert original.status_code == 303
    for _ in range(2):
        assert listener(feedback, "GET", original.location).status_code == 200
    assert len(owner(feedback, "GET").json["requests"]) == 1
    duplicate = submit(feedback, token, title="First request")
    assert duplicate.status_code == 409
    assert b'role="alert"' in duplicate.data
    assert b"This request or vote has already been recorded" in duplicate.data
    assert b'value="First request"' in duplicate.data

    for title in ("Second request", "Third request"):
        assert submit(feedback, token, title=title).status_code == 303
    limited = submit(feedback, token, title="Fourth request")
    assert limited.status_code == 429
    assert b"Try again later." in limited.data
    assert b'value="Fourth request"' in limited.data


@pytest.mark.parametrize(
    "suffix", ["", "new", "availability", "content/", "content/new"]
)
def test_old_links(feedback, suffix):
    path = suffix + "?page=2&sort=votes"
    response = listener(feedback, "GET", "/feedback/" + path)
    assert response.location == "/requests/" + path
    assert response.cache_control.no_store


def send_content(client, token, category, **fields):
    return listener(
        client,
        "POST",
        "/requests/content/",
        data=dict(csrf=token, category=category, title="Test piece", **fields),
    )


@pytest.mark.parametrize(
    ("category", "fields"),
    [
        ("film", {"year": "2022", "imdb": "https://www.imdb.com/title/tt123/"}),
        ("tv", {}),
        ("tv", {"season": "2"}),
        ("tv", {"season": "2", "episode": "3"}),
        ("music", {"artist": "Singer", "discogs": "https://discogs.com/release/123"}),
        ("sheet_music", {}),
        ("sheet_music", {"instrument": "Piano", "composer": "Composer"}),
    ],
)
def test_content(feedback, category, fields):
    token = browser_token(feedback)
    result = send_content(feedback, token, category, **fields)
    assert result.status_code == 303
    assert result.location.startswith("/requests/content/")
    page = listener(feedback, "GET", result.location).data
    assert b"Test piece" in page
    assert re.search(rb'<details class="request-row"\s+open', page)
    for value in fields.values():
        assert value.encode() in page
    assert b"Test piece" not in listener(feedback, "GET").data
    assert send_content(feedback, token, category, **fields).status_code == 409
    assert vote(feedback, token).location.startswith("/requests/content/")
    assert (
        b"1 vote"
        in listener(
            feedback,
            "GET",
            f"/requests/content/?q=piece&category={category}&sort=votes",
        ).data
    )
    assert (
        b"Test piece"
        not in listener(feedback, "GET", "/requests/content/?status=approved").data
    )


@pytest.mark.parametrize(
    ("category", "fields"),
    [
        ("tv", {"episode": "1"}),
        ("music", {}),
        ("film", {"year": "bad"}),
        ("film", {"imdb": "https://imdb.com.example.org/"}),
        ("music", {"artist": "Test", "discogs": "https://discogs.com@evil.example/"}),
        ("tv", {"thetvdb": "javascript:alert(1)"}),
        ("sheet_music", {"musescore": "https://imdb.com/"}),
    ],
)
def test_invalid_content(feedback, category, fields):
    response = send_content(feedback, browser_token(feedback), category, **fields)
    assert response.status_code == 400
    assert b"Test piece" in response.data
    assert not owner(feedback, "GET").json["requests"]


def test_manage_requests(feedback):
    path = "/admin/requests/manage"
    assert listener(feedback, "GET", path).status_code == 403
    token = browser_token(feedback)
    send_content(feedback, token, "sheet_music", composer="Example")
    submit(feedback, token, title="Feature title")
    page = owner(feedback, "GET", path)
    assert page.cache_control.no_store
    assert page.data.count(b'<details class="request-row request-owner"') == 2
    assert b'data-url="/admin/requests/1"' in page.data
    assert b"Mark Fulfilled" in page.data and b"Mark Implemented" in page.data
    assert page.data.count(b'name="github_issue"') == 1
    filtered = owner(
        feedback, "GET", path + "?category=sheet_music&q=example&sort=votes"
    )
    assert b"Test piece" in filtered.data and b"Feature title" not in filtered.data
    headers = owner_headers(feedback)
    route = "/admin/requests/1"
    for url, fields in [
        (route, {"github_issue": 1}),
        (route, {"status": "implemented"}),
        ("/admin/requests/2", {"status": "fulfilled"}),
    ]:
        assert (
            owner(feedback, "PATCH", url, headers=headers, json=fields).status_code
            == 400
        )

    def change(status):
        response = owner(
            feedback,
            "PATCH",
            route,
            headers=headers,
            json={"status": status, "owner_response": "<public>"},
        )
        assert response.status_code == 200
        return owner(feedback, "GET").json["requests"][0]

    assert change("fulfilled")["completed_at"]
    assert vote(feedback, token).status_code == 404
    assert b"&lt;public&gt;" in listener(feedback, "GET", "/requests/content/").data
    assert not change("pending")["completed_at"]
    for action, visible in [("hide", False), ("publish", True), ("delete", False)]:
        assert (
            owner(feedback, "POST", route + "/" + action, headers=headers).status_code
            == 200
        )
        assert (
            b"Test piece" in listener(feedback, "GET", "/requests/content/").data
        ) == visible
        if action == "hide":
            assert b"Test piece" in owner(feedback, "GET", path + "?state=hidden").data


def test_content_pages_and_vote_feedback(feedback):
    token = browser_token(feedback)
    with transaction(main.app.config["FEEDBACK_DIRECTORY"], write=True) as db:
        db.executemany(
            "INSERT INTO requests(title,description,state,category) VALUES (?, '', 'published','film')",
            [(f"Film {i}",) for i in range(PAGE_SIZE + 1)],
        )
    path = "/requests/content/?category=film&q=film&sort=votes"
    page = listener(feedback, "GET", path)
    assert len(row_ids(page.data)) == PAGE_SIZE
    assert b"page=2" in page.data and b"q=film" in page.data
    assert row_ids(listener(feedback, "GET", path + "&page=2").data) == [1]
    assert vote(feedback, token).status_code == 303
    duplicate = vote(feedback, token)
    assert duplicate.status_code == 409
    assert (
        b"already voted" in duplicate.data and b"/requests/content/" in duplicate.data
    )
