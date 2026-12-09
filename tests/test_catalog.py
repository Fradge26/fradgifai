import fcntl
import json
import os

from flask_app.api import catalog

CATALOG_URL = "/static/json/albums.json"


def test_publication_keeps_inflight_reader_on_previous_snapshot(
    backend, library, rebuild, monkeypatch
):
    assert rebuild().exit_code == 0
    destination = library / "generated/catalog/albums.json"
    previous = {"albums": [{"path": "old"}] * 2000}
    destination.write_text(json.dumps(previous))
    replace = os.replace
    reads = []

    def inspect_publication(staging, target):
        inflight = backend.get(CATALOG_URL, buffered=False)
        try:
            assert backend.get(CATALOG_URL).json == previous
            assert target == destination
            assert staging.parent.parent == destination.parent
            assert backend.get(f"/static/json/{staging.parent.name}/albums.json").status_code == 404
            replace(staging, target)
            reads.extend([inflight.json, backend.get(CATALOG_URL).json])
        finally:
            inflight.close()

    monkeypatch.setattr(catalog.os, "replace", inspect_publication)
    result = rebuild()
    assert result.exit_code == 0, result.output
    assert reads[0] == previous
    assert len(reads[1]["albums"]) == 4


def test_rebuild_is_exclusive_and_releases_lock_after_failure(backend, library, rebuild):
    assert rebuild().exit_code == 0
    directory = library / "generated/catalog"
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = rebuild()
        assert result.exit_code == 1
        assert "already running" in result.output
    finally:
        os.close(fd)
    assert rebuild().exit_code == 0


def test_interrupted_publication_preserves_snapshot(backend, library, rebuild, monkeypatch):
    assert rebuild().exit_code == 0
    previous = backend.get(CATALOG_URL).data

    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(catalog.os, "replace", interrupt)
    assert rebuild().exit_code != 0
    assert backend.get(CATALOG_URL).data == previous
    assert not list((library / "generated/catalog").glob(".catalog-build-*"))


def test_scan_limit_preserves_snapshot(backend, library, rebuild, monkeypatch):
    assert rebuild().exit_code == 0
    previous = backend.get(CATALOG_URL).data
    monkeypatch.setattr(catalog, "MAX_ENTRIES", 1)
    result = rebuild()
    assert result.exit_code == 1
    assert "Scan limit reached" in result.output
    assert backend.get(CATALOG_URL).data == previous


def test_problem_tracks_are_skipped_with_redacted_diagnostics(backend, library, rebuild):
    root = library / "media/music/complete"
    broken = root / "Private bad album"
    broken.mkdir()
    (broken / "Broken title.mp3").write_bytes(b"ID3\x04\0\0\0\0\0\0")
    linked = root / "Private linked album"
    linked.mkdir()
    outside = library / "Private outside.mp3"
    outside.touch()
    (linked / "Outside.mp3").symlink_to(outside)

    result = rebuild()
    assert result.exit_code == 0, result.output
    assert "invalid MP3 metadata" in result.output
    assert "linked track" in result.output
    assert "Skipped 2 problem tracks" in result.output
    assert "Private" not in result.output
    assert "Broken title" not in result.output
    assert len(backend.get(CATALOG_URL).json["albums"]) == 4
