"""Local test server (Handover §6.1). Standard library only, bound to 127.0.0.1.

GET  /                  list of pages
GET  /p/<slug>/         our page (variant "default")
GET  /p/<slug>/control  today's iu.de hub page, cleaned (variant "control")
GET  /danke             thank-you page every CTA leads to
GET  /tracker.js        the tracker
POST /track             one event -> data/tracking/events.jsonl

Never sets a cookie, never logs or stores the visitor's IP address.
"""
from __future__ import annotations

import json
import re
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import yaml

from pipeline.serve import pages
from pipeline.tracking.events import EventRejected, append_events, clean_event

MAX_BODY = 4096
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ROUTE = re.compile(r"^/p/([^/]+)/(control)?$")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Site:
    """Everything the handler reads from disk, resolved against one root folder."""

    def __init__(self, cfg: dict, root: Path):
        self.cfg, self.root = cfg, Path(root)
        self.events_file = self.root / cfg["events_file"]
        self.lock = threading.Lock()

    def slugs(self) -> list[str]:
        data = yaml.safe_load((self.root / "config" / "programmes.yaml").read_text("utf-8"))
        return [p["slug"] for p in data.get("programmes", []) if SLUG.match(p.get("slug", ""))]

    def default_html(self, slug: str) -> str | None:
        path = self.root / "data" / "pages" / slug / "default.html"
        return path.read_text("utf-8") if path.is_file() else None

    def hub_snapshot(self, slug: str) -> tuple[str, str] | None:
        for meta_path in sorted((self.root / "data" / "sources").glob("*/meta.json")):
            try:
                meta = json.loads(meta_path.read_text("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            snapshot = meta_path.parent / "snapshot.html"
            if (meta.get("programme") == slug and meta.get("role") == "hub"
                    and meta.get("url") and snapshot.is_file()):
                return snapshot.read_text("utf-8"), meta["url"]
        return None

    def track(self, raw) -> None:
        event = clean_event(raw, self.cfg, known_slugs=self.slugs(), ts=_now(),
                            simulated=False)
        with self.lock:
            append_events(self.events_file, [event])


def make_handler(site: Site):
    class Handler(BaseHTTPRequestHandler):
        server_version = "local-test"
        sys_version = ""

        timeout = 5  # a slow or broken client cannot hold a thread for long

        def log_message(self, fmt, *args):
            """No client address and no query string in the log (principle 5)."""
            path = (getattr(self, "path", "") or "").split("?", 1)[0]
            status = args[1] if len(args) > 1 else ""
            sys.stderr.write(f"[serve] {getattr(self, 'command', '')} {path} {status}\n")

        def _send(self, status: int, body: str = "", ctype: str = "text/html; charset=utf-8",
                  csp_hosts: tuple = ()):
            data = body.encode("utf-8")
            self.send_response(status)
            if data:
                self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", pages.content_security_policy(*csp_hosts))
            self.end_headers()
            if data:
                self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?", 1)[0].split("#", 1)[0]
            cfg = site.cfg
            if path == "/":
                return self._send(200, pages.index_page(cfg, site.slugs()))
            if path == pages.THANKS_PATH:
                return self._send(200, pages.thanks_page(cfg))
            if path == pages.TRACKER_PATH:
                return self._send(200, pages.tracker_js(cfg), "text/javascript; charset=utf-8")
            match = ROUTE.match(path)
            if match and match.group(1) in site.slugs():
                slug = match.group(1)
                if match.group(2):
                    found = site.hub_snapshot(slug)
                    if found:
                        html, url = found
                        return self._send(200, pages.control_page(html, url, cfg, slug),
                                          csp_hosts=(urlparse(url).netloc,
                                                     *cfg.get("control_extra_hosts", [])))
                else:
                    html = site.default_html(slug)
                    if html is not None:
                        return self._send(200, pages.inject(html, cfg=cfg, slug=slug,
                                                            variant="default"))
            return self._send(404, "<h1>Nicht gefunden</h1>")

        def do_POST(self):
            if self.path.split("?", 1)[0] != "/track":
                return self._send(404)
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._send(400)
            if length < 0:
                return self._send(400)
            if length > MAX_BODY:
                return self._send(413)
            try:
                raw = json.loads(self.rfile.read(length).decode("utf-8") or "null")
                site.track(raw)
            except (EventRejected, json.JSONDecodeError, UnicodeDecodeError):
                return self._send(400)
            except OSError:  # e.g. disk full: answer plainly, no stack trace to the browser
                return self._send(500)
            return self._send(204)

    return Handler


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        """The default prints the client address; print only the error."""
        sys.stderr.write(f"[serve] error: {sys.exc_info()[1]!r}\n")


def make_server(cfg: dict, *, root: Path, port: int = 0) -> ThreadingHTTPServer:
    host = cfg.get("server", {}).get("host", "127.0.0.1")
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("the test server only runs locally")
    return LocalServer(("127.0.0.1", port), make_handler(Site(cfg, root)))
