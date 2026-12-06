"""Build the versioned synthetic library in a new, disposable directory."""

import argparse
import gzip
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from mutagen.id3 import APIC, ID3
from PIL import Image

FFMPEG_VERSION = "8.0.1-3ubuntu2"
FOLDER_ALBUM = "Café & Friends"
EMBEDDED_ALBUM = "Collection/Embedded"
UPPERCASE_ALBUM = "Uppercase"
FALLBACK_ALBUM = "Plain"
FOLDER_TRACKS = ("02 Finale.mp3", "01 Intro #%.mp3")
EPOCH = 946684800


def encode_track(path, frequency, album, artist, *, album_artist=None):
    metadata = {"album": album, "artist": artist, "date": "2000", "title": path.stem}
    if album_artist is not None:
        metadata["album_artist"] = album_artist

    command = [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
        "-i", f"sine=frequency={frequency}:sample_rate=44100:duration=0.3",
        "-c:a", "libmp3lame", "-b:a", "64k", "-threads", "1",
        "-fflags", "+bitexact", "-flags:a", "+bitexact", "-id3v2_version", "3",
    ]
    for key, value in metadata.items():
        command.extend(("-metadata", f"{key}={value}"))
    subprocess.run([*command, str(path)], check=True, timeout=30)


def write_logs(logs):
    def entry(address, title, agent="-"):
        return (
            f'{address} - - [01/Jan/2000:00:00:00 +0000] '
            f'"GET /media/{title} HTTP/1.1" 200 123 "-" "{agent}"\n'
        )

    logs.mkdir()
    (logs / "access.log").write_text(
        entry("192.0.2.1", "Buzzcocks%20Earlier.mp4")
        + entry("192.0.2.2", "Buzzcocks%20Current.mp4")
        + entry("192.0.2.3", "Buzzcocks%20Crawler.mp4", "Googlebot"),
        encoding="ascii",
    )
    (logs / "access.log.1").write_text(
        entry("192.0.2.4", "Buzzcocks%20Rotated.mp4"), encoding="ascii"
    )
    for number in (10, 2):
        (logs / f"access.log.{number}.gz").write_bytes(
            gzip.compress(
                entry("192.0.2.5", f"Buzzcocks%20Archive%20{number}.mp4").encode("ascii"),
                mtime=0,
            )
        )


def generate(root):
    version = subprocess.check_output(["ffmpeg", "-version"], text=True, timeout=10)
    actual = version.splitlines()[0].split()[2]
    if actual != FFMPEG_VERSION:
        raise RuntimeError(f"Expected FFmpeg {FFMPEG_VERSION}, found {actual}")

    root.mkdir()
    music = root / "media/music/complete"

    folder = music / FOLDER_ALBUM
    folder.mkdir(parents=True)
    for index, filename in enumerate(FOLDER_TRACKS):
        encode_track(
            folder / filename, 440 + 110 * index, FOLDER_ALBUM, "session singer",
            album_artist="fixture ensemble",
        )
    Image.new("RGB", (12, 8), "red").save(folder / "Cover.JPG")
    (folder / "notes.txt").write_text("Synthetic session notes\n", encoding="ascii")

    embedded = music / EMBEDDED_ALBUM
    embedded.mkdir(parents=True)
    track = embedded / "Écho.mp3"
    encode_track(track, 660, "embedded tones", "fixture soloist")
    with TemporaryDirectory(dir=root) as scratch:
        cover = Path(scratch) / "embedded.jpg"
        Image.new("RGB", (16, 10), "blue").save(cover)
        tags = ID3(track)
        tags.add(APIC(mime="image/jpeg", type=3, desc="Fixture cover", data=cover.read_bytes()))
        tags.save(track)

    for name, filename in [(UPPERCASE_ALBUM, "01 TONE.MP3"), (FALLBACK_ALBUM, "01 Tone.mp3")]:
        album = music / name
        album.mkdir()
        encode_track(album / filename, 330, name, "fixture soloist")

    pending = music.parent / "downloading/Pending"
    pending.mkdir(parents=True)
    encode_track(pending / "pending.mp3", 220, "Pending", "fixture soloist")

    write_logs(root / "logs")

    # The homepage ranks folders by mtime. Give every album a fixed, distinct time.
    for index, path in enumerate(sorted(root.rglob("*"))):
        timestamp = EPOCH + index
        os.utime(path, (timestamp, timestamp))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory outside the checkout")
    output = parser.parse_args().output.resolve()
    if output.is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error("output must be outside the checkout")
    generate(output)
