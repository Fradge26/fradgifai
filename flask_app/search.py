from flask import Blueprint, abort, make_response, render_template, request, url_for

from .search_index import GROUP_LABELS, read_index

search_bp = Blueprint("search", __name__)


def matches(row, words):
    text = " ".join(str(value) for value in row.values()).casefold()
    return all(word in text for word in words)


def viewer_url(group, row):
    if group == "albums":
        return url_for("music.play", path=row["path"])
    endpoint = "pdf.viewer" if group == "pdfs" else "video.player"
    return url_for(endpoint, file=f"/media/{row['path']}")


def search_context(*, check_empty_index=False):
    query = request.args.get("q", "").strip()
    selected = request.args.get("type", "all")
    if (selected != "all" and selected not in GROUP_LABELS) or len(query) > 200:
        abort(400)
    page = max(1, request.args.get("page", 1, type=int))
    words = query.casefold().split()
    sections = []
    available = True
    if words or check_empty_index:
        try:
            snapshot = read_index()
        except (OSError, ValueError, RuntimeError):
            available = False

    if words and available:
        group_keys = GROUP_LABELS if selected == "all" else (selected,)
        page_size = 10 if selected == "all" else 25
        for group in group_keys:
            results = [row for row in snapshot[group] if matches(row, words)]
            pages = max(1, (len(results) + page_size - 1) // page_size)
            current_page = 1 if selected == "all" else min(page, pages)
            start = (current_page - 1) * page_size
            rows = results[start : start + page_size]
            sections.append(
                {
                    "key": group,
                    "count": len(results),
                    "page": current_page,
                    "pages": pages,
                    "rows": [(row, viewer_url(group, row)) for row in rows],
                }
            )

    return {
        "query": query,
        "selected": selected,
        "groups": GROUP_LABELS,
        "sections": sections,
        "available": available,
    }


def private_search_response(response):
    response.cache_control.private = True
    response.cache_control.no_store = True
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@search_bp.get("/search")
def search():
    return private_search_response(
        make_response(
            render_template(
                "global-search.html",
                search_endpoint="search.search",
                homepage_search=False,
                **search_context(check_empty_index=True),
            )
        )
    )
