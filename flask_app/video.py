import os
import re
import stat
from urllib.parse import quote

from flask import (
    Blueprint,
    Response,
    abort,
    make_response,
    render_template,
    request,
    url_for,
)

from .media_viewer import viewer_target
from .paths import MEDIA_DIR, VIDEO_DIRECTORIES, VIDEO_PLAYER_EXTENSIONS

video_bp = Blueprint("video", __name__)
SRT_TIMESTAMP = r"[0-9]{2,}:[0-5][0-9]:[0-5][0-9],[0-9]{3}"
SRT_TIMING = re.compile(rf"({SRT_TIMESTAMP})[ \t]*-->[ \t]*({SRT_TIMESTAMP})")


def subtitle_basename(name):
    return (
        name.lower().endswith(".srt")
        and "/" not in name
        and "\\" not in name
        and not any(
            ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF
            for char in name
        )
    )


def subtitle_names(directory):
    names = []
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                if subtitle_basename(entry.name) and entry.is_file(
                    follow_symlinks=False
                ):
                    names.append(entry.name)
    except OSError:
        # A folder may permit opening the video but disallow listing its contents.
        pass
    return sorted(names)


def read_subtitle(video, name):
    # Pin each directory while descending so a concurrent rename cannot redirect
    # the subtitle read through a symlink.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(MEDIA_DIR, flags)
    try:
        for part in video.parent.relative_to(MEDIA_DIR).parts:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child

        video_mode = os.stat(
            video.name, dir_fd=directory, follow_symlinks=False
        ).st_mode
        if not stat.S_ISREG(video_mode):
            raise FileNotFoundError

        # Nonblocking open prevents a FIFO substituted for a regular file from hanging.
        with open(
            name,
            encoding="utf-8-sig",
            opener=lambda path, mode: os.open(
                path, mode | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
            ),
        ) as track:
            if not stat.S_ISREG(os.fstat(track.fileno()).st_mode):
                raise FileNotFoundError
            return track.read()
    finally:
        os.close(directory)


def srt_to_vtt(source):
    cues = []
    for block in re.split(r"\n(?:[ \t]*\n)+", source.strip("\n")):
        lines = block.split("\n")
        if re.fullmatch(r"[0-9]+", lines[0].strip()):
            lines.pop(0)
        timing = SRT_TIMING.fullmatch(lines[0].strip()) if lines else None
        if timing is None or len(lines) < 2 or "\x00" in block:
            raise ValueError("Invalid SRT cue")
        start, end = timing.groups()
        if tuple(map(int, re.split("[:,]", start))) >= tuple(
            map(int, re.split("[:,]", end))
        ):
            raise ValueError("Invalid SRT cue interval")
        payload = "\n".join(lines[1:]).replace("-->", "--&gt;")
        cues.append(f"{start.replace(',', '.')} --> {end.replace(',', '.')}\n{payload}")
    return "WEBVTT\n\n" + "\n\n".join(cues) + "\n"


@video_bp.get("/player")
def player():
    video, media_path = viewer_target(
        MEDIA_DIR, VIDEO_PLAYER_EXTENSIONS, VIDEO_DIRECTORIES
    )
    tracks = [
        (name, url_for("video.subtitle", file=media_path, track=name))
        for name in subtitle_names(video.parent)
    ]
    response = make_response(
        render_template(
            "video-player.html",
            filename=video.name,
            media_url=quote(media_path),
            tracks=tracks,
        )
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@video_bp.get("/subtitle")
def subtitle():
    names = request.args.getlist("track")
    if len(names) != 1 or not subtitle_basename(names[0]):
        abort(400)

    video, _ = viewer_target(MEDIA_DIR, VIDEO_PLAYER_EXTENSIONS, VIDEO_DIRECTORIES)
    try:
        vtt = srt_to_vtt(read_subtitle(video, names[0]))
    except OSError:
        abort(404)
    except ValueError:
        abort(422)

    response = Response(vtt, mimetype="text/vtt")
    response.cache_control.private = True
    response.cache_control.no_store = True
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
