"""Fetch and snapshot source pages (Handover §3.2, Phase 1).

Pure helpers (tested offline) plus `fetch_all`, which does the network work.
Nothing here knows about specific programmes: they come from config.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

REQUIRED_META = ("url", "fetched_at", "hash", "tier")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
IGNORED_SCHEMES = ("#", "mailto:", "tel:", "javascript:")


# ---------- links ----------

def _clean(url: str) -> str:
    """Drop query string and fragment."""
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def discover_model_urls(hub_url: str, html: str):
    """Return (kept, dropped): kept = direct child pages of the hub; dropped = (url, reason)."""
    hub = urlsplit(_clean(hub_url))
    hub_path = hub.path if hub.path.endswith("/") else hub.path + "/"
    kept, dropped, seen = set(), [], set()
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.lower().startswith(IGNORED_SCHEMES):
            continue
        url = _clean(urljoin(hub_url, href))
        p = urlsplit(url)
        if p.scheme not in ("http", "https") or url in seen:
            continue
        seen.add(url)
        if p.netloc != hub.netloc:
            dropped.append((url, "other_host"))
        elif p.path == hub_path:
            dropped.append((url, "hub_itself"))
        elif (p.path.startswith(hub_path) and p.path.endswith("/")
              and "/" not in p.path[len(hub_path):-1] and p.path != hub_path):
            kept.add(url)
        else:
            dropped.append((url, "not_child_of_hub"))
    return sorted(kept), dropped


def source_id(url: str) -> str:
    """Stable id from host (without www.) and path, e.g. src_iu-de_a_b."""
    p = urlsplit(url)
    host = p.netloc.lower().removeprefix("www.")
    parts = [host] + [s for s in p.path.lower().split("/") if s]
    slug = "_".join(re.sub(r"[^a-z0-9-]+", "-", s).strip("-") for s in parts)
    return "src_" + slug


def tier_for(url: str, sources_cfg: dict):
    """Tier number for an exactly listed host; 'blocked' for blocked or unknown hosts."""
    host = urlsplit(url).netloc.lower()
    if host in (sources_cfg.get("blocked", {}).get("domains") or []):
        return "blocked"
    for tier, entry in (sources_cfg.get("tiers") or {}).items():
        if host in (entry.get("domains") or []):
            return int(tier)
    return "blocked"


# ---------- text ----------

def _faq_pairs(data):
    """Yield (question, answer) from FAQPage JSON-LD, wherever it is nested."""
    if isinstance(data, list):
        for item in data:
            yield from _faq_pairs(item)
    elif isinstance(data, dict):
        if data.get("@type") == "Question":
            answer = data.get("acceptedAnswer") or {}
            if isinstance(answer, list):
                answer = answer[0] if answer else {}
            yield data.get("name", ""), answer.get("text", "")
        for value in data.values():
            if isinstance(value, (list, dict)):
                yield from _faq_pairs(value)


def extract_text(html: str) -> str:
    """Visible text plus FAQ questions and answers from JSON-LD."""
    soup = BeautifulSoup(html, "html.parser")
    faq = []
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        for q, a in _faq_pairs(data):
            answer = BeautifulSoup(a, "html.parser").get_text(" ", strip=True)
            faq.append(f"F: {q}\nA: {answer}")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    lines = [line.strip() for line in soup.get_text("\n").splitlines()]
    text = "\n".join(line for line in lines if line)
    if faq:
        text += "\n\n=== FAQ (aus strukturierten Daten / JSON-LD) ===\n" + "\n\n".join(faq)
    return text + "\n"


# ---------- snapshots ----------

def _hash(html: str) -> str:
    return "sha256:" + hashlib.sha256(html.encode("utf-8")).hexdigest()


def write_snapshot(base_dir: Path, url: str, html: str, fetched_at: str, tier,
                   extra: dict | None = None) -> Path:
    """Write snapshot.html, text.txt and meta.json into base_dir/<source_id>/."""
    d = Path(base_dir) / source_id(url)
    d.mkdir(parents=True, exist_ok=True)
    (d / "snapshot.html").write_bytes(html.encode("utf-8"))
    (d / "text.txt").write_text(extract_text(html), encoding="utf-8")
    meta = {"id": source_id(url), "url": url, "fetched_at": fetched_at,
            "hash": _hash(html), "tier": tier, **(extra or {})}
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
    return d


def verify_snapshot(d: Path) -> list[str]:
    """List problems with a snapshot folder; empty list = OK."""
    d = Path(d)
    problems = [f"missing {n}" for n in ("snapshot.html", "text.txt", "meta.json")
                if not (d / n).exists()]
    if not (d / "meta.json").exists():
        return problems
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    for key in REQUIRED_META:
        if meta.get(key) in (None, ""):
            problems.append(f"meta.{key} missing or empty")
    if not ISO_DATE.match(str(meta.get("fetched_at") or "")):
        problems.append("meta.fetched_at is not an ISO date")
    if (d / "snapshot.html").exists() and meta.get("hash"):
        raw = (d / "snapshot.html").read_bytes()
        if "sha256:" + hashlib.sha256(raw).hexdigest() != meta["hash"]:
            problems.append("hash does not match snapshot.html")
    return problems


# ---------- robots.txt ----------

def _rules(robots_txt: str, user_agent: str):
    """Disallow patterns for the matching user-agent group (falls back to '*')."""
    groups, agents, current = {}, [], None
    for raw in robots_txt.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (s.strip() for s in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if current is not None:
                agents, current = [], None
            agents.append(value.lower())
        elif key == "disallow":
            if current is None:
                current = []
                for a in agents:
                    groups.setdefault(a, current)
            if value:
                current.append(value)
    return groups.get(user_agent.lower(), groups.get("*", []))


def robots_allows(robots_txt: str, url: str, user_agent: str = "*") -> bool:
    """True if no Disallow rule matches the URL path (supports * and $).

    Limit: 'Allow:' lines are ignored, so we may skip a page that is allowed
    (the safe direction). iu.de's robots.txt has no Allow lines (checked 2026-12-01).
    """
    p = urlsplit(url)
    path = p.path + (f"?{p.query}" if p.query else "")
    for rule in _rules(robots_txt, user_agent):
        regex = "^" + re.escape(rule).replace(r"\*", ".*")
        if regex.endswith(r"\$"):
            regex = regex[:-2] + "$"
        if re.match(regex, path):
            return False
    return True


# ---------- network ----------

DEFAULT_USER_AGENT = "IU-Case-Workbench/0.1 (case study; polite snapshot bot)"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_all(programmes: list[dict], iu_wide: list[dict], sources_cfg: dict,
              out_dir: Path, only: str | None = None, *, user_agent: str = DEFAULT_USER_AGENT,
              pause_seconds: float = 1.0, transport=None,
              independent: list[dict] | None = None) -> dict:
    """Fetch hubs, discovered model pages, IU-wide pages and independent official pages;
    write snapshots + manifest.

    Independent pages ({url, programme}: programme None = valid for all) must be on a
    tier-2 host: IU's own pages are never independent (Stefan, 2026-12-02).

    Safety rules: blocked/unknown hosts are never requested; a page is skipped when
    robots.txt cannot be read (except 404 = no rules) or disallows it; a redirect to a
    blocked host is not saved; two URLs with the same source id are not both saved.
    """
    import httpx

    out_dir = Path(out_dir)
    manifest = {"run_at": _now(), "programmes": {}, "iu_wide": [], "independent": [],
                "failures": []}
    robots: dict[str, str | None] = {}
    done: dict[str, str | None] = {}
    ids: dict[str, str] = {}

    def fail(url: str, reason: str) -> None:
        manifest["failures"].append({"url": url, "reason": reason})
        done[url] = None

    with httpx.Client(headers={"User-Agent": user_agent}, follow_redirects=True,
                      timeout=30, transport=transport) as client:

        def robots_txt(host: str) -> str | None:
            if host not in robots:
                try:
                    r = client.get(host + "/robots.txt")
                    robots[host] = r.text if r.status_code == 200 else (
                        "" if r.status_code == 404 else None)
                except httpx.HTTPError:
                    robots[host] = None
            return robots[host]

        def snap(url: str, extra: dict) -> str | None:
            if url in done:
                return done[url]
            tier = tier_for(url, sources_cfg)
            if tier == "blocked":
                return fail(url, "host not allowed in config/sources.yaml")
            sid = source_id(url)
            if sid in ids and ids[sid] != url:
                return fail(url, f"source id {sid} already used by {ids[sid]}")
            p = urlsplit(url)
            rules = robots_txt(f"{p.scheme}://{p.netloc}")
            if rules is None:
                return fail(url, "robots.txt could not be read")
            if not robots_allows(rules, url, user_agent):
                return fail(url, "robots.txt disallows")
            time.sleep(pause_seconds)
            try:
                r = client.get(url)
            except httpx.HTTPError as e:
                return fail(url, f"network error: {e}")
            if r.status_code != 200:
                return fail(url, f"HTTP {r.status_code}")
            final = str(r.url)
            if tier_for(final, sources_cfg) != tier:
                return fail(url, f"redirected to {final} (different tier)")
            info = {**extra, "http_status": r.status_code, "fetch_method": "httpx"}
            if _clean(final) != _clean(url):
                info["redirected_to"] = final
            d = write_snapshot(out_dir, url, r.text, _now(), tier, info)
            ids[sid] = url
            done[url] = d.name
            return d.name

        for prog in programmes:
            if only and prog["slug"] != only:
                continue
            slug, hub = prog["slug"], prog["hub_url"]
            hub_id = snap(hub, {"programme": slug, "role": "hub"})
            entry = {"hub": hub_id, "models": {}, "dropped_links": {}}
            if hub_id:
                html = (out_dir / hub_id / "snapshot.html").read_text(encoding="utf-8")
                kept, dropped = discover_model_urls(hub, html)
                for reason in sorted({r for _, r in dropped}):
                    entry["dropped_links"][reason] = sum(1 for _, r in dropped if r == reason)
                for url in kept:
                    model = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
                    entry["models"][model] = snap(url, {"programme": slug, "role": "model",
                                                        "model": model})
            manifest["programmes"][slug] = entry

        if not only:
            for page in iu_wide:
                sid = snap(page["url"], {"role": "iu_wide", "question": page.get("question")})
                manifest["iu_wide"].append({"url": page["url"], "id": sid})

        for page in independent or []:
            prog = page.get("programme")
            if only and prog not in (None, only):
                continue
            if tier_for(page["url"], sources_cfg) != 2:
                fail(page["url"], "independent pages must be on a tier-2 host "
                                  "(config/sources.yaml)")
                sid = None
            else:
                sid = snap(page["url"], {"role": "independent", "for_programme": prog})
            manifest["independent"].append({"url": page["url"], "id": sid})

    out_dir.mkdir(parents=True, exist_ok=True)
    name = "manifest.json" if not only else f"manifest_{only}.json"
    (out_dir / name).write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                encoding="utf-8")
    return manifest
