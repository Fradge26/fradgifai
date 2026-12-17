def test_about_links_to_request_forms_without_requiring_feedback(backend, monkeypatch):
    monkeypatch.setitem(backend.application.config, "FEEDBACK_SIGNING_KEY", None)
    response = backend.get("/about")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "<h1>About Fradgify</h1>" in html
    assert 'src="/static/js/add-navbar.js"' in html
    assert 'id="about-requests" hidden' in html
    for path in ("/requests/new", "/requests/content/new", "/requests/"):
        assert f'href="{path}"' in html
