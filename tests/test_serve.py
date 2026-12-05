"""Local test server, rebuilt minimal after the reset (plan W1): 127.0.0.1 only, the built page,
/danke and POST /lead. The client address is never logged or stored."""
import http.client
import io
import json
import shutil
import threading
from contextlib import redirect_stderr
from pathlib import Path
from urllib.parse import urlencode

import pytest
import yaml

from pipeline.serve import pages, server

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def site(tmp_path):
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config/settings.yaml", tmp_path / "config/settings.yaml")
    (tmp_path / "config/programmes.yaml").write_text(
        yaml.safe_dump({"programmes": [{"slug": "zz-test", "name": "Test"}]}), encoding="utf-8")
    (tmp_path / "data/pages/zz-test").mkdir(parents=True)
    (tmp_path / "data/pages/zz-test/default.html").write_text(
        "<html><body><form action='/lead' method='post'></form></body></html>", "utf-8")
    srv = server.make_server(root=tmp_path, port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield tmp_path, srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def _req(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request(method, path, body=body, headers=headers or {})
    r = c.getresponse()
    return r.status, dict(r.getheaders()), r.read().decode("utf-8")


FORM = {"programme": "zz-test", "interest": "Fernstudium", "first_name": "Test",
        "last_name": "Eintrag", "email": "test@example.test", "phone": ""}
CT = {"Content-Type": "application/x-www-form-urlencoded"}


def test_server_binds_only_localhost(tmp_path):
    srv = server.make_server(root=tmp_path, port=0)
    try:
        assert srv.server_address[0] == "127.0.0.1"
    finally:
        srv.server_close()
    for host in ("0.0.0.0", "", "192.168.1.5", "::"):
        with pytest.raises(ValueError):
            server.make_server(root=tmp_path, port=0, host=host)


def test_post_lead_stores_and_redirects(site):
    root, port = site
    status, headers, _ = _req(port, "POST", "/lead", urlencode(FORM), CT)
    assert status == 303 and headers["Location"] == pages.THANKS_PATH
    line = json.loads((root / "data/leads/zz-test.jsonl").read_text("utf-8"))
    assert line["mock"] is True and line["email"] == "test@example.test"


def test_post_lead_empty_email_is_400_and_stores_nothing(site):
    root, port = site
    status, _, body = _req(port, "POST", "/lead", urlencode({**FORM, "email": ""}), CT)
    assert status == 400 and "E-Mail" in body
    assert not (root / "data/leads/zz-test.jsonl").exists()


def test_post_lead_too_big_or_bad_finder_json_is_refused(site):
    root, port = site
    assert _req(port, "POST", "/lead", "x=" + "a" * 20000, CT)[0] == 413
    bad = urlencode({**FORM, "finder_answers": "{not json"})
    assert _req(port, "POST", "/lead", bad, CT)[0] == 400
    assert not (root / "data/leads/zz-test.jsonl").exists()


def test_log_has_no_client_address(site):
    _, port = site
    err = io.StringIO()
    with redirect_stderr(err):
        _req(port, "POST", "/lead", urlencode(FORM), CT)
        _req(port, "GET", "/danke?email=test@example.test")
    assert "127.0.0.1" not in err.getvalue() and "example.test" not in err.getvalue()


def test_thanks_page_says_nothing_leaves(site):
    _, port = site
    status, headers, body = _req(port, "GET", pages.THANKS_PATH)
    assert status == 200 and "noindex" in headers.get("X-Robots-Tag", "")
    assert "Nichts verlässt diesen Computer" in body and "Testeinträge" in body
    assert "sicher übertragen" not in body


def test_page_route_serves_built_page_only_for_known_slugs(site):
    _, port = site
    status, _, body = _req(port, "GET", "/p/zz-test/")
    assert status == 200 and "action='/lead'" in body
    for path in ("/p/other/", "/p/../config/", "/p/zz-test/../../config/settings.yaml"):
        assert _req(port, "GET", path)[0] == 404, path


def test_cli_serve_registered(monkeypatch):
    from pipeline import run
    seen = {}
    monkeypatch.setattr(run, "cmd_serve", lambda a: seen.setdefault("port", a.port) or 0)
    run.main(["serve", "--port", "8599"])
    assert seen["port"] == 8599


def test_plant_post_from_another_web_page_is_refused(site):
    root, port = site
    status = _req(port, "POST", "/lead", urlencode(FORM),
                  {**CT, "Origin": "https://evil.example"})[0]
    assert status == 403 and not (root / "data/leads/zz-test.jsonl").exists()
    ok = _req(port, "POST", "/lead", urlencode(FORM), {**CT, "Origin": f"http://127.0.0.1:{port}"})
    assert ok[0] == 303


def test_plant_deeply_nested_finder_json_is_400(site):
    root, port = site
    deep = urlencode({**FORM, "finder_answers": "[" * 1500})
    assert _req(port, "POST", "/lead", deep, CT)[0] == 400
    assert not (root / "data/leads/zz-test.jsonl").exists()


def test_bad_request_line_logs_no_client_text(site):
    import socket
    _, port = site
    err = io.StringIO()
    with redirect_stderr(err):
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        s.sendall(b"GARBAGE /x?email=leak@example.test\r\n\r\n")
        s.recv(1000)
        s.close()
        import time
        time.sleep(0.2)
    assert "leak@example.test" not in err.getvalue() and "127.0.0.1" not in err.getvalue()


@pytest.mark.parametrize("path", [
    "/p/%2e%2e/", "/p/%2E%2E/config/", "/p/zz-test/%2e%2e/%2e%2e/config/settings.yaml",
    "/p//etc/passwd", "/p/zz-test%2F..%2F..%2Fconfig/", "/p/zz-test/report.json",
    "/p/zz-test/../zz-test/", "/p/ZZ-TEST/", "/../config/settings.yaml", "//etc/passwd",
    "/p/zz-test/\\..\\..\\config/",
])
def test_plant_path_traversal_never_leaves_the_built_page(site, path):
    """Audit 2026-12-05: only data/pages/<known slug>/default.html is ever served."""
    _, port = site
    status, _, body = _req(port, "GET", path)
    assert status == 404 and "settings" not in body and "programmes" not in body, path


def test_plant_get_from_another_origin_gets_nothing_extra(site):
    """A GET only reads the built page; a POST from another page is refused (Origin)."""
    _, port = site
    status, headers, _ = _req(port, "GET", "/p/zz-test/", headers={"Origin": "http://evil.test"})
    assert status == 200 and "Access-Control-Allow-Origin" not in headers
    assert "Set-Cookie" not in headers
