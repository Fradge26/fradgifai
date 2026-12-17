import re
from datetime import date

from .. import paths

VERSION = re.compile(r"([0-9]{4})\.([0-9]{2})\.([1-9][0-9]*)")
REQUEST = re.compile(r"(.+) \[([^\]]+)\]\(/requests/\?focus=([1-9][0-9]*)\)")
CATEGORIES = {
    "New features",
    "Improvements",
    "Bug fixes",
    "User requests",
    "Known issues",
    "Under the bonnet",
}


def parse_release(path):
    """Read the changelog's Markdown subset as plain text for Jinja."""
    match = VERSION.fullmatch(path.stem)
    if not match:
        raise ValueError("Invalid release version")
    year, month, number = map(int, match.groups())
    heading, stamp, *body = path.read_text(encoding="utf-8").splitlines()
    draft = stamp.startswith("Draft ")
    day = date.fromisoformat(stamp.removeprefix("Draft "))
    if not heading.startswith("# ") or (day.year, day.month) != (year, month):
        raise ValueError("Invalid release heading or date")

    sections = {}
    category = None
    for line in body:
        if not line.strip():
            continue
        if line.startswith("## ") and line[3:] in CATEGORIES:
            category = line[3:]
        elif category and line.startswith("- ") and line[2:].strip():
            item = line[2:]
            link = REQUEST.fullmatch(item)
            entry = link.groups() if link else (item, None, None)
            sections.setdefault(category, []).append(entry)
        else:
            raise ValueError("Expected a category or list item")
    if not sections:
        raise ValueError("Empty release")
    return {
        "version": path.stem,
        "title": heading[2:],
        "day": day,
        "draft": draft,
        "number": number,
        "sections": sections,
    }


def load_releases():
    releases = []
    for path in paths.RELEASES_DIR.glob("*.md"):
        if paths.unlinked_regular_file(path):
            try:
                releases.append(parse_release(path))
            except (OSError, ValueError):
                continue
    releases.sort(key=lambda note: (note["day"], note["number"]), reverse=True)
    return releases
