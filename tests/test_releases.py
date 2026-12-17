from flask_app import paths
from flask_app.home.release_notes import parse_release


def test_deployed_release_notes(backend):
    response = backend.get("/releases")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "<h1>Release Notes</h1>" in html
    assert 'src="/static/js/add-navbar.js"' in html
    assert '<section id="release-' in html
    assert "FradgifAI" in html
    for path in paths.RELEASES_DIR.glob("*.md"):
        note = parse_release(path)
        assert f'href="#release-{note["version"]}"' in html


def test_release_order_disclosures_and_safe_markdown(backend, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "RELEASES_DIR", tmp_path)
    for version, day in [
        ("2026.12.2", "2026-12-19"),
        ("2027.01.1", "2027-01-01"),
        ("2026.12.10", "2026-12-19"),
    ]:
        (tmp_path / f"{version}.md").write_text(
            f"# A <title>\n{day}\n\n## Improvements\n\n## User requests\n"
            "- Added <script> [Suggestion](/requests/?focus=42)\n",
            encoding="utf-8",
        )
    html = backend.get("/releases").get_data(as_text=True)
    latest = html.index('<section id="release-2027.01.1">')
    older = html.index('<div id="release-2026.12.10">')
    oldest = html.index('<div id="release-2026.12.2">')
    assert latest < html.index("<details>") < older < oldest
    assert html.count("<details>") == html.count("</summary>") == 2
    assert "Published <time" in html and "1 January 2027" in html
    assert "Improvements" not in html
    assert "A &lt;title&gt;" in html and "Added &lt;script&gt;" in html
    assert 'href="/requests/?focus=42#request-42">Suggestion</a>' in html


def test_invalid_notes_do_not_hide_other_releases(backend, monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "RELEASES_DIR", tmp_path)
    (tmp_path / "2027.01.2.md").write_text("# Incomplete")
    (tmp_path / "2027.01.3.md").write_bytes(b"\xff")
    assert b"No release notes" in backend.get("/releases").data
    (tmp_path / "2027.01.1.md").write_text(
        "# First\n2027-01-02\n## Improvements\n- Quicker search."
    )
    assert b"Quicker search." in backend.get("/releases").data
