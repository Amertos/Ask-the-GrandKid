def test_security_headers_are_set(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert resp.headers["x-frame-options"] == "SAMEORIGIN"


def test_social_preview_tags(client):
    html = client.get("/").text
    assert 'property="og:title"' in html
    assert "Kincheck" in html
    assert 'content="http://testserver/static/og.png"' in html
    assert 'name="twitter:card"' in html
    assert 'content="summary_large_image"' in html


def test_og_image_is_served(client):
    resp = client.get("/static/og.png")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    assert len(resp.content) > 10_000
