import shutil

import pytest

from generate_fixtures import generate


@pytest.fixture(scope="session")
def generated_library(tmp_path_factory):
    root = tmp_path_factory.mktemp("synthetic") / "library"
    generate(root)
    return root


@pytest.fixture
def backend(tmp_path, monkeypatch):
    from flask_app import main, paths, pdf, video
    from flask_app.api import music
    from flask_app.home import home_route

    media = tmp_path / "media"
    catalog = tmp_path / "generated/catalog/albums.json"
    art = tmp_path / "generated/art"
    monkeypatch.setattr(home_route, "MEDIA_DIR", media)
    monkeypatch.setattr(video, "MEDIA_DIR", media)
    monkeypatch.setattr(pdf, "MEDIA_DIR", media)
    monkeypatch.setattr(music, "MUSIC_DIR", media / "music/complete")
    monkeypatch.setattr(paths, "ALBUMS_JSON_PATH", catalog)
    monkeypatch.setattr(paths, "catalog_override", str(catalog))
    monkeypatch.setattr(main, "catalog_override", str(catalog))
    monkeypatch.setattr(main, "ALBUM_ART_DIR", art)
    monkeypatch.setattr(music, "ALBUM_ART_DIR", art)
    monkeypatch.setitem(main.app.config, "TESTING", True)
    return main.app.test_client()


@pytest.fixture
def library(backend, generated_library, tmp_path):
    shutil.copytree(generated_library, tmp_path, dirs_exist_ok=True)
    return tmp_path


@pytest.fixture
def rebuild(backend):
    def invoke():
        return backend.application.test_cli_runner().invoke(args=["music", "rebuild-catalog"])

    return invoke
