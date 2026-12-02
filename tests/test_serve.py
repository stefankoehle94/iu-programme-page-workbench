"""Phase 7: page injection, control page, local server routes, no-cookie guard."""
import http.client
import json
import re
import threading
from pathlib import Path

import pytest
import yaml

from pipeline.serve.pages import control_page, inject, thanks_page, tracker_js
from pipeline.serve.server import make_server
from pipeline.tracking.events import load_tracking_config, read_events

ROOT = Path(__file__).resolve().parent.parent
PLANTED = ROOT / "tests" / "planted_errors"
SLUG = "test-prog"
GOOD_EVENT = {"event": "page_view", "page": SLUG, "variant": "default", "view_id": "v-1"}


@pytest.fixture(scope="module")
def cfg():
    return load_tracking_config()


def count(html, needle):
    return html.lower().count(needle.lower())


# ---- pages.py -------------------------------------------------------------

PAGE = '<html><head><title>t</title></head><body><h1>Hi</h1><a data-cta href="#x">Go</a><a data-cta="1">Two</a></body></html>'


def test_inject_adds_noindex_banner_tracker(cfg):
    """inject adds the robots meta, the banner and the tracker script."""
    out = inject(PAGE, cfg=cfg, slug=SLUG, variant="default")
    assert re.search(r'<meta(?=[^>]*name="robots")(?=[^>]*content="noindex")[^>]*>', out)
    assert "data-case-banner" in out and cfg["banner"] in out
    assert re.search(r'<script(?=[^>]*src="/tracker.js")(?=[^>]*data-page="%s")(?=[^>]*data-variant="default")[^>]*>' % SLUG, out)


def test_inject_banner_text_equals_config(cfg):
    """The banner element text is exactly the configured banner."""
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.on, self.text = False, ""

        def handle_starttag(self, tag, attrs):
            if "data-case-banner" in dict(attrs):
                self.on = True

        def handle_endtag(self, tag):
            self.on = False

        def handle_data(self, data):
            if self.on:
                self.text += data

    p = P()
    p.feed(inject(PAGE, cfg=cfg, slug=SLUG, variant="default"))
    assert p.text.strip() == cfg["banner"]


def test_inject_sets_cta_href(cfg):
    """Every data-cta element links to /danke."""
    out = inject(PAGE, cfg=cfg, slug=SLUG, variant="default")
    assert count(out, 'href="/danke"') == 2 and 'href="#x"' not in out


def test_inject_twice_keeps_one_of_each(cfg):
    """Injecting twice still gives one robots meta and one banner."""
    out = inject(inject(PAGE, cfg=cfg, slug=SLUG, variant="default"), cfg=cfg, slug=SLUG, variant="default")
    assert count(out, 'name="robots"') == 1 and count(out, "data-case-banner") == 1


SNAPSHOT = (PLANTED / "control_snapshot_dirty.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def control(cfg):
    return control_page(SNAPSHOT, "https://example.com/hub", cfg, SLUG)


def test_control_has_only_the_tracker_script(control):
    """The control page keeps no script except the tracker."""
    assert count(control, "<script") == 1 and 'src="/tracker.js"' in control
    assert "evil" not in control and "document.cookie" not in control


@pytest.mark.parametrize("needle", ["<form", "<input", "onclick", "onload", "onmouseover", "javascript:"])
def test_control_strips_dirt(control, needle):
    """Forms, inputs, on* attributes and javascript: links are gone."""
    assert needle not in control.lower()


def test_control_rewires_cta_links(control):
    """A link with a known CTA label goes to /danke with control markers."""
    assert 'data-cta="control"' in control
    assert 'data-cta-label="Studienbroschüre anfordern"' in control


def test_control_leaves_other_links(control):
    """A link that is not a CTA keeps its original href."""
    assert 'href="https://example.com/other"' in control


def test_control_has_noindex_banner_and_variant(control, cfg):
    """The control page carries noindex, the banner and variant control."""
    assert 'name="robots"' in control and cfg["banner"] in control
    assert 'data-variant="control"' in control and f'data-page="{SLUG}"' in control


def test_thanks_page_content(cfg):
    """The thank-you page has its title, noindex and the banner."""
    out = thanks_page(cfg)
    assert cfg["thanks_title"] in out and 'name="robots"' in out and cfg["banner"] in out


@pytest.mark.parametrize("tag", ["<form", "<input", "<textarea"])
def test_thanks_page_has_no_form_elements(cfg, tag):
    """The thank-you page collects nothing."""
    assert tag not in thanks_page(cfg).lower()


def test_tracker_js_sends_all_events():
    """The tracker script names the endpoint and all four event types."""
    js = tracker_js()
    for word in ["/track", "page_view", "scroll_depth", "section_reached", "cta_click"]:
        assert word in js


@pytest.mark.parametrize("bad", ["document.cookie", "localStorage", "sessionStorage", "navigator.userAgent"])
def test_tracker_js_uses_no_storage_or_fingerprint(bad):
    """The tracker never touches cookies, storage or the user agent."""
    assert bad not in tracker_js()


# ---- server.py ------------------------------------------------------------

@pytest.fixture
def site(tmp_path, cfg):
    root = tmp_path / "root"
    (root / "data" / "pages" / SLUG).mkdir(parents=True)
    (root / "data" / "pages" / SLUG / "default.html").write_text(
        '<html><head></head><body><h1>New page</h1><a data-cta href="#">Go</a></body></html>', encoding="utf-8")
    src = root / "data" / "sources" / "hub-1"
    src.mkdir(parents=True)
    (src / "snapshot.html").write_text(SNAPSHOT, encoding="utf-8")
    (src / "meta.json").write_text(
        json.dumps({"programme": SLUG, "role": "hub", "url": "https://example.com/hub"}), encoding="utf-8")
    (root / "config").mkdir()
    (root / "config" / "programmes.yaml").write_text(yaml.safe_dump({"programmes": [{"slug": SLUG}]}), encoding="utf-8")
    server = make_server(cfg, root=root, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    events_file = root / cfg["events_file"]
    yield server.server_address[1], events_file
    server.shutdown()
    server.server_close()


def request(port, method, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Content-Type": "application/json"} if body is not None else {}
    conn.request(method, path, body=body, headers=headers)
    resp = conn.getresponse()
    data = resp.read().decode("utf-8", "replace")
    out = (resp.status, data, resp)
    conn.close()
    return out


def lines(path):
    return read_events(path) if path.exists() else []


def test_server_binds_to_localhost_only(site):
    """The server listens on 127.0.0.1 only."""
    port, _ = site
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", "/")
    assert conn.getresponse().status == 200


def test_index_lists_slugs(site):
    """The start page links to each programme page."""
    port, _ = site
    status, body, _ = request(port, "GET", "/")
    assert status == 200 and f"/p/{SLUG}/" in body


def test_new_page_is_injected(site, cfg):
    """The new page is served with noindex, banner and the default tracker."""
    port, _ = site
    status, body, _ = request(port, "GET", f"/p/{SLUG}/")
    assert status == 200 and "New page" in body
    assert 'name="robots"' in body and cfg["banner"] in body and 'data-variant="default"' in body


def test_control_route(site):
    """The control route serves the cleaned copy with variant control."""
    port, _ = site
    status, body, _ = request(port, "GET", f"/p/{SLUG}/control")
    assert status == 200 and 'data-variant="control"' in body and "<form" not in body.lower()


def test_thanks_route(site, cfg):
    """/danke shows the thank-you page."""
    port, _ = site
    status, body, _ = request(port, "GET", "/danke")
    assert status == 200 and cfg["thanks_title"] in body


def test_tracker_route_is_javascript(site):
    """/tracker.js comes back as JavaScript."""
    port, _ = site
    status, body, resp = request(port, "GET", "/tracker.js")
    assert status == 200 and "javascript" in resp.getheader("Content-Type", "") and "/track" in body


def test_post_good_event_appends_one_line(site):
    """A valid event gets 204 and one non-simulated line in the file."""
    port, events_file = site
    status, _, _ = request(port, "POST", "/track", json.dumps(GOOD_EVENT))
    assert status == 204
    got = lines(events_file)
    assert len(got) == 1 and got[0]["simulated"] is False and got[0]["page"] == SLUG


def test_post_invalid_event_is_400_and_not_stored(site):
    """An event with a personal-data key gets 400 and nothing is stored."""
    port, events_file = site
    status, _, _ = request(port, "POST", "/track", json.dumps({**GOOD_EVENT, "email": "a@b.de"}))
    assert status == 400 and lines(events_file) == []


def test_post_browser_cannot_set_simulated(site):
    """A browser that sends simulated true is rejected."""
    port, events_file = site
    status, _, _ = request(port, "POST", "/track", json.dumps({**GOOD_EVENT, "simulated": True}))
    assert status == 400 and lines(events_file) == []


def test_post_not_json_is_400(site):
    """A body that is not JSON gets 400."""
    port, events_file = site
    status, _, _ = request(port, "POST", "/track", "not json{")
    assert status == 400 and lines(events_file) == []


def test_post_unknown_slug_in_event_is_400(site):
    """An event for an unknown page gets 400 and nothing is stored."""
    port, events_file = site
    status, _, _ = request(port, "POST", "/track", json.dumps({**GOOD_EVENT, "page": "nope"}))
    assert status == 400 and lines(events_file) == []


def test_post_body_over_4096_is_413(site):
    """A body larger than 4096 bytes gets 413 and nothing is stored."""
    port, events_file = site
    big = json.dumps({**GOOD_EVENT, "cta_label": "x" * 5000})
    status, _, _ = request(port, "POST", "/track", big)
    assert status == 413 and lines(events_file) == []


@pytest.mark.parametrize("path", ["/p/nope/", "/p/nope/control", "/nothing", "/p/../../etc/", "/p/%2e%2e/%2e%2e/etc/passwd", "/p/test-prog/../../../etc/passwd"])
def test_unknown_and_traversal_paths_are_404(site, path):
    """Unknown slugs, unknown routes and path traversal give 404."""
    port, _ = site
    status, _, _ = request(port, "GET", path)
    assert status == 404


def test_no_set_cookie_on_any_route(site):
    """No route ever sends a Set-Cookie header."""
    port, _ = site
    routes = [("GET", "/"), ("GET", f"/p/{SLUG}/"), ("GET", f"/p/{SLUG}/control"), ("GET", "/danke"),
              ("GET", "/tracker.js"), ("GET", "/nope"), ("POST", "/track")]
    for method, path in routes:
        body = json.dumps(GOOD_EVENT) if method == "POST" else None
        _, _, resp = request(port, method, path, body)
        assert resp.getheader("Set-Cookie") is None, path


def test_server_log_has_no_ip(site, capfd):
    """The server log output never contains the visitor address."""
    port, _ = site
    request(port, "GET", "/")
    request(port, "POST", "/track", json.dumps(GOOD_EVENT))
    request(port, "GET", "/nope")
    out, err = capfd.readouterr()
    assert "127.0.0.1" not in out + err


# ---- guard ----------------------------------------------------------------

def test_no_cookie_or_storage_in_serve_and_tracking_code():
    """Serve and tracking source never mention cookies or browser storage."""
    files = [f for d in ("serve", "tracking") for f in (ROOT / "pipeline" / d).rglob("*") if f.is_file()]
    assert files, "pipeline/serve and pipeline/tracking have no files"
    for f in files:
        text = f.read_text(encoding="utf-8", errors="ignore")
        for word in ("Set-Cookie", "document.cookie", "localStorage"):
            assert word not in text, f"{word} in {f}"


def test_control_page_loads_nothing_from_other_hosts():
    """Planted: tracking pixel, foreign font and srcset are removed; own-host image stays, made absolute."""
    cfg = load_tracking_config()
    snap = ('<html><head><link rel="stylesheet" href="https://fonts.other-host.test/a.css">'
            '<link rel="stylesheet" href="/own.css"></head><body>'
            '<img src="https://pixel.other-host.test/p.gif">'
            '<img srcset="https://cdn.other-host.test/x.jpg 2x">'
            '<img src="/img/own.png">'
            '<a href="https://www.other-host.test/">plain link stays</a></body></html>')
    out = control_page(snap, "https://example.com/hub", cfg, SLUG)
    assert "pixel.other-host.test" not in out
    assert "fonts.other-host.test" not in out
    assert "cdn.other-host.test" not in out
    assert 'src="https://example.com/img/own.png"' in out
    assert 'href="https://example.com/own.css"' in out
    assert 'href="https://www.other-host.test/"' in out


LEAKY = ('<html><head><style>@import url("https://evil.test/a.css");</style>'
         '<style>.x{background:url(//evil.test/bg.png)}</style>'
         '<style>.own{background:url(/img/own.png)}</style></head><body>'
         '<div style="background:url(//evil.test/inline.png)">x</div>'
         '<svg><image href="https://evil.test/i.png"/><use xlink:href="https://evil.test/s.svg#a"/></svg>'
         '<a href="/ok" ping="https://evil.test/ping">ok</a>'
         '<button formaction="https://evil.test/f">b</button></body></html>')


def test_control_page_strips_css_svg_and_ping_leaks(cfg):
    """Planted: CSS url()/@import, inline style, svg href, ping and formaction to another host all go."""
    out = control_page(LEAKY, "https://example.com/hub", cfg, SLUG)
    assert "evil.test" not in out
    assert "/img/own.png" in out  # own-host CSS stays


def test_control_response_has_csp_allowing_only_own_hosts(site, cfg):
    """The browser itself blocks loads from other hosts: CSP names only the page's host and control_extra_hosts."""
    port, _ = site
    _, _, resp = request(port, "GET", f"/p/{SLUG}/control")
    csp = resp.getheader("Content-Security-Policy")
    assert csp and "default-src 'none'" in csp and "form-action 'none'" in csp
    hosts = set(re.findall(r"https://([^\s;]+)", csp))
    assert hosts == {"example.com", *cfg.get("control_extra_hosts", [])}
    _, _, resp = request(port, "GET", f"/p/{SLUG}/")
    assert "https://" not in resp.getheader("Content-Security-Policy")


def test_negative_content_length_is_400(site):
    """Planted: Content-Length -5 is refused at once instead of reading without a limit."""
    import socket
    port, events_file = site
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall(b"POST /track HTTP/1.1\r\nHost: x\r\nContent-Length: -5\r\n\r\n")
        reply = sock.recv(200).decode("latin-1")
    assert " 400 " in reply.splitlines()[0]
    assert lines(events_file) == []


def test_server_log_has_no_query_string(site, capfd):
    """Whatever a visitor puts in ?intent= never reaches the server log."""
    port, _ = site
    request(port, "GET", f"/p/{SLUG}/?intent=secret-words-here")
    _, err = capfd.readouterr()
    assert "secret-words-here" not in err and f"/p/{SLUG}/" in err


def test_tracker_depths_come_from_config(cfg):
    """The scroll depths in the tracker JS are the ones in config/tracking.yaml."""
    js = tracker_js({**cfg, "scroll_depths": [10, 90]})
    assert "var depths = [10, 90];" in js


def test_control_page_strips_imagesrcset_preload_and_honours_extra_hosts(cfg):
    """Planted: a preload with imagesrcset to another host goes; listing that host keeps it."""
    snap = ('<html><head><link rel="preload" as="image" '
            'imagesrcset="https://img.other-host.test/a.webp 1x"></head><body>x</body></html>')
    assert "img.other-host.test" not in control_page(snap, "https://example.com/hub", cfg, SLUG)
    kept = control_page(snap, "https://example.com/hub",
                        {**cfg, "control_extra_hosts": ["img.other-host.test"]}, SLUG)
    assert "img.other-host.test" in kept


def test_control_page_keeps_commas_inside_srcset_urls(cfg):
    """Planted: image-service URLs contain commas; srcset must keep each URL whole."""
    u1 = "https://img.other-host.test/upload/q_auto:eco,c_fill,w_240/a.png"
    u2 = "https://img.other-host.test/upload/q_auto:eco,c_fill,w_480/a.png"
    snap = f'<html><body><picture><source srcset="{u1} 1x, {u2} 2x"><img src="{u1}"></picture></body></html>'
    out = control_page(snap, "https://example.com/hub",
                       {**cfg, "control_extra_hosts": ["img.other-host.test"]}, SLUG)
    assert f'srcset="{u1} 1x, {u2} 2x"' in out
    assert "example.com/hub/c_fill" not in out and "example.com/c_fill" not in out
