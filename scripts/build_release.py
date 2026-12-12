"""Assemble a deterministic FradgifAI release from tracked source and wheels."""

import argparse
import gzip
import hashlib
import json
import re
import tarfile
from pathlib import Path


def build(
    source: Path, inputs: Path, output: Path, commit: str, run: int, attempt: int
):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected a full commit SHA")
    files = {
        name: source / name
        for name in (inputs / "tracked").read_bytes().decode().split("\0")
        if name
    }
    files["requirements-release.txt"] = inputs / "requirements-release.txt"
    wheels = sorted((inputs / "wheelhouse").glob("*.whl"))
    if not wheels:
        raise ValueError("The locked wheelhouse is empty")
    files.update({f"wheelhouse/{wheel.name}": wheel for wheel in wheels})

    output.mkdir(parents=True)
    archive = output / f"fradgifai-{commit}.tar.gz"
    with (
        archive.open("xb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as compressed,
        tarfile.open(
            fileobj=compressed, mode="w|", format=tarfile.USTAR_FORMAT
        ) as bundle,
    ):
        for name, path in sorted(files.items()):
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Expected a regular release file: {name}")
            info = tarfile.TarInfo(name)
            info.size = path.stat().st_size
            info.mode = 0o644
            with path.open("rb") as content:
                bundle.addfile(info, content)

    with archive.open("rb") as content:
        digest = hashlib.file_digest(content, "sha256").hexdigest()
    manifest = {
        "schema": 1,
        "commit": commit,
        "archive_sha256": digest,
        "target": "ubuntu-26.04-amd64",
        "python": "3.14.4",
        "run_id": run,
        "run_attempt": attempt,
        "wheels": [wheel.name for wheel in wheels],
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("commit")
    parser.add_argument("run", type=int)
    parser.add_argument("attempt", type=int)
    build(**vars(parser.parse_args()))
