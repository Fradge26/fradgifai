import hashlib
import json
import subprocess
import sys
import tarfile
from pathlib import Path


def test_release_archive_is_repeatable_and_includes_only_packaged_files(tmp_path):
    script = Path(__file__).resolve().parents[1] / "scripts" / "build_release.py"
    source = tmp_path / "source"
    inputs = tmp_path / "inputs"
    source.mkdir()
    (inputs / "wheelhouse").mkdir(parents=True)
    (source / "pyproject.toml").write_text("[project]\n")
    (source / "secrets.txt").write_text("synthetic excluded value\n")
    (inputs / "tracked").write_bytes(b"pyproject.toml\0")
    (inputs / "requirements-release.txt").write_text("fixture==1\n")
    (inputs / "wheelhouse" / "fixture-1-py3-none-any.whl").write_bytes(b"fixture")
    commit = "a" * 40
    artifacts = []
    for attempt in (1, 2):
        out = tmp_path / f"output-{attempt}"
        subprocess.run(
            [sys.executable, script, source, inputs, out, commit, "7", str(attempt)],
            check=True,
        )
        archive = out / f"fradgifai-{commit}.tar.gz"
        manifest = json.loads((out / "manifest.json").read_text())
        data = archive.read_bytes()
        assert manifest["archive_sha256"] == hashlib.sha256(data).hexdigest()
        assert manifest["run_attempt"] == attempt
        with tarfile.open(archive, "r:gz") as bundle:
            assert bundle.getnames() == [
                "pyproject.toml",
                "requirements-release.txt",
                "wheelhouse/fixture-1-py3-none-any.whl",
            ]
        artifacts.append(data)
    assert artifacts[0] == artifacts[1]


def test_runtime_packages_the_application_apache_files():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/runtime.yml").read_text()
    tracked = next(line for line in workflow.splitlines() if "git ls-tree " in line)
    assert {name for name in tracked.split() if name.startswith("apache/")} == {
        "apache/fradgifai.wsgi",
        "apache/fradgifai.conf",
        "apache/fradgifai-dev-media.conf",
    }


def test_release_wsgi_requires_trusted_ingress(monkeypatch, tmp_path):
    import runpy

    from werkzeug.test import Client

    entry = Path(__file__).resolve().parents[1] / "apache/fradgifai.wsgi"
    monkeypatch.syspath_prepend(str(entry.parents[1]))
    app = runpy.run_path(str(entry))["application"]
    monkeypatch.setitem(app.config, "FEEDBACK_SIGNING_KEY", "synthetic-key")
    monkeypatch.setitem(app.config, "FEEDBACK_DIRECTORY", tmp_path / "feedback")
    client = Client(app)
    path = "/requests/availability"
    assert client.get(path, headers={"X-Listener-Ingress": "true"}).status_code == 403
    trusted = {"fradgifai.listener_ingress": True}
    assert client.get(path, environ_overrides=trusted).status_code == 204
    assert client.get("/requests/", environ_overrides=trusted).status_code == 200
