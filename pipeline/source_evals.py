"""Source evals: a new source host is approved by a fixed list of evals, not by the user
(the user 2026-12-04: "I dont want to approve much, build in a list of evals that approve it").
Plan: docs/superpowers/plans/2026-12-04-source-evals.md. Words: config/source_evals.yaml.

All six must pass, else the host is not used (the failing evals are listed):
  publisher        the Impressum names the publisher, a postal address and a legal form
  kind             a public body, a state university or a registered association (e.V.) in a
                   study field; never commercial, rating, forum, blog, news, lead-gen or a
                   private university (a reject marker beats a public word)
  trust_chain      a page on an already approved independent host (tier 2) links or names it
  no_user_content  the page used has no comment/forum parts and no ad or affiliate markers
  technical        https, robots.txt allows us, the page came cleanly through fetch_all
  fit              the page states what we need: the quote word for word (and, for a field,
                   only an outside-world field; IU's own offer is proved only by iu.de)
Approved -> tier 2 with publisher, proving only what its fit eval showed. Forums (question-only
hosts) are never approved, whatever the evals say, and the user cannot overrule that.

Entry points: run_host_evals (fetch + evaluate), record (approvals file + decision log, who
pipeline), sources_config / with_approved_hosts (the sources config every step reads),
results (the list the Workbench shows), overrule (the user's call), refresh (re-run when an
Impressum changes).
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "config" / "source_evals.yaml"
APPROVALS_PATH = ROOT / "data" / "sources" / "host_evals.json"   # the user 2026-12-04: tracked
EVAL_DIR = ROOT / "data" / "source_evals"          # snapshots made for evals: never fact sources
LOG_SLUG = "_sources"                       # decision log data/decisions/_sources.jsonl
KNOWN_EVALS = ("publisher", "kind", "trust_chain", "no_user_content", "technical", "fit")


@lru_cache(maxsize=1)
def load_eval_rules() -> dict:
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


def eval_ids(rules: dict | None = None) -> list[str]:
    """The evals that run, in order, from config (each {id, description})."""
    r = rules or load_eval_rules()
    ids = [e["id"] if isinstance(e, dict) else e for e in r.get("evals") or []]
    bad = [i for i in ids if i not in KNOWN_EVALS]
    if bad:
        raise ValueError(f"config/source_evals.yaml: unknown evals {bad}; known: {KNOWN_EVALS}")
    return ids


def descriptions(rules: dict | None = None) -> dict:
    r = rules or load_eval_rules()
    return {e["id"]: e.get("description", "") for e in r.get("evals") or [] if isinstance(e, dict)}


def _host(url: str) -> str:
    """The host, normalised: no user info, no port, no trailing dot, lower case."""
    try:
        h = urlsplit(url or "").hostname or ""
    except ValueError:
        return ""
    return h.rstrip(".").lower()


def _bare(host: str) -> str:
    return host.removeprefix("www.")


def _rx(words) -> re.Pattern:
    if isinstance(words, str):
        words = [words]
    return re.compile("|".join(f"(?:{w})" for w in words))


def _soup(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    return soup


def _lines(html: str) -> list[str]:
    """Visible lines of the page's main part (header, nav and footer left out)."""
    soup = _soup(html)
    for tag in soup(["header", "nav", "footer"]):
        tag.decompose()
    root = soup.find("main") or soup.body or soup
    return [ln for ln in (re.sub(r"\s+", " ", x).strip()
                          for x in root.get_text("\n").splitlines()) if ln]


def _question_only(host: str, sources_cfg: dict, rules: dict | None = None) -> bool:
    """Never approvable: listed in one of config never_approve_lists (forums, SEA pages)."""
    lists = (rules or load_eval_rules()).get("never_approve_lists") or ["question_only_hosts"]
    host = _bare(host.rstrip(".").lower())       # www. or not, a forum stays a forum
    return any(host in {_bare(str(h).rstrip(".").lower()) for h in sources_cfg.get(k) or []}
               for k in lists)


def impressum_hash(html: str | None) -> str | None:
    """Hash of the Impressum's visible text: a new design alone is no change."""
    if not html:
        return None
    return hashlib.sha256("\n".join(_lines(html)).encode("utf-8")).hexdigest()[:16]


def find_impressum_link(page_url: str, html: str, rules: dict | None = None) -> str | None:
    """The page's own Impressum link (same host), else None."""
    r = (rules or load_eval_rules())["impressum"]
    words = {w.casefold() for w in r["link_words"]}
    for a in BeautifulSoup(html or "", "html.parser").find_all("a", href=True):
        url = urljoin(page_url, a["href"]).split("#")[0]
        if a.get_text(" ", strip=True).casefold() in words and _host(url) == _host(page_url):
            return url
    return None


# ---------------- the six evals ----------------

def publisher_of(impressum_html: str | None, rules: dict | None = None) -> dict:
    """{publisher, address, legal_form, block}: the first line naming an organisation, and the
    lines after it up to credits for designers/hosts/photos."""
    r = (rules or load_eval_rules())["publisher"]
    org, stop = _rx(r["organisation"]), _rx(r["block_stop"])
    lines = _lines(impressum_html or "")
    # the Impressum's own part, before credits/liability/privacy (their GmbH is not the operator)
    main = []
    for ln in lines:
        if stop.search(ln):
            break
        main.append(ln)
    # start after an anchor ("Angaben gemäß § 5 TMG", "Herausgeber", ...) when there is one
    anchor = _rx(r.get("anchors") or [])
    first = next((i + 1 for i, ln in enumerate(lines) if r.get("anchors") and anchor.search(ln)
                  and len(ln) <= 60), 0)
    start = next((i for i, ln in enumerate(lines) if i >= first and org.search(ln)
                  and len(ln) <= 160), None)
    if start is None and first:
        start = first if first < len(lines) and len(lines[first]) <= 160 else None
    if start is None:
        return {"publisher": None, "address": None, "legal_form": None, "block": [],
                "main": main}
    block = [lines[start]]
    for ln in lines[start + 1:start + int(r["block_lines"])]:
        if stop.search(ln):
            break
        block.append(ln)
    text = "\n".join(block)
    addr = re.search(r["address"], text)
    form = _rx(r["legal_forms"]).search(text)
    name = re.sub(r"^(Herausgeber|Anbieter|Betreiber)\s*:\s*", "", lines[start]).strip()
    return {"publisher": name, "address": addr.group(0) if addr else None,
            "legal_form": form.group(0) if form else None, "block": block, "main": main}


def _eval_publisher(imp: dict | None, pub: dict, r: dict) -> dict:
    if not imp or not imp.get("html"):
        return {"passed": False, "evidence": {"why": "no Impressum page found or fetched",
                                              "impressum_url": (imp or {}).get("url")}}
    missing = [k for k in r["publisher"].get("required") or ["publisher"] if not pub.get(k)]
    ev = {k: pub[k] for k in ("publisher", "address", "legal_form")}
    ev["impressum_url"] = imp["url"]
    if missing:
        ev["why"] = "the Impressum does not name: " + ", ".join(missing)
    return {"passed": not missing, "evidence": ev}


def _eval_kind(host: str, page_html: str, pub: dict, sources_cfg: dict, r: dict) -> dict:
    if _question_only(host, sources_cfg, r):
        return {"passed": False, "evidence": {
            "rejected_as": ["forum"],
            "why": "question-only host (a forum) or SEA page: never a fact source, whatever "
                   "the evals say"}}
    soup = BeautifulSoup(page_html or "", "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    meta = soup.find("meta", attrs={"name": "description"})
    desc = (meta.get("content") or "") if meta else ""
    text = "\n".join(pub["block"])                 # what the host is: its Impressum says it
    seen = "\n".join([*pub["block"], *(pub.get("main") or []), title, desc])
    k = r["kind"]
    hits = {name: m.group(0) for name, rx in k["reject"].items()
            if (m := re.search(rx, seen))}
    if hits:
        return {"passed": False, "evidence": {"rejected_as": sorted(hits), "matched": hits}}
    if m := _rx(k["public"]).search(text):
        return {"passed": True, "evidence": {"kind": "public body", "matched": m.group(0)}}
    if m := _rx(k["association"]).search(text):
        f = _rx(k["association_field"]).search(text)
        if f:
            return {"passed": True, "evidence": {"kind": "registered association in the field",
                                                 "matched": [m.group(0), f.group(0)]}}
        return {"passed": False, "evidence": {
            "why": "a registered association, but not a professional or academic one in a "
                   "study field", "matched": m.group(0)}}
    return {"passed": False, "evidence": {
        "why": "neither a public body, a state university nor a registered association"}}


def _eval_trust(host: str, referrers: list[dict], sources_cfg: dict, r: dict) -> dict:
    from pipeline.fetch import tier_for
    c = r.get("trust_chain") or {}
    tiers, ways = set(c.get("vouching_tiers") or [2]), set(c.get("ways") or ["links", "names"])
    checked = []
    for ref in referrers or []:
        tier = tier_for(ref.get("url", ""), sources_cfg)
        checked.append({"url": ref.get("url"), "tier": tier})
        if tier not in tiers or _host(ref.get("url", "")) == host:
            continue                    # only the vouching tiers (config); IU does not
        soup = BeautifulSoup(ref.get("html") or "", "html.parser")
        if "links" in ways and any(_bare(_host(urljoin(ref["url"], a["href"]))) == _bare(host)
               for a in soup.find_all("a", href=True)):
            return {"passed": True, "evidence": {"referrer": ref["url"], "how": "links to it"}}
        if "names" in ways and re.search(rf"(?<![\w.-])(?:www\.)?{re.escape(_bare(host))}(?!\.?[\w-])",
                     soup.get_text(" ").casefold()):
            return {"passed": True, "evidence": {"referrer": ref["url"], "how": "names it"}}
    return {"passed": False, "evidence": {
        "why": f"no page on a trusted host (tier {sorted(tiers)}) links or names it",
        "checked": checked}}


def _eval_clean(page_html: str, r: dict) -> dict:
    c = r["no_user_content"]
    found = {}
    for name in ("user_content", "ads"):
        for rx in c[name]:
            if m := re.search(rx, page_html or "", re.IGNORECASE):
                found[name] = m.group(0)[:80]
                break
    if found:
        return {"passed": False, "evidence": {"found": found}}
    return {"passed": True, "evidence": {"checked": "no comment, forum, ad or affiliate markers"}}


def _eval_technical(page: dict, r: dict) -> dict:
    c = r.get("technical") or {}
    https = urlsplit(page.get("url", "")).scheme == "https" or not c.get("require_https", True)
    ok = (bool(page.get("ok")) and bool(page.get("html"))) or not c.get("require_fetched", True)
    ev = {"https": https, "fetched": ok}
    if not ok:
        ev["why"] = page.get("reason") or "the page did not come through fetch_all"
    elif not https:
        ev["why"] = "not https"
    return {"passed": https and ok, "evidence": ev}


def _eval_fit(page: dict, need: dict, r: dict) -> dict:
    from pipeline.facts import _match_norm, load_fields
    from pipeline.fetch import extract_text
    kind, key, quote = need.get("kind"), need.get("key"), (need.get("quote") or "").strip()
    ev = {"need": f"{kind}:{key}", "quote": quote}
    if kind == "field":
        field = next((f for f in load_fields() if f["key"] == key), None)
        allowed = (r.get("fit") or {}).get("field_authorities") or ["external"]
        if field is None or field.get("authority", "iu") not in allowed:
            return {"passed": False, "evidence": {
                **ev, "why": f"'{key}' is not an outside-world field: only IU's own pages "
                             "prove IU's own offer"}}
        words = ((r.get("fit") or {}).get("field_words") or {}).get(key)
        if not words:
            return {"passed": False, "evidence": {
                **ev, "why": f"no fit words for '{key}' in config/source_evals.yaml"}}
        if not re.search(words, quote, re.IGNORECASE):
            return {"passed": False, "evidence": {
                **ev, "why": f"the quote is not about '{key}' (none of: {words})"}}
    elif kind == "term":
        if not key or ((r.get("fit") or {}).get("term_must_be_in_quote", True)
                       and key.casefold() not in quote.casefold()):
            return {"passed": False, "evidence": {**ev, "why": "the quote does not name the term"}}
    else:
        return {"passed": False, "evidence": {**ev, "why": "need must be a field or a term"}}
    if not quote:
        return {"passed": False, "evidence": {**ev, "why": "no quote found on the page"}}
    text = _match_norm(extract_text(page.get("html") or "").split("=== FAQ")[0])
    if not re.search(rf"(?<!\w){re.escape(_match_norm(quote))}(?!\w)", text):
        return {"passed": False, "evidence": {**ev, "why": "the quote is not on the page word "
                                                           "for word"}}
    return {"passed": True, "evidence": {**ev, "url": page.get("url")}}


def evaluate_host(page: dict, impressum: dict | None, need: dict, referrers: list[dict],
                  sources_cfg: dict, rules: dict | None = None) -> dict:
    """All six evals for the host of page["url"]. No network.

    page {url, html, ok, reason}: the page that would be used (ok = came through fetch_all);
    impressum {url, html} or None; need {kind: field|term, key, quote}; referrers [{url, html}]
    (pages that may vouch for it); sources_cfg: the config BEFORE this approval."""
    r = rules or load_eval_rules()
    host = _host(page.get("url", ""))
    pub = publisher_of((impressum or {}).get("html"), r)
    run = {"publisher": lambda: _eval_publisher(impressum, pub, r),
           "kind": lambda: _eval_kind(host, page.get("html") or "", pub, sources_cfg, r),
           "trust_chain": lambda: _eval_trust(host, referrers, sources_cfg, r),
           "no_user_content": lambda: _eval_clean(page.get("html") or "", r),
           "technical": lambda: _eval_technical(page, r),
           "fit": lambda: _eval_fit(page, need, r)}
    about = descriptions(r)
    evals = [{"eval": n, "description": about.get(n, ""), **run[n]()} for n in eval_ids(r)]
    failed = [e["eval"] for e in evals if not e["passed"]]
    never = _question_only(host, sources_cfg, r)
    approved = bool(evals) and not failed and not never
    tier = int((r.get("approval") or {}).get("tier", 2))
    return {"host": host, "page_url": page.get("url"), "need": need, "approved": approved,
            "tier": tier if approved else None, "publisher": pub["publisher"],
            "legal_form": pub["legal_form"], "evals": evals, "failed": failed,
            "question_only": never,
            "impressum_url": (impressum or {}).get("url"),
            "impressum_hash": impressum_hash((impressum or {}).get("html")),
            "referrers": [x.get("url") for x in referrers or []]}


# ---------------- fetch through fetch_all, then evaluate ----------------

def run_host_evals(page_url: str, need: dict, referrers: list[dict], sources_cfg: dict,
                   out_dir: Path, *, transport=None, find_quote=None, rules: dict | None = None,
                   **fetch_kw) -> dict:
    """Fetch the page and its Impressum through fetch_all (the host is allowed for this call
    only; snapshots go to out_dir, never data/sources), then evaluate_host. A question-only
    host is never fetched. find_quote(text) -> quote fills need["quote"] when it is empty."""
    from pipeline.fetch import extract_text, fetch_all
    r = rules or load_eval_rules()
    host = _host(page_url)
    if _question_only(host, sources_cfg, r):
        return evaluate_host({"url": page_url, "html": "", "ok": False,
                              "reason": "question-only host: not fetched for source evals"},
                             None, need, referrers, sources_cfg, r)
    cfg = _candidate_cfg(sources_cfg, host)
    out_dir = Path(out_dir) / re.sub(r"[^a-z0-9.-]+", "-", host)

    def get(url: str) -> tuple[str | None, str]:
        m = fetch_all([], [], cfg, out_dir, independent=[{"url": url, "role": "source_eval"}],
                      transport=transport, manifest_name="manifest_eval.json", **fetch_kw)
        sid = (m.get("independent") or [{}])[0].get("id")
        if sid:
            meta = json.loads((out_dir / sid / "meta.json").read_text(encoding="utf-8"))
            moved = meta.get("redirected_to")
            if moved and _host(moved) != _host(url):
                return None, f"redirected to another host ({_host(moved)})"
            return (out_dir / sid / "snapshot.html").read_text(encoding="utf-8"), ""
        return None, "; ".join(f["reason"] for f in m.get("failures") or []) or "not fetched"

    html, why = get(page_url)
    page = {"url": page_url, "html": html or "", "ok": html is not None, "reason": why}
    impressum = None
    base = f"{urlsplit(page_url).scheme}://{urlsplit(page_url).netloc}"
    tries = [find_impressum_link(page_url, html or "", r)] + [base + p for p in r["impressum"]["paths"]]
    for url in dict.fromkeys(u for u in tries if u):
        got, _ = get(url)
        if got:
            impressum = {"url": url, "html": got}
            break
    if not (need.get("quote") or "").strip() and find_quote and html:
        need = {**need, "quote": find_quote(extract_text(html)) or ""}
    return evaluate_host(page, impressum, need, referrers, sources_cfg, r)


def _candidate_cfg(sources_cfg: dict, host: str) -> dict:
    cfg = copy.deepcopy(sources_cfg)
    tier2 = cfg.setdefault("tiers", {}).setdefault(2, {})
    tier2["domains"] = [*(tier2.get("domains") or []), host]
    return cfg


def fetch_referrers(refs: list, sources_cfg: dict, out_dir: Path, *, transport=None,
                    **fetch_kw) -> list[dict]:
    """[{url, html}] for referrer pages given as URLs (or already as {url, html}). Only
    approved tier-2 pages are requested (fetch_all applies the allowlist and robots.txt)."""
    from pipeline.fetch import fetch_all, tier_for
    out, urls = [], []
    for ref in refs or []:
        if isinstance(ref, dict):
            out.append(ref)
        elif tier_for(ref, sources_cfg) == 2:
            urls.append(ref)
    if urls:
        d = Path(out_dir) / "_referrers"
        m = fetch_all([], [], sources_cfg, d, independent=[
            {"url": u, "role": "source_eval_referrer"} for u in urls], transport=transport,
            manifest_name="manifest_eval.json", **fetch_kw)
        for e in m.get("independent") or []:
            if e.get("id"):
                out.append({"url": e["url"], "html": (d / e["id"] / "snapshot.html").read_text(
                    encoding="utf-8")})
    return out


def evaluate_new_host(page_url: str, need: dict, referrers: list, *, sources_cfg: dict | None = None,
                      out_dir: Path | None = None, path: Path | None = None,
                      decisions_dir: Path | None = None, transport=None, find_quote=None,
                      at: str | None = None, **fetch_kw) -> dict:
    """THE entry point wherever a new host comes up (term research, discover, facts research):
    fetch, run the six evals, record the result. Returns the approvals entry (status approved
    or rejected, failed evals, publisher). referrers: URLs or {url, html} of pages that link or
    name the host."""
    cfg = sources_cfg if sources_cfg is not None else sources_config()
    out = Path(out_dir or EVAL_DIR)
    refs = fetch_referrers(referrers, cfg, out, transport=transport, **fetch_kw)
    res = run_host_evals(page_url, need, refs, cfg, out, transport=transport,
                         find_quote=find_quote, **fetch_kw)
    return record(res, path, decisions_dir, at=at)


def refresh_all(path: Path | None = None, decisions_dir: Path | None = None, *,
                sources_cfg: dict | None = None, out_dir: Path | None = None, transport=None,
                **fetch_kw) -> list[str]:
    """refresh() with real fetches: each host's Impressum through fetch_all; a changed one
    re-runs every eval with the stored page, need and referrers."""
    from pipeline.fetch import fetch_all
    cfg = sources_config() if sources_cfg is None else sources_cfg
    out = Path(out_dir or EVAL_DIR)

    def fetch_impressum(url: str) -> str | None:
        host = _host(url)
        if _question_only(host, cfg):
            return None
        d = out / re.sub(r"[^a-z0-9.-]+", "-", host)
        m = fetch_all([], [], _candidate_cfg(cfg, host), d, independent=[
            {"url": url, "role": "source_eval"}], transport=transport,
            manifest_name="manifest_eval.json", **fetch_kw)
        sid = (m.get("independent") or [{}])[0].get("id")
        return (d / sid / "snapshot.html").read_text(encoding="utf-8") if sid else None

    def rerun(entry: dict) -> dict:
        refs = fetch_referrers(entry.get("referrers") or [], cfg, out, transport=transport,
                               **fetch_kw)
        return run_host_evals(entry["page_url"], entry.get("need") or {}, refs, cfg, out,
                              transport=transport, **fetch_kw)

    return refresh(path, decisions_dir, fetch_impressum=fetch_impressum, rerun=rerun)


# ---------------- approvals file, decision log, merged config ----------------

def load_approvals(path: Path | None = None) -> dict:
    p = Path(path or APPROVALS_PATH)
    if not p.exists():
        return {"hosts": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"hosts": {}}
    hosts = data.get("hosts") if isinstance(data, dict) else None
    if not isinstance(hosts, dict):
        return {"hosts": {}}
    return {**data, "hosts": {h: e for h, e in hosts.items() if isinstance(e, dict)}}


def _save(path: Path, data: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    import os
    tmp = p.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def _effective(entry: dict) -> bool:
    if entry.get("question_only"):
        return False
    o = entry.get("overruled")
    if isinstance(o, dict) and "approve" in o:
        return bool(o["approve"])               # the user's call always wins
    return entry.get("status") == "approved"


def _eval_reason(e: dict) -> str:
    ev = e["evidence"]
    word = "passed" if e["passed"] else "failed"
    detail = ev.get("why") or ev.get("kind") or ev.get("how") or ev.get("publisher") or ""
    return f"source eval {e['eval']} {word}" + (f": {detail}" if detail else "")


def _snippet(e: dict) -> str:
    """One short line of evidence for the list the user reviews."""
    ev = e.get("evidence") or {}
    for k in ("why", "publisher", "kind", "referrer", "matched", "found", "quote", "checked"):
        if ev.get(k):
            v = ev[k]
            return (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))[:160]
    return ""


def record(res: dict, path: Path | None = None, decisions_dir: Path | None = None,
           at: str | None = None) -> dict:
    """Write the result to the approvals file and the decision log (one decision per eval, then
    the approve/reject decision; who = pipeline). An approved host keeps the fields it was
    approved for; a later attempt that fails only "fit" (another need) does not undo that."""
    from pipeline import decisions
    ddir = decisions_dir or decisions.DECISIONS_DIR
    host = res["host"]
    for e in res["evals"]:
        decisions.append_decision(ddir, LOG_SLUG, step="research",
                                  subject=f"source_eval:{host}:{e['eval']}",
                                  action="pass" if e["passed"] else "fail",
                                  reason=_eval_reason(e), evidence=e["evidence"], at=at)
    data = load_approvals(path)
    old = data["hosts"].get(host) or {}
    need = res.get("need") or {}
    keep = old.get("status") == "approved" and res["failed"] == ["fit"]
    approved = res["approved"] or keep
    fields = set(old.get("fields") or []) if approved else set()
    if res["approved"] and need.get("kind") == "field":
        fields.add(need["key"])
    reason = (f"source evals passed: tier {res.get('tier') or 2}, publisher {res['publisher']}" if res["approved"]
              else f"source evals failed: {', '.join(res['failed'])}; kept for its earlier "
                   "approval" if keep else f"source evals failed: {', '.join(res['failed'])}")
    final = decisions.append_decision(
        ddir, LOG_SLUG, step="research", subject=f"source:{host}",
        action="approve" if approved else "reject", reason=reason,
        evidence={"need": need, "failed": res["failed"], "publisher": res["publisher"],
                  "page_url": res["page_url"], "referrers": res.get("referrers")}, at=at)
    if keep:                                    # earlier approval stands: log this try only
        old["last_attempt"] = {"need": need, "failed": res["failed"], "at": final["at"],
                               "evals": [{**e, "snippet": _snippet(e)} for e in res["evals"]]}
        data["hosts"][host] = old
        _save(path or APPROVALS_PATH, data)
        return old
    data["hosts"][host] = {
        "host": host, "status": "approved" if approved else "rejected",
        "decision": {"action": "approve" if approved else "reject", "reason": reason,
                     "who": "pipeline", "id": final["id"], "at": final["at"]},
        "publisher": res["publisher"] or old.get("publisher"),
        "legal_form": res.get("legal_form") or old.get("legal_form"),
        "fields": sorted(fields), "terms": bool(old.get("terms")) or (
            res["approved"] and need.get("kind") == "term"),
        "evals": [{**e, "at": final["at"], "snippet": _snippet(e)} for e in res["evals"]],
        "failed": res["failed"], "page_url": res["page_url"],
        "need": need, "referrers": res.get("referrers") or [],
        "question_only": bool(res.get("question_only")),
        "impressum_url": res.get("impressum_url"), "impressum_hash": res.get("impressum_hash"),
        "decision_id": final["id"], "at": final["at"]}
    if old.get("overruled"):                    # a re-run never erases the user's call
        data["hosts"][host]["overruled"] = old["overruled"]
    _save(path or APPROVALS_PATH, data)
    return data["hosts"][host]


def overrule(host: str, approve: bool, reason: str, path: Path | None = None,
             decisions_dir: Path | None = None, at: str | None = None) -> dict:
    """The user's call on an eval result (who = user, overrules the pipeline's decision).
    A forum (question-only host) cannot be approved."""
    from pipeline import decisions
    data = load_approvals(path)
    entry = data["hosts"].get(host)
    if entry is None:
        raise ValueError(f"{host}: no source eval result to overrule")
    if approve and entry.get("question_only"):
        raise ValueError(f"{host} is a question-only host (a forum): it never proves a fact")
    d = decisions.append_decision(decisions_dir or decisions.DECISIONS_DIR, LOG_SLUG,
                                  step="research", subject=f"source:{host}",
                                  action="approve" if approve else "reject", reason=reason,
                                  evidence={"was": entry.get("status")}, who="user",
                                  overrules=entry.get("decision_id"), at=at)
    entry["overruled"] = {"approve": bool(approve), "reason": reason, "at": d["at"],
                          "decision_id": d["id"]}
    if approve and entry.get("need", {}).get("kind") == "field" \
            and entry["need"]["key"] in _outside_fields():
        entry["fields"] = sorted({*entry.get("fields", []), entry["need"]["key"]})
    _save(path or APPROVALS_PATH, data)
    return entry


def _outside_fields() -> set:
    from pipeline.facts import load_fields
    allowed = (load_eval_rules().get("fit") or {}).get("field_authorities") or ["external"]
    return {f["key"] for f in load_fields() if f.get("authority", "iu") in allowed}


def with_approved_hosts(sources_cfg: dict, approvals: dict | None = None) -> dict:
    """The sources config plus every host the evals approved (and the user did not overrule):
    tier 2, a publisher entry, and only the fields its fit eval showed. Forums never."""
    approvals = load_approvals() if approvals is None else approvals
    cfg = copy.deepcopy(sources_cfg)
    approval = load_eval_rules().get("approval") or {}
    licence, tier = approval.get("licence", "Zitat mit Quellenangabe"), int(approval.get("tier", 2))
    for host, e in sorted((approvals.get("hosts") or {}).items()):
        if not _effective(e) or _question_only(host, cfg):
            continue
        into = cfg.setdefault("tiers", {}).setdefault(tier, {})
        if host not in (into.get("domains") or []):
            into["domains"] = [*(into.get("domains") or []), host]
        pubs = cfg.setdefault("publishers", {})
        if not (pubs.get(host) or {}).get("publisher") and e.get("publisher"):
            pubs[host] = {"publisher": e["publisher"], "licence": licence,
                          "approved_by": "source evals"}
        fields = [f for f in e.get("fields") or [] if f in _outside_fields()]
        if fields:                              # never an IU-own field from outside
            ind = cfg.setdefault("independent_fields", {})
            ind[host] = sorted({*(ind.get(host) or []), *fields})
    return cfg


def _stamp(p: Path):
    try:
        st = p.stat()
        return (str(p), st.st_mtime_ns, st.st_size)
    except OSError:
        return (str(p), None, None)


_CONFIG_CACHE: dict = {}


def sources_config(root: Path | None = None) -> dict:
    """config/sources.yaml with the eval-approved hosts merged in: what every step reads.
    Parsed once per change of either file (code audit 2026-12-05: it was parsed per fact);
    each caller gets its own copy."""
    src = Path(root or ROOT) / "config" / "sources.yaml"
    key = (_stamp(src), _stamp(Path(APPROVALS_PATH)))
    if key not in _CONFIG_CACHE:
        raw = yaml.safe_load(src.read_text(encoding="utf-8")) or {}
        _CONFIG_CACHE.clear()
        _CONFIG_CACHE[key] = with_approved_hosts(raw, load_approvals(APPROVALS_PATH))
    return copy.deepcopy(_CONFIG_CACHE[key])


def results(path: Path | None = None) -> list[dict]:
    """One row per evaluated host, for the Workbench: status after any overrule."""
    rows = []
    for host, e in sorted(load_approvals(path)["hosts"].items()):
        rows.append({"host": host, "status": "approved" if _effective(e) else "rejected",
                     "publisher": e.get("publisher"), "failed": e.get("failed") or [],
                     "evals": e.get("evals") or [], "fields": e.get("fields") or [],
                     "terms": bool(e.get("terms")), "page_url": e.get("page_url"),
                     "need": e.get("need"), "overruled": e.get("overruled"), "at": e.get("at")})
    return rows


def refresh(path: Path | None = None, decisions_dir: Path | None = None, *,
            fetch_impressum=None, rerun=None) -> list[str]:
    """Re-run the evals for every host whose Impressum text changed. fetch_impressum(url) ->
    html|None (None = could not check: result stands); rerun(entry) -> evaluate result.
    Returns the hosts re-evaluated."""
    redone = []
    for host, e in sorted(load_approvals(path)["hosts"].items()):
        url = e.get("impressum_url")
        if not url or fetch_impressum is None or rerun is None:
            continue
        html = fetch_impressum(url)
        if html is not None and impressum_hash(html) == e.get("impressum_hash"):
            continue                    # unchanged; a lost Impressum is re-evaluated too
        record(rerun(e), path, decisions_dir)
        redone.append(host)
    return redone
