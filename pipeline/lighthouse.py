"""Lighthouse on every built page, locally (user request 2026-12-02). Config: config/lighthouse.yaml.
Switched off since 2026-12-07 (`enabled: false`); the code is kept for docs/lighthouse.md.

A local server serves each overview page exactly as built at /audit/<slug>/, Lighthouse
(pinned in package.json, run with Playwright's Chromium) checks it for mobile and desktop, and
the result goes next to the page as lighthouse.json. The iu.de "Before" comparison was removed
with the scope reduction (2026-12-02).

    python -m pipeline.lighthouse [--programme <slug>]
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import signal
import subprocess
import time
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from pipeline.util import load_yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "lighthouse.yaml"
LIGHTHOUSE_BIN = ROOT / "node_modules" / ".bin" / "lighthouse"
TS = "%Y-%m-%dT%H:%M:%SZ"
SCORED_MODES = ("binary", "numeric", "metricSavings")
METRICS = {"lcp_ms": "largest-contentful-paint", "cls": "cumulative-layout-shift",
           "tbt_ms": "total-blocking-time"}


def load_lighthouse_config(path: Path | None = None) -> dict:
    return load_yaml(path or CONFIG)


def lighthouse_enabled(cfg: dict | None = None) -> bool:
    """The master switch (config/lighthouse.yaml `enabled`, the user 2026-12-07). Off = Lighthouse
    and the layout-shift gate run nowhere and their checks are listed as "Not implemented".
    A config without the key keeps the old behaviour (on). Every reader goes through here."""
    cfg = cfg if isinstance(cfg, dict) else load_lighthouse_config()
    return cfg.get("enabled", True) is not False


def not_implemented_rows(build_cfg: dict | None) -> list[dict]:
    """The catalogue rows (build.yaml `checks`, flag needs_lighthouse) that are switched off:
    [{key, label}] in catalogue order; [] while Lighthouse is on."""
    if lighthouse_enabled():
        return []
    return [{"key": k, "label": str(c.get("label") or k)}
            for k, c in ((build_cfg or {}).get("checks") or {}).items()
            if isinstance(c, dict) and c.get("needs_lighthouse")]


def without_switched_off(build_cfg: dict) -> dict:
    """build_cfg without the switched-off catalogue rows and without the check groups they leave
    empty, so they are neither run, nor "not run", nor counted. Unchanged while Lighthouse is on."""
    off = {r["key"] for r in not_implemented_rows(build_cfg)}
    if not off:
        return build_cfg
    groups = []
    for g in build_cfg.get("check_groups") or []:
        keep = [c for c in g.get("checks") or [] if c not in off]
        if keep or not (g.get("checks") or []):
            groups.append({**g, "checks": keep})
    return {**build_cfg,
            "checks": {k: c for k, c in (build_cfg.get("checks") or {}).items() if k not in off},
            "check_groups": groups}


def find_chrome(cfg: dict, env: dict | None = None) -> str | None:
    """$CHROME_PATH if it exists, else the first existing match of cfg chrome_globs."""
    env = os.environ if env is None else env
    own = env.get("CHROME_PATH")
    if own and Path(own).is_file():
        return own
    for pattern in cfg.get("chrome_globs") or []:
        hits = glob.glob(os.path.expanduser(pattern))
        # newest Playwright revision first (chromium-1255 before chromium-999)
        hits.sort(key=lambda h: [int(n) for n in re.findall(r"\d+", h)], reverse=True)
        for hit in hits:
            if Path(hit).is_file():
                return hit
    return None


def built_pages(root: Path, slug: str | None = None) -> list[dict]:
    """Every data/pages/<slug>/**/default.html, except versions/ and dot folders."""
    base = Path(root) / "data" / "pages"
    out = []
    for html in base.glob("*/**/default.html"):
        rel_parts = html.relative_to(base).parts
        s, folders = rel_parts[0], rel_parts[1:-1]
        if slug and s != slug:
            continue
        if any(p == "versions" or p.startswith(".") for p in rel_parts[:-1]):
            continue
        out.append({"slug": s, "rel": "/".join(folders), "html": html})
    return sorted(out, key=lambda p: (p["slug"], p["rel"]))


def lighthouse_views(page: dict, n: int = 3, cfg: dict | None = None,
                     live=None) -> list[tuple[str, str]]:
    """The (interest, stage) views Lighthouse audits for one page: config `views`, where
    first_interest / last_interest mean the first / last served interest (a non-default
    hero_hook alternative; with none served: default). A page without `variants` has one view,
    its own. `live` (interests listed in live_variants.json, None = no such file) limits the served
    interests to the ones visitors can actually receive (decision 10)."""
    from pipeline.personalise.resolve import DEFAULT, STAGES, _alts
    if "variants" not in page:
        return [(DEFAULT, STAGES[0])]
    cfg = cfg or load_lighthouse_config()
    served = [i for i in _alts(page, "hero_hook") if i != DEFAULT and (live is None or i in live)]
    pick = {"first_interest": served[0] if served else DEFAULT,
            "last_interest": served[-1] if served else DEFAULT}
    views = [(pick.get(i, i), s) for i, s in cfg.get("views") or [[DEFAULT, STAGES[0]]]]
    return views[:max(n, 1)]


def summarize(lhr: dict, cfg: dict) -> dict:
    """The parts of a Lighthouse report we keep: scores, 3 metrics, failing audits."""
    cats = lhr.get("categories") or {}
    audits = lhr.get("audits") or {}
    fixable = cfg.get("fixable_audits") or {}     # the reviser can fix these in the page
    words = cfg.get("audit_words") or {}          # known cause elsewhere, not for the reviser
    failing = []
    for aid, a in audits.items():
        score = a.get("score")
        if a.get("scoreDisplayMode") in SCORED_MODES and isinstance(score, (int, float)) \
                and score < 0.9:
            failing.append({"id": aid, "title": a.get("title") or aid, "score": score,
                            "plain": fixable.get(aid) or words.get(aid) or a.get("title") or aid,
                            "fixable": aid in fixable})
    failing.sort(key=lambda f: (not f["fixable"], f["score"], f["id"]))
    weight = (audits.get("total-byte-weight") or {}).get("numericValue")
    requests = (((audits.get("network-requests") or {}).get("details") or {}).get("items"))
    return {
        "form_factor": (lhr.get("configSettings") or {}).get("formFactor"),
        "lighthouse_version": lhr.get("lighthouseVersion"),
        "scores": {c: (cats.get(c) or {}).get("score") for c in cfg["categories"]},
        "metrics": {k: (audits.get(aid) or {}).get("numericValue") for k, aid in METRICS.items()},
        # Hosting-independent: how much the page makes the browser download.
        "weight_kb": round(weight / 1024, 1) if isinstance(weight, (int, float)) else None,
        "requests": len(requests) if isinstance(requests, list) else None,
        # audit_one turns a runtimeError into an error result; kept for direct callers.
        "runtime_error": (lhr.get("runtimeError") or {}).get("message"),
        "failing": failing,
    }


def audit_one(url: str, form_factor: str, cfg: dict, *, chrome: str | None, run) -> dict:
    """One Lighthouse run. Any failure becomes {"form_factor", "error"}, never a score."""
    args = [url, "--output=json", "--quiet", f"--form-factor={form_factor}",
            "--only-categories=" + ",".join(cfg["categories"]),
            "--chrome-flags=--headless=new"]
    if form_factor == "desktop":
        args.append("--preset=desktop")
    try:
        code, text = run(args, cfg.get("timeout_seconds", 120), chrome)
    except (OSError, subprocess.SubprocessError) as e:
        return {"form_factor": form_factor, "error": f"Lighthouse did not run: {e}"}
    if code != 0:
        return {"form_factor": form_factor, "error": f"Lighthouse exited with {code}"}
    try:
        lhr = json.loads(text)
    except (TypeError, ValueError):
        return {"form_factor": form_factor, "error": "Lighthouse output is not JSON"}
    if not isinstance(lhr, dict):
        return {"form_factor": form_factor, "error": "Lighthouse output is not a report"}
    if lhr.get("runtimeError"):
        return {"form_factor": form_factor,
                "error": f"Lighthouse could not load the page: "
                         f"{lhr['runtimeError'].get('message') or lhr['runtimeError']}"}
    return summarize(lhr, cfg)


def _ts(now) -> str:
    return now if isinstance(now, str) else now.strftime(TS)


def _write(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")


def page_sha256(html_path: Path) -> str | None:
    """Fingerprint of the audited page: a result only counts for the page it was made on."""
    try:
        return hashlib.sha256(Path(html_path).read_bytes()).hexdigest()
    except OSError:
        return None


def _safe_audit(url, ff, cfg, chrome, run, deadline) -> dict:
    """audit_one that never raises and respects the run's overall time budget."""
    if deadline is not None and time.monotonic() > deadline:
        return {"form_factor": ff, "error": "not audited: the run's time budget was used up"}
    try:
        return audit_one(url, ff, cfg, chrome=chrome, run=run)
    except Exception as e:  # one bad page must not stop the batch
        return {"form_factor": ff, "error": f"Lighthouse failed: {type(e).__name__}: {e}"}


def _deadline(cfg) -> float | None:
    minutes = cfg.get("max_total_minutes")
    return time.monotonic() + minutes * 60 if minutes else None


VIEWS_DIR = ".views"      # next to the page; a dot folder, so built_pages never lists it


def _view_name(interest: str, stage: str) -> str:
    return f"{interest}-{stage}"


def variants_sha256(folder: Path) -> str | None:
    """Fingerprint of the page's variants block: views audited on other variants are stale."""
    page = _page_json(Path(folder))
    if "variants" not in page:
        return None
    return hashlib.sha256(json.dumps(page["variants"], sort_keys=True, ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def live_set(folder: Path) -> list[str] | None:
    """The interests served as live in a page folder, sorted (None = no live file: all served).
    lighthouse.json stores it; a different set now makes the audited views stale."""
    from pipeline.personalise.live import read_live
    live = read_live(Path(folder))
    return None if live is None else sorted(live)


def _page_json(folder: Path) -> dict:
    try:
        page = json.loads((folder / "page.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return page if isinstance(page, dict) else {}


def _audit_views(folder: Path, url: str, cfg: dict, chrome, run, deadline, own: dict,
                 live=None) -> dict:
    """Per-view results for a page with variations. The default x exploring view is the page
    itself (its results are reused); every other view is resolved, rendered into
    <page dir>/.views/<interest>-<stage>.html and audited there. Never raises."""
    from pipeline.personalise.resolve import DEFAULT, STAGES
    page = _page_json(folder)
    if "variants" not in page:
        return {}
    shown = folder / VIEWS_DIR
    for old in shown.glob("*.html"):       # only files this function wrote
        old.unlink(missing_ok=True)
    out = {}
    for interest, stage in lighthouse_views(page, cfg=cfg, live=live):
        name = _view_name(interest, stage)
        entry = {"interest": interest, "stage": stage}
        if not (isinstance(interest, str) and isinstance(stage, str)
                and VIEW_FILE.match(f"{name}.html")):
            # ids come from page.json: never turned into a file name unless they are plain
            out[f"invalid-{len(out)}"] = {"interest": str(interest)[:40], "stage": str(stage)[:40],
                "results": {ff: {"form_factor": ff, "error": "view not built: unsafe interest or stage name"}
                            for ff in cfg["form_factors"]}}
            continue
        if (interest, stage) == (DEFAULT, STAGES[0]):
            out[name] = {**entry, "results": own}
            continue
        try:
            from pipeline.build.render import render
            from pipeline.personalise.resolve import resolve, with_moves
            from pipeline.serve.server import _spec
            html = render(with_moves(resolve(page, interest, stage), _spec(folder.parents[2])))
            shown.mkdir(parents=True, exist_ok=True)
            (shown / f"{name}.html").write_text(html, encoding="utf-8")
        except Exception as e:  # noqa: BLE001 - a view that cannot be built is an error, never a score
            err = f"view not built: {type(e).__name__}: {e}"
            out[name] = {**entry, "results": {ff: {"form_factor": ff, "error": err}
                                              for ff in cfg["form_factors"]}}
            continue
        out[name] = {**entry, "results": {
            ff: _safe_audit(f"{url}{VIEWS_DIR}/{name}.html", ff, cfg, chrome, run, deadline)
            for ff in cfg["form_factors"]}}
    return out


def audit_pages(root: Path, cfg: dict, *, pages: list[dict], base_url: str, run,
                chrome: str | None, now, deadline: float | None = None) -> list[dict]:
    """Audit each page for every form factor; write lighthouse.json next to it. A page with a
    variants block is also audited on its views (cfg `views`): doc["views"][<interest>-<stage>]."""
    out = []
    for p in pages:
        folder = Path(root) / "data" / "pages" / p["slug"] / p["rel"]
        url = f"{base_url}/audit/{p['slug']}/" + (f"{p['rel']}/" if p["rel"] else "")
        sha = page_sha256(folder / "default.html")
        from pipeline.personalise.live import read_live
        live = read_live(folder)         # read once: the views and doc["live"] use the same set
        doc = {"page": {"slug": p["slug"], "rel": p["rel"]}, "audited_at": _ts(now),
               "page_sha256": sha,
               "label": "built page", "measurement": cfg.get("measurement", {}),
               "results": {ff: _safe_audit(url, ff, cfg, chrome, run, deadline)
                           for ff in cfg["form_factors"]}}
        views = _audit_views(folder, url, cfg, chrome, run, deadline, doc["results"], live)
        if views:
            doc["views"] = views
            doc["variants_sha256"] = variants_sha256(folder)
            doc["live"] = None if live is None else sorted(live)   # the set the views followed
        try:
            _write(folder / "lighthouse.json", doc)
        except OSError as e:
            doc["write_error"] = str(e)
        out.append(doc)
    return out


# ---------- real runs ----------

def subprocess_run(args: list[str], timeout: int, chrome: str | None) -> tuple[int, str]:
    env = dict(os.environ)
    if chrome:
        env["CHROME_PATH"] = chrome
    # Own process group: on a timeout node AND the Chrome it started are stopped together.
    proc = subprocess.Popen([str(LIGHTHOUSE_BIN), *args], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, env=env, cwd=ROOT,
                            start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        raise
    return proc.returncode, out


SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VIEW_FILE = re.compile(r"^[a-z0-9_]+-[a-z]+\.html$")     # <interest>-<stage>.html


class _LocalServer:
    """A local server for one Lighthouse run: GET /audit/<slug>/ returns
    data/pages/<slug>/default.html exactly as built; /audit/<slug>/.views/<interest>-<stage>.html
    a rendered view of it. Nothing else is served (and an empty /favicon.ico). Bound to
    127.0.0.1 on a free port; standard library only (the old test server was removed with
    the scope reduction, 2026-12-02)."""

    def __init__(self, root: Path):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        pages = Path(root) / "data" / "pages"

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):      # no client address in any log
                pass

            def _file(self, path: str):
                """/audit/<slug>/[<rel>/] -> default.html; .../.views/<name>.html -> a rendered
                view. Every segment is checked, so nothing outside data/pages/ is reachable."""
                parts = path.split("/")
                if len(parts) < 4 or parts[0] != "" or parts[1] != "audit" or not SLUG.match(parts[2]):
                    return None
                tail, mid = parts[-1], parts[3:-1]
                name = None
                if len(mid) >= 1 and mid[-1] == VIEWS_DIR and VIEW_FILE.match(tail):
                    name, mid = tail, mid[:-1]
                elif tail != "":
                    return None
                if not all(SLUG.match(m) and m != "versions" for m in mid):
                    return None
                return pages.joinpath(parts[2], *mid, *((VIEWS_DIR, name) if name else ("default.html",)))

            def do_GET(self):
                path = self.path.split("?", 1)[0].split("#", 1)[0]
                if path == "/favicon.ico":   # no icon locally; no 404 in every audit
                    self.send_response(204)
                    self.end_headers()
                    return
                body = None
                f = self._file(path)
                if f is not None and f.is_file():
                    body = f.read_bytes()
                self.send_response(200 if body is not None else 404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body or b"")))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body or b"")

        class Server(ThreadingHTTPServer):
            daemon_threads = True

        self.server = Server(("127.0.0.1", 0), Handler)

    def __enter__(self) -> str:
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def audit_built_page(root: Path, slug: str, rel: str = "", cfg: dict | None = None,
                     run=subprocess_run) -> dict:
    """For the build/tree run: audit one page, write and return its lighthouse.json."""
    cfg = cfg or load_lighthouse_config()
    with _LocalServer(root) as base:
        return audit_pages(root, cfg, pages=[{"slug": slug, "rel": rel}], base_url=base,
                           run=run, chrome=find_chrome(cfg),
                           now=datetime.now(timezone.utc))[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--programme", help="only this programme slug")
    a = ap.parse_args(argv)
    cfg = load_lighthouse_config()
    if not lighthouse_enabled(cfg):
        print("Lighthouse is switched off (config/lighthouse.yaml enabled: false): not run.")
        return 0
    if not LIGHTHOUSE_BIN.exists():
        print("Lighthouse is not installed: run `npm ci` (or `make setup`).")
        return 2
    chrome = find_chrome(cfg)
    if not chrome:
        print("No Chrome found: run `make setup` (Playwright Chromium) or set CHROME_PATH.")
        return 2
    from pipeline.checks.lighthouse import check_lighthouse
    now, deadline = datetime.now(timezone.utc), _deadline(cfg)
    pages = built_pages(ROOT, a.programme)
    with _LocalServer(ROOT) as base:
        docs = audit_pages(ROOT, cfg, pages=pages, base_url=base, run=subprocess_run,
                           chrome=chrome, now=now, deadline=deadline)
    from pipeline.checks.text import status
    broken = 0
    for d in docs:
        res = check_lighthouse(d, cfg)
        broken += status(res) == "not_run" or "write_error" in d
        label = f"{d['page']['slug']}/{d['page']['rel']}".rstrip("/")
        print(f"{res.status:8} {label}: " + (res.issues[0] if res.issues else "all thresholds met"))
    if broken:
        print(f"{broken} result(s) not usable (see 'not_run' / errors above)")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
