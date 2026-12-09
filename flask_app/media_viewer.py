from pathlib import Path
from urllib.parse import quote

from flask import abort, request


def viewer_file(media_dir, extensions, directories=None):
    files = request.args.getlist("file")
    if len(files) != 1:
        abort(400)

    # Flask has already decoded the query parameter.
    media_path = files[0]
    parts = media_path.split("/")
    relative = parts[2:]
    if (
        parts[:2] != ["", "media"]
        or not relative
        or any(part in {"", ".", ".."} for part in relative)
        or (directories is not None and (len(relative) < 2 or relative[0] not in directories))
        or "\\" in media_path
        or any(ord(char) < 32 or ord(char) == 127 for char in media_path)
        or Path(relative[-1]).suffix.lower() not in extensions
    ):
        abort(400)

    try:
        root = media_dir.resolve(strict=True)
        target = root.joinpath(*relative)
        if target.resolve(strict=True) != target or not target.is_file():
            abort(404)
    except (OSError, ValueError, RuntimeError):
        abort(404)

    return target.name, quote(media_path)
