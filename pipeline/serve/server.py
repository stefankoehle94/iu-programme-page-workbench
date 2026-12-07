"""Local test server (rebuilt minimal after the reset e657b47; plan W1, Control OK 2026-12-04).
Standard library only, bound to 127.0.0.1 and nothing else.

GET  /p/<slug>/   a page with a variants block: the view for this request (place -> live check ->
                  resolve -> render); any other page: data/pages/<slug>/default.html as built.
                  Query params read: intent, stage, ch, lt, keyword/utm_term (the ad keyword); header Referer. Anything else is
                  ignored and never echoed. A response to a URL with a query carries a canonical
                  link to the plain page URL.
GET  /danke       the thank-you page after the mock lead form
POST /lead        one form entry -> pipeline/serve/leads.save_lead -> 303 /danke (400 if refused)

Never sets a cookie; never logs or stores the client's address (principle 5). No tracking: that
project is deferred.
"""
from __future__ import annotations

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from pipeline.build.safe_path import segment
from pipeline.personalise.live import live_segments
from pipeline.personalise.place import place
from pipeline.personalise.resolve import DEFAULT, STAGES, reachable_views, resolve, with_moves
from pipeline.personalise.spec import SPEC_PATH, load_spec
from pipeline.serve import leads, pages

ROOT = Path(__file__).resolve().parents[2]
MAX_BODY = 8192
MAX_FINDER_JSON = 2048
ROUTE = re.compile(r"^/p/([a-z0-9]+(?:-[a-z0-9]+)*)/$")
LOCAL = "127.0.0.1"
MAX_PARAM = 200
SIGNAL_PARAMS = ("intent", "stage", "ch", "lt")
KEYWORD_PARAMS = ("keyword", "utm_term")     # the ad keyword; `keyword` wins over `utm_term`


def query_params(raw_path: str) -> dict[str, str]:
    """The four known params, first value each, capped; a broken query reads as empty."""
    try:
        q = parse_qs(urlsplit(raw_path).query, max_num_fields=20)
    except ValueError:
        return {}
    out = {k: q[k][0][:MAX_PARAM] for k in SIGNAL_PARAMS if q.get(k)}
    for k in KEYWORD_PARAMS:
        if q.get(k) and q[k][0].strip():
            out["keyword"] = q[k][0][:MAX_PARAM]
            break
    return out


def signals_from_query(params: dict, referrer: str | None, *, lead_known: bool | None,
                       keyword_map: list | None) -> tuple[dict, list[str]]:
    """The signals `place` reads, from the parsed query (query_params) and the referrer. Shared by
    the server and the Workbench link tester. `lead_known`: True/False = the token was checked
    against the lead file; None = it cannot be checked here (the tester). `keyword_map`: the
    programme's rows, None when missing or broken. Reasons name signal kinds, never values."""
    token = params.get("lt")
    signals = {"intent": params.get("intent"), "stage": params.get("stage"),
               "ch": params.get("ch"), "referrer": referrer,
               "lead_token": token if token and lead_known else None}
    reasons = []
    if params.get("keyword"):
        if keyword_map is None:
            reasons.append("keyword map missing or broken, ad keyword ignored")
        else:
            signals["keyword"], signals["keyword_map"] = params["keyword"], keyword_map
    if token and lead_known is None:
        reasons.append("lead links are checked on the server, not here")
    elif token and not lead_known:
        reasons.append("lead token not recognised, ignored")
    return signals, reasons


def _keyword_map(root: Path, slug: str) -> list | None:
    """The programme's keyword map rows (data/keywords/<slug>.json), or None when missing/broken."""
    try:
        doc = json.loads((root / "data" / "keywords" / f"{segment(slug)}.json").read_text("utf-8"))
        rows = doc["keywords"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return rows if isinstance(rows, list) else None


def _with_canonical(html: str, slug: str) -> str:
    return html.replace("</head>", f'<link rel="canonical" href="/p/{slug}/">\n</head>', 1)


def _spec(root: Path) -> dict:
    own = root / "config" / "personalisation.yaml"
    return load_spec(own if own.is_file() else SPEC_PATH)


def _page_json(folder: Path) -> dict:
    try:
        page = json.loads((folder / "page.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return page if isinstance(page, dict) else {}


def effective_view(page: dict, placed: dict, live: set | None) -> tuple[str, str, list[str]]:
    """(interest, stage, reasons) actually served for what `place` returned: the live gate
    (decision 10; `live` None = not checked, the Workbench tester), then the reachable fallback
    (an interest the page has no hook for -> default; a stage it has no view for -> the first
    stage, the interest kept). The server and the Workbench link tester both call this."""
    reasons: list[str] = []
    interest, stage = placed["interest"], placed["stage"]
    if live is not None and interest != DEFAULT and interest not in live:
        reasons.append("interest not live, default served")
        interest = DEFAULT
    views = reachable_views(page)
    if interest not in {i for i, _ in views}:
        reasons.append("this interest is not built, default view shown")
        interest = DEFAULT
    if stage not in {s for _, s in views}:
        reasons.append("this stage is not built, first stage shown")
        stage = STAGES[0]
    return interest, stage, reasons


def personalised_html(root: Path, slug: str, params: dict, referrer: str | None,
                      canonical: str | None) -> tuple[str | None, list[str]]:
    """(html, reasons) for a page with variants; (None, reasons) when the page has none or the view
    cannot be built (the caller then serves the built default.html). Reasons name signal kinds,
    never request values."""
    from pipeline.build.render import render
    folder = root / "data" / "pages" / segment(slug)
    page = _page_json(folder)
    if not isinstance(page.get("variants"), dict):
        return None, ["no variants: static page"]
    token = params.get("lt")
    signals, reasons = signals_from_query(
        params, referrer, lead_known=bool(token) and leads.known_lead(root, slug, token),
        keyword_map=_keyword_map(root, slug) if params.get("keyword") else None)
    spec = _spec(root)
    placed = place(signals, spec, page)
    reasons += placed["reasons"]
    interest, stage, more = effective_view(page, placed, live_segments(root, slug))
    reasons += more
    resolved = with_moves(resolve(page, interest, stage), spec)
    return render(resolved, canonical=canonical), reasons


def make_handler(root: Path):
    class Handler(BaseHTTPRequestHandler):
        server_version = "local-test"
        sys_version = ""
        timeout = 5   # per read; a client trickling bytes can hold one thread, but the server
        #               is 127.0.0.1 only and the body is capped at MAX_BODY

        def log_message(self, fmt, *args):
            """Method, path without query, status: no client address, no form data."""
            path = (getattr(self, "path", "") or "").split("?", 1)[0]
            # log_request passes (requestline, code, size); log_error passes (code, message)
            # with client text in the message: keep only the status number
            code = next((a for a in args if isinstance(a, int)), "")
            code = code or next((a for a in args[1:2] if isinstance(a, str) and a.isdigit()), "")
            sys.stderr.write(f"[serve] {getattr(self, 'command', '') or ''} {path} {code}\n")

        def _send(self, status: int, body: str = "", headers: dict | None = None):
            data = body.encode("utf-8")
            self.send_response(status)
            if data:
                self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if data:
                self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?", 1)[0].split("#", 1)[0]
            if path == pages.THANKS_PATH:
                return self._send(200, pages.thanks_page())
            m = ROUTE.match(path)
            if m and m.group(1) in leads._slugs(root):
                slug = m.group(1)
                f = root / "data" / "pages" / slug / "default.html"
                has_query = bool(urlsplit(self.path).query)
                canonical = f"/p/{slug}/" if has_query else None
                try:
                    html, reasons = personalised_html(root, slug, query_params(self.path),
                                                      self.headers.get("Referer"), canonical)
                except Exception as e:  # noqa: BLE001 - a view that cannot be built falls back to the built page
                    html, reasons = None, [f"view not built ({type(e).__name__}), default page served"]
                if reasons:
                    sys.stderr.write(f"[serve] view: {'; '.join(reasons)}\n")
                if html is not None:
                    return self._send(200, html)
                if f.is_file():
                    built = f.read_text("utf-8")
                    return self._send(200, _with_canonical(built, slug) if has_query else built)
            return self._send(404, "<h1>Nicht gefunden</h1>")

        def do_POST(self):
            if self.path.split("?", 1)[0] != "/lead":
                return self._send(404)
            origin = self.headers.get("Origin")
            own = f"http://{LOCAL}:{self.server.server_address[1]}"
            if origin is not None and origin != own:   # another web page posting here
                return self._send(403)
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._send(400)
            if length < 0:
                return self._send(400)
            if length > MAX_BODY:
                return self._send(413)
            try:
                form = parse_qs(self.rfile.read(length).decode("utf-8"), max_num_fields=20)
                entry = {k: v[0] for k, v in form.items() if v}
                if entry.get("finder_answers"):
                    if len(entry["finder_answers"]) > MAX_FINDER_JSON:
                        raise ValueError("finder answers too long")
                    entry["finder_answers"] = json.loads(entry["finder_answers"])
                leads.save_lead(entry.pop("programme", ""), entry, root=root)
            except leads.LeadRejected as e:
                return self._send(400, pages.refused_page(str(e)))
            except (ValueError, UnicodeDecodeError, RecursionError):
                return self._send(400, pages.refused_page("Ungültige Eingabe."))
            except OSError:                       # e.g. disk full: plain answer, no trace
                return self._send(500)
            return self._send(303, headers={"Location": pages.THANKS_PATH})

    return Handler


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        """The default prints the client address; print only the error."""
        sys.stderr.write(f"[serve] error: {sys.exc_info()[1]!r}\n")


def make_server(*, root: Path = ROOT, port: int = 0, host: str = LOCAL) -> ThreadingHTTPServer:
    if host != LOCAL:
        raise ValueError("the test server only runs on 127.0.0.1")
    return LocalServer((LOCAL, port), make_handler(Path(root)))
