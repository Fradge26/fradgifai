"""Render synthetic request pages without enabling ingress on the browser server."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from flask_app.feedback_store import transaction
from flask_app.main import app


def render(directory):
    app.config.update(
        FEEDBACK_DIRECTORY=directory,
        FEEDBACK_SIGNING_KEY="synthetic-feedback",
        OWNER_ADMIN_PRINCIPAL="owner",
        OWNER_ADMIN_SIGNING_KEY="synthetic-admin",
    )
    with transaction(directory, write=True) as db:
        db.executemany(
            """
            INSERT INTO requests (title, description, state, votes, status, category,
                                  submitted_at)
            VALUES (?, ?, 'published', 123456789, ?, ?, '2026-01-01')
            """,
            [
                ("T" * 120, "First line\nSecond line", status, category)
                for category in ("sheet_music", "feature")
                for status in (
                    "fulfilled" if category == "sheet_music" else "implemented",
                    "rejected",
                    "approved",
                    "pending",
                )
            ],
        )

    pages = {}
    client = app.test_client()
    for path in ("/requests/", "/requests/content/", "/admin/requests/manage"):
        ingress = (
            {"fradgifai.owner_ingress": True, "REMOTE_USER": "owner"}
            if path.startswith("/admin/")
            else {"fradgifai.listener_ingress": True}
        )
        response = client.get(path, environ_overrides=ingress)
        assert response.status_code == 200
        pages[path] = response.get_data(as_text=True)
    return pages


if __name__ == "__main__":
    with TemporaryDirectory() as scratch:
        print(json.dumps(render(Path(scratch))))
