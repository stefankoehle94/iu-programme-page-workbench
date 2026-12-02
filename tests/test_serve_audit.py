"""Lighthouse routes of the local server: pages exactly as built, no banner, no tracker, no noindex."""
import http.client
import json
import threading

import pytest

from pipeline.serve.server import make_server
from pipeline.tracking.events import load_tracking_config

BUILT = ('<!doctype html><html lang="de"><head><title>Built</title></head>'
         '<body><h1>Built page</h1><a data-cta href="#">Go</a></body></html>')
SNAP = ('<html><head><title>Snap</title><script>evil()</script></head><body><h1>Snap body</h1>'
        '<form action="/x"><input name="a"></form></body></html>')


@pytest.fixture
def port(tmp_path):
    cfg = load_tracking_config()
    root = tmp_path / "root"
    pages = root / "data" / "pages" / "prog-a"
    (pages / "kosten").mkdir(parents=True)
    (pages / "default.html").write_text(BUILT, encoding="utf-8")
    (pages / "kosten" / "default.html").write_text(BUILT.replace("Built page", "Kosten page"), encoding="utf-8")
    (pages / "versions" / "v1").mkdir(parents=True)
    (pages / "versions" / "v1" / "default.html").write_text(BUILT, encoding="utf-8")
    (pages / ".hidden").mkdir()
    (pages / ".hidden" / "default.html").write_text(BUILT, encoding="utf-8")
    src = root / "data" / "sources" / "src-1"
    src.mkdir(parents=True)
    (src / "snapshot.html").write_text(SNAP, encoding="utf-8")
    (src / "meta.json").write_text(json.dumps({"programme": "prog-a", "role": "hub",
                                               "url": "https://example.com/hub"}), encoding="utf-8")
    (root / "config").mkdir()
    (root / "config" / "programmes.yaml").write_text("programmes:\n- slug: prog-a\n", encoding="utf-8")
    server = make_server(cfg, root=root, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def get(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", path)
    resp = conn.getresponse()
    body = resp.read().decode("utf-8", "replace")
    conn.close()
    return resp.status, body, resp


def test_audit_top_page_served_exactly_as_built(port):
    """The top page body is the built file, byte for byte."""
    status, body, _ = get(port, "/audit/prog-a/")
    assert status == 200 and body == BUILT


def test_audit_nested_page_served(port):
    """A nested page is served at /audit/<slug>/<rel>/."""
    status, body, _ = get(port, "/audit/prog-a/kosten/")
    assert status == 200 and "Kosten page" in body


@pytest.mark.parametrize("path", ["/audit/prog-a/", "/audit/prog-a/kosten/", "/audit-snapshot/src-1/"])
def test_audit_routes_add_nothing(port, path):
    """No banner, tracker, noindex meta or X-Robots-Tag, and no cookie."""
    status, body, resp = get(port, path)
    assert status == 200
    assert "data-case-banner" not in body and "/tracker.js" not in body
    assert "noindex" not in body.lower() and 'name="robots"' not in body
    assert resp.getheader("X-Robots-Tag") is None
    assert resp.getheader("Set-Cookie") is None


def test_audit_snapshot_is_cleaned(port):
    """The control snapshot keeps its text but loses scripts and forms."""
    _, body, _ = get(port, "/audit-snapshot/src-1/")
    assert "Snap body" in body
    assert "<script" not in body.lower() and "evil()" not in body and "<form" not in body.lower()


@pytest.mark.parametrize("path", [
    "/audit/nope/", "/audit/prog-a/missing/", "/audit/prog-a/../", "/audit/prog-a/%2e%2e/",
    "/audit/../prog-a/", "/audit/prog-a/versions/v1/", "/audit/prog-a/kosten/versions/",
    "/audit/prog-a/.hidden/", "/audit/prog-a/kosten/../../../etc/passwd",
    "/audit-snapshot/nope/", "/audit-snapshot/../", "/audit-snapshot/%2e%2e/",
    "/audit-snapshot/bad%20id/", "/audit-snapshot/src-1/extra/"])
def test_audit_bad_paths_are_404(port, path):
    """Unknown, traversal, versions, dot-folder and invalid-id paths give 404."""
    assert get(port, path)[0] == 404


def test_existing_route_keeps_noindex_and_banner(port):
    """Regression: /p/<slug>/ still has noindex, banner and X-Robots-Tag."""
    cfg = load_tracking_config()
    status, body, resp = get(port, "/p/prog-a/")
    assert status == 200 and 'name="robots"' in body and cfg["banner"] in body
    assert resp.getheader("X-Robots-Tag") == "noindex"


def test_favicon_is_empty_not_404(port):
    """/favicon.ico answers 204, so local audits don't log a console error a real host wouldn't have."""
    status, body, _ = get(port, "/favicon.ico")
    assert status == 204 and body == ""


def test_audit_route_does_not_follow_symlink_outside(tmp_path, port):
    """Planted: a link inside data/pages/<slug> pointing outside the folder is not served."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "default.html").write_text("<p>secret</p>", encoding="utf-8")
    (tmp_path / "root" / "data" / "pages" / "prog-a" / "evil").symlink_to(outside)
    status, body, _ = get(port, "/audit/prog-a/evil/")
    assert status == 404 and "secret" not in body
