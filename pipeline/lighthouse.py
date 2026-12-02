"""Lighthouse on every built page, locally (user request 2026-12-02). Config: config/lighthouse.yaml.

The local server serves each page exactly as built at /audit/<slug>/<rel>/ (no banner, no
tracker, no noindex), Lighthouse (pinned in package.json, run with Playwright's Chromium)
checks it for mobile and desktop, and the result goes next to the page as lighthouse.json.
Today's iu.de pages ("Before") are audited the same way from their saved snapshots, with
scripts removed, at /audit-snapshot/<source id>/ → data/baseline/lighthouse/<source id>.json.

    python -m pipeline.lighthouse [--programme <slug>] [--before]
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

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "lighthouse.yaml"
LIGHTHOUSE_BIN = ROOT / "node_modules" / ".bin" / "lighthouse"
TS = "%Y-%m-%dT%H:%M:%SZ"
SCORED_MODES = ("binary", "numeric", "metricSavings")
METRICS = {"lcp_ms": "largest-contentful-paint", "cls": "cumulative-layout-shift",
           "tbt_ms": "total-blocking-time"}


def load_lighthouse_config(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or CONFIG).read_text(encoding="utf-8")) or {}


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


def audit_pages(root: Path, cfg: dict, *, pages: list[dict], base_url: str, run,
                chrome: str | None, now, deadline: float | None = None) -> list[dict]:
    """Audit each page for every form factor; write lighthouse.json next to it."""
    out = []
    for p in pages:
        folder = Path(root) / "data" / "pages" / p["slug"] / p["rel"]
        url = f"{base_url}/audit/{p['slug']}/" + (f"{p['rel']}/" if p["rel"] else "")
        sha = page_sha256(folder / "default.html")
        doc = {"page": {"slug": p["slug"], "rel": p["rel"]}, "audited_at": _ts(now),
               "page_sha256": sha,
               "label": "built page", "measurement": cfg.get("measurement", {}),
               "results": {ff: _safe_audit(url, ff, cfg, chrome, run, deadline)
                           for ff in cfg["form_factors"]}}
        try:
            _write(folder / "lighthouse.json", doc)
        except OSError as e:
            doc["write_error"] = str(e)
        out.append(doc)
    return out


def audit_snapshots(root: Path, cfg: dict, *, source_ids: list[str], base_url: str, run,
                    chrome: str | None, now, deadline: float | None = None) -> list[dict]:
    """The "Before": today's iu.de pages from their saved snapshots, scripts removed."""
    out = []
    for sid in source_ids:
        url = f"{base_url}/audit-snapshot/{sid}/"
        doc = {"source_id": sid, "audited_at": _ts(now),
               "label": cfg.get("before_label", "snapshot, scripts removed"),
               "measurement": cfg.get("measurement", {}),
               "results": {ff: _safe_audit(url, ff, cfg, chrome, run, deadline)
                           for ff in cfg["form_factors"]}}
        try:
            _write(Path(root) / cfg["baseline_dir"] / f"{sid}.json", doc)
        except OSError as e:
            doc["write_error"] = str(e)
        out.append(doc)
    return out


def hub_and_model_sources(root: Path, slug: str | None = None) -> list[str]:
    """Saved iu.de programme pages (hub and study model) to compare against."""
    out = []
    for meta in sorted((Path(root) / "data" / "sources").glob("*/meta.json")):
        try:
            m = json.loads(meta.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if m.get("programme") and m.get("role") in ("hub", "model") \
                and (slug is None or m["programme"] == slug) \
                and (meta.parent / "snapshot.html").is_file():
            out.append(meta.parent.name)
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


class _LocalServer:
    """The project's own server on a free local port, for the duration of a run."""

    def __init__(self, root: Path):
        from pipeline.serve.server import make_server
        from pipeline.tracking.events import load_tracking_config
        self.server = make_server(load_tracking_config(), root=Path(root), port=0)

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
    ap.add_argument("--before", action="store_true",
                    help="also audit today's iu.de pages (saved snapshots, scripts removed)")
    a = ap.parse_args(argv)
    cfg = load_lighthouse_config()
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
        before = audit_snapshots(ROOT, cfg, source_ids=hub_and_model_sources(ROOT, a.programme),
                                 base_url=base, run=subprocess_run, chrome=chrome,
                                 now=now, deadline=deadline) if a.before else []
    from pipeline.checks.text import status
    broken = 0
    for d in docs:
        res = check_lighthouse(d, cfg)
        broken += status(res) == "not_run" or "write_error" in d
        label = f"{d['page']['slug']}/{d['page']['rel']}".rstrip("/")
        print(f"{res.status:8} {label}: " + (res.issues[0] if res.issues else "all thresholds met"))
    for d in before:
        s = {ff: (r.get("scores") or {}) for ff, r in d["results"].items()}
        print(f"before   {d['source_id']} ({d['label']}): {s}")
        broken += any("error" in r for r in d["results"].values()) or "write_error" in d
    if broken:
        print(f"{broken} result(s) not usable (see 'not_run' / errors above)")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
