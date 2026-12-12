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
