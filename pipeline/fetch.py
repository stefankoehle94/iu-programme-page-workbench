"""Fetch and snapshot source pages (Handover §3.2, Phase 1).

Pure helpers (tested offline) plus `fetch_all`, which does the network work.
Nothing here knows about specific programmes: they come from config.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from pipeline.util import utc_now as _now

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
    """Stable id from host (without www.), path and query, e.g. src_iu-de_a_b. The query counts
    (2026-12-03): job-futuromat.iab.de/?job=58770 and ?job=12345 are different pages."""
    p = urlsplit(url)
    host = p.netloc.lower().removeprefix("www.")
    parts = [host] + [s for s in p.path.lower().split("/") if s] + ([p.query.lower()] if p.query else [])
    slug = "_".join(re.sub(r"[^a-z0-9-]+", "-", s).strip("-") for s in parts)
    return "src_" + slug


def tier_for(url: str, sources_cfg: dict):
    """Tier number for an exactly listed host; 'blocked' for blocked or unknown hosts. A
    programme brief (brief://...) has the tier config/sources.yaml brief_sources gives it."""
    brief = sources_cfg.get("brief_sources") or {}
    if brief and urlsplit(url).scheme == brief.get("scheme"):
        return int(brief["tier"])
    host = urlsplit(url).netloc.lower()
    if host in [h.lower() for h in sources_cfg.get("baseline_only_hosts") or []]:
        return "baseline"                    # SEA pages: saved for comparison, never proof
    if host in (sources_cfg.get("blocked", {}).get("domains") or []):
        return "blocked"
    if host in [h.lower() for h in sources_cfg.get("question_only_hosts") or []]:
        return "questions"                   # forums: what people ask, never proof (2026-12-03)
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


_FOOTNOTE = re.compile(r"\s*\|\s*\d{1,3}\s+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ„\"(])")


def pdf_text_to_html(text: str) -> str:
    """Text taken from a PDF -> simple HTML, one sentence per paragraph, so quotes and rule
    patterns work as on any web page: a hyphen at a line end joins the word ("verab-\n
    schiedet"), footnote markers ("|3") go, whitespace collapses. The words stay as printed."""
    import html as htmllib
    t = re.sub(r"(\w)-\s*\n\s*(?=[a-zäöüß])", r"\1", text or "")
    t = _FOOTNOTE.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return "<html><body>" + "".join(f"<p>{htmllib.escape(s)}</p>"
                                    for s in _SENTENCE_END.split(t) if s.strip()) + \
        "</body></html>"


def pdf_to_html(data: bytes) -> str:
    """A PDF file (bytes) -> HTML via pdf_text_to_html (pypdf; approved by the user 2026-12-03)."""
    import io
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return pdf_text_to_html("\n".join((page.extract_text() or "") for page in reader.pages))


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
    if meta.get("pdf_hash"):                       # the original PDF kept as proof
        pdf = d / "source.pdf"
        if not pdf.exists():
            problems.append("missing source.pdf")
        elif "sha256:" + hashlib.sha256(pdf.read_bytes()).hexdigest() != meta["pdf_hash"]:
            problems.append("hash does not match source.pdf")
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

RETRY_STATUSES = (429, 503)
MAX_HOPS = 5
MAX_BYTES = 20_000_000      # code audit 2026-12-05: no page or PDF of ours is near this size


def _private_address(host: str) -> bool:
    """An IP literal (or localhost) that points inside this machine or network: never
    requested, even if someone lists it (code audit 2026-12-05: SSRF)."""
    import ipaddress
    h = (host or "").strip("[]").lower()
    if h in ("localhost", "") or h.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return False                       # a name: the allowlist decides
    return not ip.is_global


class _Refused(Exception):
    """A redirect hop that the safety rules do not allow."""


def same_site(page_host: str, other_host: str) -> bool:
    """Same registrable domain (last two labels): web.arbeitsagentur.de and
    rest.arbeitsagentur.de yes; evil-arbeitsagentur.de no. Good enough for .de/.org hosts."""
    def site(h: str) -> str:
        return ".".join(h.lower().split(":")[0].split(".")[-2:])
    return site(page_host) == site(other_host)
DEFAULT_USER_AGENT = "IU-Case-Workbench/0.1 (case study; polite snapshot bot)"


def fetch_all(programmes: list[dict], iu_wide: list[dict], sources_cfg: dict,
              out_dir: Path, only: str | None = None, *, user_agent: str = DEFAULT_USER_AGENT,
              pause_seconds: float = 1.0, transport=None,
              independent: list[dict] | None = None, renderer=None, retries: int = 2,
              backoff_seconds: float = 2.0, manifest_name: str | None = None,
              reuse: bool = False, quality: dict | None = None) -> dict:
    """Fetch hubs, discovered model pages, IU-wide pages and independent official pages;
    write snapshots + manifest.

    Independent pages ({url, programme, render}: programme None = valid for all) must be on a
    tier-2 host: IU's own pages are never independent (Stefan, 2026-12-02). A page with
    render: true comes from renderer(url, user_agent) -> (final_url, html), a real browser
    (pipeline/browser.py), after the same allowlist and robots.txt checks. HTTP 429/503 is
    retried `retries` times with backoff. Hosts in sources.yaml hand_saved_only_hosts are
    never requested: only a person saves those pages (import_source).

    reuse=True (Phase 10, reproducible runs): a page whose saved snapshot is intact
    (verify_snapshot) is not requested again; only missing or broken ones are fetched.
    Without reuse every page is requested; a page whose hash differs from its saved snapshot
    is listed in manifest["changed"] (the hook for "needs update").

    Safety rules: blocked/unknown hosts are never requested; a page is skipped when
    robots.txt cannot be read (except 404 = no rules) or disallows it; a redirect to a
    blocked host is not saved; two URLs with the same source id are not both saved.
    """
    import httpx

    out_dir = Path(out_dir)
    hand_only = {h.lower() for h in sources_cfg.get("hand_saved_only_hosts") or []}
    manifest = {"run_at": _now(), "programmes": {}, "iu_wide": [], "independent": [],
                "failures": [], "reused": [], "changed": [], "baseline_missing": []}
    max_depth = int((sources_cfg.get("layers") or {}).get("max_depth", 2))
    # reset 2026-12-02: one variant page per study model is enough for the overview
    per_model = (sources_cfg.get("layers") or {}).get("variants_per_model")
    robots: dict[str, str | None] = {}
    done: dict[str, str | None] = {}
    ids: dict[str, str] = {}

    def fail(url: str, reason: str) -> None:
        manifest["failures"].append({"url": url, "reason": reason})
        done[url] = None

    with httpx.Client(headers={"User-Agent": user_agent}, follow_redirects=False,
                      timeout=30, transport=transport) as client:

        def get_once(url: str):
            """One GET, read up to MAX_BYTES (a larger answer is refused, never kept)."""
            with client.stream("GET", url) as r:
                body = bytearray()
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise _Refused(f"answer larger than {MAX_BYTES} bytes")
                return httpx.Response(r.status_code, headers=r.headers, content=bytes(body),
                                      request=r.request)

        def get(url: str):
            """GET with retries on 429/503 (busy servers), never on other statuses."""
            for attempt in range(retries + 1):
                r = get_once(url)
                if r.status_code not in RETRY_STATUSES or attempt == retries:
                    return r
                time.sleep(backoff_seconds * 2 ** attempt)
            return r

        def robots_txt(host: str) -> str | None:
            if host not in robots:
                robots[host] = None          # fail closed unless an answer comes
                for attempt in range(retries + 1):   # network errors are retried too
                    try:
                        r = get(host + "/robots.txt")
                    except _Refused:
                        break                        # e.g. a huge robots.txt: fail closed
                    except httpx.HTTPError:
                        if attempt < retries:
                            time.sleep(backoff_seconds * 2 ** attempt)
                        continue
                    robots[host] = r.text if r.status_code == 200 else (
                        "" if r.status_code == 404 else None)
                    break
            return robots[host]

        def refused(url: str, tier) -> str | None:
            """Why this address may not be requested (checked for the page AND every
            redirect hop, before any request to it); None = allowed."""
            p = urlsplit(url)
            if p.scheme not in ("http", "https"):
                return f"only http(s) is fetched, not {p.scheme or 'no scheme'!r}"
            if _private_address(p.hostname or ""):
                return "private or local address: never requested"
            t = tier_for(url, sources_cfg)
            if t == "blocked":
                return "host not allowed in config/sources.yaml"
            if tier is not None and t != tier:
                return f"different tier ({t} instead of {tier})"
            if urlsplit(url).netloc.lower() in hand_only:
                return ("hand-saved only: the pipeline never requests this host; "
                        "the user saves the page (import-source)")
            rules = robots_txt(f"{p.scheme}://{p.netloc}")
            if rules is None:
                return "robots.txt could not be read"
            if not robots_allows(rules, url, user_agent):
                return "robots.txt disallows"
            return None

        def fetch_httpx(url: str, tier):
            """(final_url, response) following at most MAX_HOPS redirects, each hop checked."""
            cur = url
            for _hop in range(MAX_HOPS + 1):
                r = get(cur)
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    nxt = urljoin(cur, r.headers["location"])
                    why = refused(nxt, tier)
                    if why:
                        raise _Refused(f"redirected to {nxt}: {why}")
                    cur = nxt
                    continue
                return cur, r
            raise _Refused(f"more than {MAX_HOPS} redirects")

        def snap(url: str, extra: dict) -> str | None:
            if url in done:
                return done[url]
            if urlsplit(url).scheme == (sources_cfg.get("brief_sources") or {}).get("scheme", "brief"):
                fail(url, "brief sources are written by pipeline/brief_source.py, never fetched")
                done[url] = None
                return None
            tier = tier_for(url, sources_cfg)
            sid = source_id(url)
            saved = out_dir / sid

            def reusable() -> bool:
                """Intact, saved for this very URL, and the host is still allowed to be
                fetched by the pipeline (no network needed for this check)."""
                if tier == "blocked" or urlsplit(url).netloc.lower() in hand_only:
                    return False
                if not saved.is_dir() or verify_snapshot(saved):
                    return False
                try:
                    meta = json.loads((saved / "meta.json").read_text(encoding="utf-8"))
                except ValueError:
                    return False
                return _clean(meta.get("url", "")) == _clean(url)

            if reuse and reusable():
                ids[sid] = url
                done[url] = sid
                manifest["reused"].append(sid)
                return sid
            old_hash = None
            if (saved / "meta.json").exists():
                try:
                    old_hash = json.loads((saved / "meta.json").read_text(encoding="utf-8")).get("hash")
                except ValueError:
                    old_hash = None
            if tier != "blocked" and sid in ids and ids[sid] != url:
                return fail(url, f"source id {sid} already used by {ids[sid]}")
            why = refused(url, None)
            if why:
                return fail(url, why)
            time.sleep(pause_seconds)
            render = extra.pop("render", False)
            host = urlsplit(url).netloc.lower()
            pdf = None
            if render:
                if renderer is None:
                    return fail(url, "needs a browser renderer (pip install playwright)")

                def allow_host(h: str) -> bool:
                    return same_site(host, h) and h.lower() not in hand_only

                for attempt in range(retries + 1):
                    try:
                        out = renderer(url, user_agent, allow_host)
                    except Exception as e:  # noqa: BLE001 - browser errors are many kinds
                        return fail(url, f"browser error: {e}")
                    final, html, status = (*out, 200) if len(out) == 2 else out
                    if status not in RETRY_STATUSES or attempt == retries:
                        break
                    time.sleep(backoff_seconds * 2 ** attempt)
                if status != 200:
                    return fail(url, f"HTTP {status}")
                if urlsplit(final).netloc.lower() != host:
                    return fail(url, f"redirected to {final} (different host)")
                info = {**extra, "fetch_method": "browser"}
            else:
                try:
                    final, r = fetch_httpx(url, tier)
                except _Refused as e:
                    return fail(url, str(e))
                except httpx.HTTPError as e:
                    return fail(url, f"network error: {e}")
                if r.status_code != 200:
                    return fail(url, f"HTTP {r.status_code}")
                info = {**extra, "http_status": r.status_code, "fetch_method": "httpx"}
                pdf = None
                if "pdf" in r.headers.get("content-type", "").lower() or \
                        r.content[:5] == b"%PDF-":
                    try:
                        html, pdf = pdf_to_html(r.content), r.content
                    except Exception as e:  # noqa: BLE001 - broken PDFs fail in many ways
                        return fail(url, f"PDF could not be read: {e}")
                    if "<p>" not in html:            # scanned PDF: no text layer, no proof
                        return fail(url, "PDF has no text layer (scanned?); save its text by hand")
                    info["content_type"] = "application/pdf"
                    info["pdf_hash"] = "sha256:" + hashlib.sha256(pdf).hexdigest()
                else:
                    html = r.text
            if quality and pdf is None:
                # E5 (the user approved "All core evals" 2026-12-04): a cookie wall, error
                # page, too-short page or page without main content does not count. Once more
                # with the browser; still bad -> not saved, the earlier snapshot stays.
                from pipeline.snapshot_quality import describe, quality_problems
                exempt = {h.lower() for h in quality.get("exempt_hosts") or []}
                bad = [] if host in exempt else quality_problems(html, quality)
                if bad and not render and renderer is not None:
                    def same_host(h: str) -> bool:
                        return same_site(host, h) and h.lower() not in hand_only
                    try:
                        out = renderer(url, user_agent, same_host)
                        r_final, r_html, r_status = (*out, 200) if len(out) == 2 else out
                    except Exception as e:  # noqa: BLE001 - browser errors are many kinds
                        r_status, r_final, r_html = None, url, ""
                        info["quality_browser_error"] = str(e)
                    if r_status == 200 and urlsplit(r_final).netloc.lower() == host:
                        first = [p["check"] for p in bad]
                        bad = quality_problems(r_html, quality)   # judge the browser's page
                        if not bad:
                            final, html = r_final, r_html
                            info = {**extra, "fetch_method": "browser",
                                    "quality_refetch": first}
                if bad:
                    return fail(url, "snapshot quality: " + describe(bad) +
                                (" (also with the browser)" if renderer is not None and not render
                                 else ""))
            if _clean(final) != _clean(url):
                info["redirected_to"] = final
            old_text = None
            if old_hash and old_hash != _hash(html) and (saved / "text.txt").exists():
                old_text = (saved / "text.txt").read_text(encoding="utf-8")
            d = write_snapshot(out_dir, url, html, _now(), tier, info)
            if old_text is not None:
                # E9: the text before the change, so refresh can tell cosmetic from real changes
                (d / "previous_text.txt").write_text(old_text, encoding="utf-8")
            if not render and pdf is not None:
                (d / "source.pdf").write_bytes(pdf)          # the original, kept as proof
            if old_hash and old_hash != _hash(html):
                manifest["changed"].append(d.name)
            ids[sid] = url
            done[url] = d.name
            return d.name

        for prog in programmes:
            if only and prog["slug"] != only:
                continue
            slug, hub = prog["slug"], prog.get("hub_url") or ""
            search = None
            if not hub:
                # no hub_url (the user 2026-12-04: a new programme needs no page of ours): find
                # IU's own page in iu.de's navigation by name and degree level; never a guess
                from pipeline.hub_finder import find_hub
                for nav in sources_cfg.get("navigation_pages") or []:   # read first; once per run
                    before = len(manifest["failures"])
                    snap(nav, {"role": "navigation"})
                    # a navigation page that fails is no source failure: the search falls back
                    # to other saved iu.de pages, and a brief-only programme needs none
                    manifest.setdefault("navigation_failures", []).extend(
                        manifest["failures"][before:])
                    del manifest["failures"][before:]
                search = find_hub(prog, out_dir)
                hub = search["url"] or ""
            if not hub:                      # brief-only programme: no iu.de page to fetch
                manifest["programmes"][slug] = {"hub": None, "models": {}, "dropped_links": {},
                                                **({"hub_search": search} if search else {})}
                continue
            hub_id = snap(hub, {"programme": slug, "role": "hub",
                                **({"found_by": "navigation"} if search else {})})
            entry = {"hub": hub_id, "models": {}, "dropped_links": {},
                     **({"hub_search": search} if search else {})}
            if hub_id and max_depth >= 2:
                html = (out_dir / hub_id / "snapshot.html").read_text(encoding="utf-8")
                kept, dropped = discover_model_urls(hub, html)
                for reason in sorted({r for _, r in dropped}):
                    entry["dropped_links"][reason] = sum(1 for _, r in dropped if r == reason)
                for url in kept:
                    model = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
                    entry["models"][model] = snap(url, {"programme": slug, "role": "model",
                                                        "model": model})
                    if entry["models"][model] and max_depth >= 3:   # variant layer, same rules
                        mhtml = (out_dir / entry["models"][model] / "snapshot.html").read_text(
                            encoding="utf-8")
                        vkept, _vdropped = discover_model_urls(url, mhtml)
                        for vurl in vkept[:per_model] if per_model else vkept:
                            variant = urlsplit(vurl).path.rstrip("/").rsplit("/", 1)[-1]
                            entry.setdefault("variants", {}).setdefault(model, {})[variant] = \
                                snap(vurl, {"programme": slug, "role": "variant",
                                            "model": model, "variant": variant})
            for tpl in sources_cfg.get("baseline_pages") or []:    # SEA pages: baseline only
                burl = tpl["url_template"].replace("{slug}", slug)
                before = len(manifest["failures"])
                # baseline_for, not programme: readers that look for the programme's own pages
                # (refresh, keywords) must never see SEA text
                if not snap(burl, {"baseline_for": slug, "role": "baseline"}):
                    new = manifest["failures"][before:]
                    missing = [f for f in new if f["reason"] == "HTTP 404"]   # only "not there"
                    manifest["failures"][before:] = [f for f in new if f not in missing]
                    manifest["baseline_missing"] += missing
            manifest["programmes"][slug] = entry

        # IU-wide pages hold the rules for every programme (no NC, trial month, start, admission
        # without Abitur): fetched for a single programme too, so a programme without its own
        # page still gets them (the user 2026-12-04)
        for page in iu_wide:
            sid = snap(page["url"], {"role": "iu_wide", "question": page.get("question")})
            manifest["iu_wide"].append({"url": page["url"], "id": sid})

        for page in independent or []:
            prog = page.get("programme")
            if only and prog not in (None, only):
                continue
            t = tier_for(page["url"], sources_cfg)
            if t == "questions" and page.get("role") != "questions":
                fail(page["url"], "question-only host: fetched only as a question page")
                sid = None
            elif t != 2 and not (t == "questions" and page.get("role") == "questions"):
                fail(page["url"], "host not allowed in config/sources.yaml" if t == "blocked"
                     else "independent pages must be on a tier-2 host (config/sources.yaml)")
                sid = None
            else:
                extra = {"role": page.get("role", "independent"), "for_programme": prog,
                         "render": bool(page.get("render"))}
                for k in ("rule", "term", "job", "job_id", "added_by"):   # who/which rule found it
                    if page.get(k):
                        extra[k] = page[k]
                sid = snap(page["url"], extra)
            manifest["independent"].append({"url": page["url"], "id": sid})

    out_dir.mkdir(parents=True, exist_ok=True)
    name = manifest_name or ("manifest.json" if not only else f"manifest_{only}.json")
    (out_dir / name).write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                encoding="utf-8")
    return manifest


# ---------- a page address the user gave (the user 2026-12-07: "link should be enough") ----------

def fetch_source(url: str, sources_cfg: dict, out_dir: Path, programme: str | None = None,
                 **kw) -> tuple[str | None, str | None]:
    """Fetch one official page the user named, with exactly the pipeline's rules (fetch_all:
    tier 2 only, hand-saved-only hosts never requested, robots.txt, every redirect hop
    re-checked, private addresses refused, snapshot quality). (source_id, None) when saved,
    (None, why) when not: then the user saves the page by hand (import_source)."""
    m = fetch_all([], [], sources_cfg, out_dir, manifest_name="manifest_user_link.json",
                  independent=[{"url": url, "programme": programme, "added_by": "user"}], **kw)
    sid = (m["independent"] or [{}])[0].get("id")
    if sid:
        return sid, None
    return None, next((f["reason"] for f in m["failures"] if f["url"] == url), "not fetched")


# ---------- hand-saved official pages (Stefan, 2026-12-02) ----------

def import_source(url: str, html_path, sources_cfg: dict, out_dir: Path,
                  programme: str | None = None, saved_at: str | None = None) -> Path:
    """Store an official page the user saved by hand (robots.txt is for robots, not people).
    No network. Only independent (tier-2) hosts; IU's own pages are never independent.
    Labelled saved_by=user, fetch_method=hand-saved, with the original url, date and hash."""
    tier = tier_for(url, sources_cfg)
    if tier == 1:
        raise ValueError(f"{url}: IU's own page cannot be an independent source")
    if tier != 2:
        raise ValueError(f"{url}: host is not an allowed independent source in config/sources.yaml")
    html = Path(html_path).read_text(encoding="utf-8", errors="replace") \
        if Path(html_path).exists() else ""
    if not html.strip():
        raise ValueError(f"{html_path}: file is empty or missing")
    return write_snapshot(out_dir, url, html, saved_at or _now(), tier,
                          {"role": "independent", "for_programme": programme,
                           "fetch_method": "hand-saved", "saved_by": "user",
                           "saved_file": Path(html_path).name})


def import_hand_saved(pages: list[dict], sources_cfg: dict, out_dir: Path, root: Path) -> dict:
    """Import every hand-saved page whose file exists; list the missing ones as waiting and the
    broken ones as errors (never stops the run). An unchanged file keeps its first save date."""
    out = {"imported": [], "waiting": [], "errors": []}
    for page in pages or []:
        f = Path(root) / page["file"]
        if not f.exists():
            out["waiting"].append({"url": page["url"], "file": page["file"],
                                   "fields": page.get("fields") or []})
            continue
        saved_at = None
        meta_path = Path(out_dir) / source_id(page["url"]) / "meta.json"
        if meta_path.exists():
            old = json.loads(meta_path.read_text(encoding="utf-8"))
            text = f.read_text(encoding="utf-8", errors="replace")
            if old.get("hash") == _hash(text):
                saved_at = old.get("fetched_at")          # same file: same save date
        try:
            d = import_source(page["url"], f, sources_cfg, out_dir, page.get("programme"),
                              saved_at=saved_at)
            out["imported"].append(d.name)
        except ValueError as e:
            out["errors"].append({"url": page["url"], "file": page["file"], "error": str(e)})
    return out
