import pytest


@pytest.mark.parametrize("directory", ["", "sheets/Book 1/", "music/complete/"])
@pytest.mark.parametrize("extension", ["pdf", "PdF"])
def test_pdf_viewer_passes_encoded_media_url_to_inline_viewer(
    backend, tmp_path, directory, extension
):
    filename = f"Café & score #+%.{extension}"
    pdf = tmp_path / "media" / directory / filename
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-1.7\n")

    response = backend.get(
        "/pdf/viewer", query_string={"file": f"/media/{directory}{filename}"}
    )

    assert response.status_code == 200
    assert response.headers["Referrer-Policy"] == "no-referrer"
    page = response.get_data(as_text=True)
    title = f"Café &amp; score #+%.{extension}"
    url = f"/media/{directory.replace(' ', '%20')}Caf%C3%A9%20%26%20score%20%23%2B%25.{extension}"
    assert f"<title>{title}</title>" in page
    assert "<h1" not in page
    assert f'data-pdf-url="{url}"' in page
    assert "<iframe" not in page
    assert 'aria-label="PDF controls"' in page
    assert '<button type="button" id="pdf-fit-page">Fit page</button>' in page
    assert 'class="pdfViewer"' in page
    assert "/static/vendor/pdfjs/5.4.624/web/pdf_viewer.css" in page
    assert 'data-pdfjs-root="/static/vendor/pdfjs/5.4.624/"' in page
    assert f'href="{url}" download="{title}">Download PDF</a>' in page
    assert "Open PDF directly" not in page
    for asset in (
        "/static/css/homepage.min.css",
        "/static/css/pdf-viewer.css",
        "/static/js/pdf-viewer.mjs",
        "/static/icons/favicon.ico",
        "/static/js/add-navbar.js",
        "/static/js/custom-navbar.js",
    ):
        assert asset in page
        assert backend.get(asset).status_code == 200


@pytest.mark.parametrize(
    ("asset", "mime_types"),
    [
        ("build/pdf.mjs", {"text/javascript", "application/javascript"}),
        ("build/pdf.worker.mjs", {"text/javascript", "application/javascript"}),
        ("web/pdf_viewer.mjs", {"text/javascript", "application/javascript"}),
        ("web/pdf_viewer.css", {"text/css"}),
        ("web/images/annotation-note.svg", {"image/svg+xml"}),
        ("cmaps/78-EUC-H.bcmap", None),
        ("standard_fonts/LiberationSans-Regular.ttf", None),
        ("wasm/openjpeg.wasm", {"application/wasm"}),
    ],
)
def test_pdf_viewer_serves_pinned_pdfjs_assets(backend, asset, mime_types):
    response = backend.get(f"/static/vendor/pdfjs/5.4.624/{asset}")

    assert response.status_code == 200
    if mime_types is not None:
        assert response.mimetype in mime_types
    assert response.data


@pytest.mark.parametrize(
    "path",
    [
        "",
        "https://example.test/media/score.pdf",
        "//example.test/score.pdf",
        "/media-other/score.pdf",
        "/media/sheets/../score.pdf",
        "/media/sheets/./score.pdf",
        "/media//score.pdf",
        "/media/sheets/score.pdf/",
        "/media/sheets\\score.pdf",
        "/media/sheets/score\x00.pdf",
        "/media/sheets/score.pdf.txt",
    ],
)
def test_pdf_viewer_rejects_invalid_paths(backend, path):
    assert backend.get("/pdf/viewer", query_string={"file": path}).status_code == 400


def test_pdf_viewer_requires_one_file(backend):
    assert backend.get("/pdf/viewer").status_code == 400
    assert (
        backend.get("/pdf/viewer?file=/media/a.pdf&file=/media/b.pdf").status_code
        == 400
    )


def test_pdf_viewer_rejects_missing_files_directories_and_symlinks(backend, tmp_path):
    sheets = tmp_path / "media/sheets"
    sheets.mkdir(parents=True)
    (sheets / "directory.pdf").mkdir()
    (sheets / "real.pdf").touch()
    (sheets / "alias.pdf").symlink_to(sheets / "real.pdf")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "score.pdf").touch()
    (sheets / "alias").symlink_to(outside, target_is_directory=True)

    for path in ("missing.pdf", "directory.pdf", "alias.pdf", "alias/score.pdf"):
        response = backend.get(
            "/pdf/viewer", query_string={"file": f"/media/sheets/{path}"}
        )
        assert response.status_code == 404
