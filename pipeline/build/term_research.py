"""Term research during a build (Control 2026-12-04, the user: "Yes").
Plan: docs/superpowers/plans/2026-12-04-term-research.md.

When the judge asks to explain a term the glossary lacks, look for a definition on APPROVED
hosts only (config/sources.yaml tiers 1 and 2):
  1. saved snapshots on approved hosts (data/sources, data/glossary/sources): no request;
  2. the sitemaps in config/build.yaml `term_research.sitemaps`: an approved page whose address
     holds every word of the term is fetched through fetch_all (allowlist, robots.txt,
     redirect checks, hash, date) into data/glossary/sources, never data/sources.
The quote is one sentence of the page text that names the term and defines it; the definition
is that sentence ("Laut <publisher>: " in front for an outside host), so it never says more
than its quote. It is verified with terms.verify_terms, then written to
data/glossary/researched.yaml with source, date and added_by: research.
No definition on an approved host: links on the scanned pages that name the term and point to
a host that isn't approved become approval items ("Approve <host> as a source?"); that host is
never requested. Nothing at all: a gap.
Each term is tried once per build; a failed term is tried again only when the approved saved
sources or this config change (data/glossary/research_log.json). No term names in code.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from bs4 import BeautifulSoup

from pipeline.build import terms as glossary_terms
from pipeline.fetch import tier_for

APPROVED = (1, 2)
MAX_TERM_WORDS = 4
MIN_LEN, MAX_LEN = 40, 300
DEF_VERBS = r"(ist|sind|bezeichnet|bezeichnen|bedeutet|meint|beschreibt|steht für)"
# a price or offer sentence is never a definition (code review 2026-12-04)
NOT_A_DEFINITION = re.compile(r"€|\bEUR\b|\bEuro\b|\bkostet\b|\bmonatlich\b|\bnicht\b|\bkein\w*\b", re.I)
# iu.de proves only IU's own offer (fact-check rule): an iu.de definition counts only when the
# sentence is about IU's usage of the term
IU_SCOPE = re.compile(r"(?<!\w)(IU|IU Internationale Hochschule)(?!\w)")
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def _dirs(root: Path) -> list[Path]:
    return [Path(root) / "data" / "sources", Path(root) / "data" / "glossary" / "sources"]


def key(term: str) -> str:
    return " ".join(str(term or "").lower().split())


def slug_words(term: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", key(term).translate(UMLAUTS)) if len(w) >= 3]


def term_id(term: str) -> str:
    return "_".join(slug_words(term)) or "term"


# ---------- reading pages ----------

def _sentences(text: str) -> list[str]:
    out = []
    for line in str(text or "").splitlines():
        out += [s.strip() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()]
    return out


def find_definition(text: str, names: list[str], programme_name: str = "") -> str | None:
    """One sentence of `text`, word for word, that names a term and defines it; None if none."""
    best = None
    prog = key(programme_name)
    for s in _sentences(text):
        if not MIN_LEN <= len(s) <= MAX_LEN or not s.endswith((".", "!")):
            continue
        if prog and prog in key(s):             # a glossary entry never names a programme
            continue
        if NOT_A_DEFINITION.search(s):
            continue
        for name in names:
            n = re.escape(name)
            # the verb right after the term (an optional bracket, at most 2 words between)
            if (re.search(rf"(?<!\w){n}(?!\w)\s*(?:\([^)]{{0,60}}\)\s*)?(?:\S+\s+){{0,2}}?{DEF_VERBS}\b", s, re.I)
                    or re.search(rf"\bunter\s+(?:\w+\s+){{0,2}}[„\"]?{n}[“\"]?\s+versteht\s+man\b", s, re.I)):
                rank = (not s.lower().startswith(name.lower()), len(s))
                if best is None or rank < best[0]:
                    best = (rank, s)
                break
    return best[1] if best else None


def _locs(xml: str) -> list[str]:
    return [u.strip().replace("&amp;", "&") for u in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", xml or "")]


def sitemap_candidates(xml: str, term: str, sources_cfg: dict, max_pages: int = 3) -> list[str]:
    """Approved page addresses in a sitemap that hold every word of the term."""
    words = slug_words(term)
    if not words:
        return []
    out = []
    for u in _locs(xml):
        path = urlsplit(u).path.lower()
        if tier_for(u, sources_cfg) in APPROVED and all(w in path for w in words) and u not in out:
            out.append(u)
    return out[:max_pages]


def child_sitemaps(xml: str, parent: str, sources_cfg: dict) -> list[str]:
    host = urlsplit(parent).netloc.lower()
    return [u for u in _locs(xml) if "sitemap" in u.lower() and urlsplit(u).netloc.lower() == host
            and tier_for(u, sources_cfg) in APPROVED]


def link_hosts(html: str, names: list[str], sources_cfg: dict) -> list[str]:
    """Hosts that aren't approved, linked from this page where the link (or its paragraph)
    names the term. Hosts config/sources.yaml lists in any way (blocked, question-only,
    baseline) are no candidates."""
    listed = {h.lower() for h in (sources_cfg.get("blocked") or {}).get("domains") or []}
    for k in ("question_only_hosts", "baseline_only_hosts", "hand_saved_only_hosts"):
        listed |= {h.lower() for h in sources_cfg.get(k) or []}
    out = []
    for a in BeautifulSoup(html or "", "html.parser").find_all("a", href=True):
        p = urlsplit(a["href"])
        host = p.netloc.lower()
        if p.scheme not in ("http", "https") or not host or host in listed or host in out:
            continue
        if tier_for(a["href"], sources_cfg) in APPROVED:
            continue
        around = a.get_text(" ") + " " + (a.parent.get_text(" ") if a.parent else "")
        if any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", around, re.I) for n in names):
            out.append(host)
    return out


def _is_sitemap(d: Path) -> bool:
    try:
        with open(d / "snapshot.html", encoding="utf-8") as fh:
            head = fh.read(500).lstrip()
    except OSError:
        return False
    return head.startswith("<?xml") or "<urlset" in head or "<sitemapindex" in head


def saved_pages(root: Path, sources_cfg: dict) -> list[dict]:
    """Saved snapshots on approved hosts: {url, dir, tier}."""
    out = []
    for d in _dirs(root):
        for meta in sorted(d.glob("*/meta.json")):
            try:
                m = json.loads(meta.read_text(encoding="utf-8"))
            except ValueError:
                continue
            t = tier_for(m.get("url") or "", sources_cfg)
            if t in APPROVED and (meta.parent / "text.txt").exists() and not _is_sitemap(meta.parent):
                out.append({"url": m["url"], "dir": meta.parent, "tier": t, "hash": m.get("hash")})
    return out


def saved_text(root: Path, url: str) -> str:
    for d in _dirs(root):
        for meta in d.glob("*/meta.json"):
            try:
                if json.loads(meta.read_text(encoding="utf-8")).get("url") == url:
                    return (meta.parent / "text.txt").read_text(encoding="utf-8")
            except (ValueError, OSError):
                continue
    raise FileNotFoundError(f"no saved snapshot for {url}")


# ---------- fetching (the existing fetch path) ----------

def fetch_pages(urls: list[str], sources_cfg: dict, out_dir: Path, **kw) -> dict:
    """{url: saved source dir name or None}. Only approved hosts reach fetch_all; it applies
    the allowlist, robots.txt, redirect checks, hash and date. Saved to out_dir
    (data/glossary/sources), so fact extraction never reads these pages."""
    from pipeline.fetch import fetch_all
    tiers = {u: tier_for(u, sources_cfg) for u in urls}
    iu = [{"url": u} for u in urls if tiers[u] == 1]
    ind = [{"url": u, "role": "glossary"} for u in urls if tiers[u] == 2]
    m = fetch_all([], iu, sources_cfg, Path(out_dir), independent=ind,
                  manifest_name="manifest_terms.json", **kw) if (iu or ind) else {}
    got = {e["url"]: e["id"] for e in (m.get("iu_wide") or []) + (m.get("independent") or [])}
    return {u: got.get(u) for u in urls}


# ---------- the researcher ----------

def load_log(root: Path) -> dict:
    p = Path(root) / "data" / "glossary" / "research_log.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def fingerprint(root: Path, sources_cfg: dict, cfg: dict) -> str:
    """The approved saved sources (data/sources) and this config: a failed term is tried
    again only when this changes."""
    # approving a host (tiers) or a publisher makes a failed term worth another try
    h = hashlib.sha256(json.dumps([cfg or {}, sources_cfg.get("tiers") or {},
                                   sources_cfg.get("publishers") or {}],
                                  sort_keys=True, default=str).encode())
    for d in sorted(Path(root, "data", "sources").glob("*/meta.json")):
        try:
            m = json.loads(d.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if tier_for(m.get("url") or "", sources_cfg) in APPROVED:
            h.update(f"{d.parent.name}:{m.get('hash')}".encode())
    return "sha256:" + h.hexdigest()


class Researcher:
    """research(term) -> result. One instance per build (the once-per-build memo)."""

    def __init__(self, root: Path, sources_cfg: dict, cfg: dict, *, fetch=None,
                 programme_name: str = "", today: str | None = None, known_ids=()):
        self.root, self.sources_cfg, self.cfg = Path(root), sources_cfg, dict(cfg or {})
        from pipeline.snapshot_quality import load_quality
        out = self.root / "data" / "glossary" / "sources"
        # pages get the E5 quality check (a cookie wall is never a definition); a sitemap is
        # XML, not a content page, so it's read without it (2026-12-05)
        self.fetch = fetch or (lambda urls: fetch_pages(urls, sources_cfg, out, quality=load_quality()))
        self.fetch_sitemaps = fetch or (lambda urls: fetch_pages(urls, sources_cfg, out))
        self.programme_name = programme_name
        self.today = today or date.today().isoformat()
        self.known_ids = set(known_ids)
        self.memo: dict = {}

    def __call__(self, term: str) -> dict:
        k = key(term)
        if k in self.memo:
            return {**self.memo[k], "cached": True}
        res = self._research(str(term).strip())
        self.memo[k] = res
        return res

    # one research run
    def _research(self, term: str) -> dict:
        base = {"term": term}
        if len(term.split()) > MAX_TERM_WORDS or not slug_words(term):
            return {**base, "result": "skipped",
                    "why": f"not researched: a phrase of more than {MAX_TERM_WORDS} words is no term"}
        fp = fingerprint(self.root, self.sources_cfg, self.cfg)
        log = load_log(self.root)
        old = log.get(key(term))
        if old and old.get("fingerprint") == fp:
            return {**base, **{x: old[x] for x in ("result", "why", "hosts", "questions") if x in old},
                    "cached": True}
        names = [term]
        pages = [p for p in saved_pages(self.root, self.sources_cfg) if self._proves(p)]
        hit = self._scan(pages, names)
        scanned = list(pages)
        if hit is None:
            fetched = self._sitemap_pages(term)
            scanned += [p for p in fetched if self._proves(p)]
            hit = self._scan(fetched, names)
        if hit is not None:
            entry = self._entry(term, *hit)
            ok = glossary_terms.verify_terms([entry], lambda u: saved_text(self.root, u))[0]
            usable, _ = glossary_terms.usable_terms([entry], self.sources_cfg)
            if ok["ok"] and usable:
                self._save(entry)
                self._log(key(term), None)
                return {**base, "result": "found", "entry": entry,
                        "why": f"defined on {entry['url']} (quote verified word for word)"}
            hit = None
        hosts = []
        for p in scanned:
            html_path = p["dir"] / "snapshot.html"
            if html_path.exists():
                for h in link_hosts(html_path.read_text(encoding="utf-8"), names, self.sources_cfg):
                    if h not in hosts:
                        hosts.append(h)
        hosts = hosts[:3]
        if hosts:
            res = {**base, "result": "unapproved_host", "hosts": hosts,
                   "questions": [f"Approve {h} as a source?" for h in hosts],
                   "why": "no approved host defines it; linked from approved pages: " + ", ".join(hosts)}
        else:
            res = {**base, "result": "not_found",
                   "why": "no approved host defines it (saved pages and config sitemaps searched)"}
        self._log(key(term), {**{x: res[x] for x in ("result", "why", "hosts", "questions") if x in res},
                              "fingerprint": fp, "at": self.today})
        return res

    def _log(self, k: str, value: dict | None) -> None:
        """Re-read just before writing, so a parallel build's entries are kept."""
        log = load_log(self.root)
        if value is None:
            log.pop(k, None)
        else:
            log[k] = value
        _write(self.root / "data" / "glossary" / "research_log.json",
               json.dumps(log, ensure_ascii=False, indent=2))

    def _proves(self, p: dict) -> bool:
        """An outside host without a publisher entry proves nothing (config/sources.yaml)."""
        pubs = self.sources_cfg.get("publishers") or {}
        return p["tier"] != 2 or bool((pubs.get(urlsplit(p["url"]).netloc.lower()) or {}).get("publisher"))

    def _scan(self, pages: list[dict], names: list[str]):
        best = None
        for p in pages:
            if not self._proves(p):
                continue
            try:
                text = (p["dir"] / "text.txt").read_text(encoding="utf-8")
            except OSError:
                continue
            q = find_definition(text, names, self.programme_name)
            if q and p["tier"] == 1 and not IU_SCOPE.search(q):
                q = None
            if q and (best is None or (p["tier"], len(q)) < (best[1]["tier"], len(best[0]))):
                best = (q, p)
        return best

    def _sitemap_pages(self, term: str) -> list[dict]:
        maps = [u for u in self.cfg.get("sitemaps") or [] if tier_for(u, self.sources_cfg) in APPROVED]
        if not maps:
            return []
        max_pages = int(self.cfg.get("max_pages") or 3)
        cand: list[str] = []
        xmls = self._read(maps)
        children = [c for u, x in xmls.items() for c in child_sitemaps(x, u, self.sources_cfg)]
        xmls.update(self._read([c for c in children if c not in xmls]))
        for x in xmls.values():
            for u in sitemap_candidates(x, term, self.sources_cfg, max_pages):
                if u not in cand:
                    cand.append(u)
        cand = cand[:max_pages]
        got = self.fetch(cand) if cand else {}
        out = []
        for u in cand:
            if got.get(u):
                d = self.root / "data" / "glossary" / "sources" / got[u]
                out.append({"url": u, "dir": d, "tier": tier_for(u, self.sources_cfg)})
        return out

    def _read(self, urls: list[str]) -> dict:
        got = self.fetch_sitemaps(urls) if urls else {}
        out = {}
        for u in urls:
            if got.get(u):
                p = self.root / "data" / "glossary" / "sources" / got[u] / "snapshot.html"
                if p.exists():
                    out[u] = p.read_text(encoding="utf-8")
        return out

    def _entry(self, term: str, quote: str, page: dict) -> dict:
        host = urlsplit(page["url"]).netloc.lower()
        external = page["tier"] == 2
        publisher = ((self.sources_cfg.get("publishers") or {}).get(host) or {}).get("publisher")
        definition = f"Laut {publisher}: {quote}" if external and publisher else quote
        tid, n = term_id(term), 2
        existing = self.known_ids | {e.get("id") for e in glossary_terms.load_researched(self.root)}
        base_id = tid
        while tid in existing:
            tid, n = f"{base_id}_{n}", n + 1
        return {"id": tid, "term": term, "aliases": [], "definition": definition,
                "authority": "external" if external else "term", "url": page["url"],
                "publisher": publisher, "quote": quote, "checked": self.today, "added_by": "research"}

    def _save(self, entry: dict) -> None:
        p = self.root / "data" / "glossary" / "researched.yaml"
        entries = [e for e in glossary_terms.load_researched(self.root) if e.get("id") != entry["id"]]
        head = ("# Written by pipeline/build/term_research.py: definitions found on approved hosts\n"
                "# during a build (added_by: research). Re-check: python -m pipeline.build.terms verify\n")
        _write(p, head + yaml.safe_dump({"terms": entries + [entry]}, allow_unicode=True,
                                        sort_keys=False, width=1000))
