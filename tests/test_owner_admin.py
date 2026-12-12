import pytest

from flask_app import main, paths
from flask_app.owner_admin import AUDIT_LOG, COOKIE_NAME, SESSION_SECONDS

OWNER = "synthetic-owner"
INGRESS = {"fradgifai.owner_ingress": True, "REMOTE_USER": OWNER}
ORIGIN = "https://admin.example.test"


@pytest.fixture
def admin_client(backend, monkeypatch):
    monkeypatch.setitem(main.app.config, "OWNER_ADMIN_PRINCIPAL", OWNER)
    monkeypatch.setitem(main.app.config, "OWNER_ADMIN_SIGNING_KEY", "test-only-key")
    return backend


def test_owner_rebuild(admin_client, tmp_path, caplog):
    (tmp_path / "media").mkdir()
    entry = admin_client.get("/admin/", base_url=ORIGIN, environ_overrides=INGRESS)
    assert entry.status_code == 200
    cookie = entry.headers["Set-Cookie"]
    assert cookie.startswith(f"{COOKIE_NAME}=")
    for flag in (
        "Secure",
        "HttpOnly",
        "SameSite=Strict",
        "Path=/admin/",
        "Max-Age=900",
    ):
        assert flag in cookie
    assert "Domain=" not in cookie
    assert "no-store" in entry.headers["Cache-Control"]
    csrf = entry.json["csrf_token"]

    response = admin_client.post(
        "/admin/rebuild-search",
        base_url=ORIGIN,
        environ_overrides=INGRESS,
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    previous = paths.SEARCH_INDEX_PATH.read_bytes()
    assert main.read_index()["albums"] == []

    (tmp_path / "media").rmdir()
    response = admin_client.post(
        "/admin/rebuild-search",
        base_url=ORIGIN,
        environ_overrides=INGRESS,
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 503
    assert paths.SEARCH_INDEX_PATH.read_bytes() == previous
    assert [r.message for r in caplog.records if r.name == AUDIT_LOG.name] == [
        "owner action=rebuild-search outcome=succeeded",
        "owner action=rebuild-search outcome=failed",
    ]


def test_public_and_direct_origin_have_no_owner_authority(admin_client):
    admin_client.set_cookie(
        "listener", "synthetic-anonymous", domain="admin.example.test"
    )
    spoofed = {
        "Remote-User": OWNER,
        "X-Forwarded-User": OWNER,
        "Fradgifai-Owner-Ingress": "true",
    }
    for environ in (
        {},
        {"REMOTE_USER": OWNER},
        {"fradgifai.owner_ingress": True},
        {**INGRESS, "REMOTE_USER": "another-principal"},
    ):
        for method, url in (("GET", "/admin/"), ("POST", "/admin/rebuild-search")):
            response = admin_client.open(
                url,
                method=method,
                base_url=ORIGIN,
                headers=spoofed,
                environ_overrides=environ,
            )
            assert response.status_code == 403
            assert "Set-Cookie" not in response.headers

    assert admin_client.get("/music/album_list", headers=spoofed).status_code == 410
    assert admin_client.post("/music/album_list", headers=spoofed).status_code == 405
    assert not paths.SEARCH_INDEX_PATH.exists()


def test_write_requires_session_csrf_and_current_ingress(admin_client):
    url = "/admin/rebuild-search"
    admin_client.set_cookie(
        "listener", "synthetic-anonymous", domain="admin.example.test"
    )
    assert (
        admin_client.post(url, base_url=ORIGIN, environ_overrides=INGRESS).status_code
        == 403
    )

    entry = admin_client.get("/admin/", base_url=ORIGIN, environ_overrides=INGRESS)
    for headers in ({}, {"X-CSRF-Token": "wrong"}):
        response = admin_client.post(
            url, base_url=ORIGIN, environ_overrides=INGRESS, headers=headers
        )
        assert response.status_code == 403

    headers = {"X-CSRF-Token": entry.json["csrf_token"]}
    assert admin_client.post(url, base_url=ORIGIN, headers=headers).status_code == 403
    assert (
        admin_client.get(url, base_url=ORIGIN, environ_overrides=INGRESS).status_code
        == 405
    )
    assert not paths.SEARCH_INDEX_PATH.exists()


@pytest.mark.parametrize("tamper", [False, True])
def test_rejects_expired_or_tampered_session(admin_client, monkeypatch, tamper):
    monkeypatch.setattr("itsdangerous.timed.time.time", lambda: 1_000)
    entry = admin_client.get("/admin/", base_url=ORIGIN, environ_overrides=INGRESS)
    if tamper:
        cookie = admin_client.get_cookie(
            COOKIE_NAME, domain="admin.example.test", path="/admin/"
        )
        admin_client.set_cookie(
            COOKIE_NAME, cookie.value + "!", domain="admin.example.test", path="/admin/"
        )
    else:
        monkeypatch.setattr(
            "itsdangerous.timed.time.time", lambda: 1_001 + SESSION_SECONDS
        )
    response = admin_client.post(
        "/admin/rebuild-search",
        base_url=ORIGIN,
        environ_overrides=INGRESS,
        headers={"X-CSRF-Token": entry.json["csrf_token"]},
    )
    assert response.status_code == 403
    assert not paths.SEARCH_INDEX_PATH.exists()


def test_owner_ingress_disabled_without_signing_key(admin_client, monkeypatch):
    monkeypatch.setitem(main.app.config, "OWNER_ADMIN_SIGNING_KEY", None)
    response = admin_client.get("/admin/", base_url=ORIGIN, environ_overrides=INGRESS)
    assert response.status_code == 403
    assert "Set-Cookie" not in response.headers
