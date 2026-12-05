"""Rule-based discovery of independent official sources (Stefan, 2026-12-02: "rather than
looking things up, write a system that is reproducible").

config/source_rules.yaml says, per external field, how to FIND a source for any programme:
a search page filled with the programme's name, fixed topic pages, "follow" (the job a BERUFENET
study page names, filled into another official tool's address; 2026-12-03), or "disabled" with a
reason.
Every page is fetched through fetch_all, so the allowlist, robots.txt, hand-saved-only hosts,
redirect checks, hash and date apply unchanged. Each rule gives one decision per programme
(source found and why, or none and why). No programme name lives in code or rules.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import yaml
from bs4 import BeautifulSoup

from pipeline.fetch import fetch_all, source_id
from pipeline.source_evals import sources_config   # + eval-approved hosts

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "config" / "source_rules.yaml"
KINDS = ("search", "topic", "follow", "disabled")
PICKS = ("title_equals_name",)


def load_rules(path: Path | None = None) -> list[dict]:
    rules = yaml.safe_load(Path(path or RULES_PATH).read_text(encoding="utf-8"))["rules"]
    fields = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    external = {f["key"] for f in fields["fields"] if f.get("authority") == "external"}
    sources = sources_config()
    listed = {h.lower(): set(v or []) for h, v in (sources.get("independent_fields") or {}).items()}
    paths = {k.lower(): set(v or []) for k, v in (sources.get("independent_paths") or {}).items()}

    def listed_for(url: str) -> set:
        parts = urlsplit(url)
        where = (parts.netloc + parts.path).lower()
        return listed.get(parts.netloc.lower(), set()) | {
            f for prefix, fs in paths.items() if where.startswith(prefix) for f in fs}
    for r in rules:
        problems = []
        if not r.get("id"):
            problems.append("rule without id")
        if r.get("kind") not in KINDS:
            problems.append(f"kind must be one of {KINDS}")
        bad = [f for f in r.get("fields") or [] if f not in external]
        if not r.get("fields") or bad:
            problems.append(f"fields must be external fields (bad: {bad})")
        if r.get("kind") == "search" and not ("{name}" in r.get("search_url", "")
                                              and r.get("result_link") and r.get("pick")):
            problems.append("search rule needs search_url with {name}, result_link and pick")
        if r.get("kind") == "search" and r.get("pick") not in PICKS:
            problems.append(f"pick must be one of {PICKS}")
        if r.get("kind") == "topic" and not r.get("urls"):
            problems.append("topic rule needs urls")
        if r.get("kind") == "follow" and not (r.get("from_rule") and "{id}" in
                                              r.get("url_template", "") and r.get("label")):
            problems.append("follow rule needs from_rule, url_template with {id} and label")
        if r.get("data_as_of_pattern"):
            try:
                if re.compile(r["data_as_of_pattern"]).groups < 1:
                    problems.append("data_as_of_pattern needs one (...) group")
            except re.error as e:
                problems.append(f"bad data_as_of_pattern ({e})")
        for key, spec in (r.get("extract") or {}).items():
            if key not in (r.get("fields") or []):
                problems.append(f"extract field {key!r} is not one of the rule's fields")
            try:
                if "value" not in re.compile(spec.get("line_pattern", "")).groupindex:
                    problems.append(f"extract {key!r}: line_pattern needs a (?P<value>...) group")
            except re.error as e:
                problems.append(f"extract {key!r}: bad line_pattern ({e})")
        urls = ([r.get("search_url", "")] if r.get("kind") == "search" else
                r.get("urls") or [] if r.get("kind") == "topic" else
                [r.get("url_template", "").replace("{id}", "0")] if r.get("kind") == "follow"
                else [])
        for url in urls:
            unlisted = [f for f in r.get("fields") or [] if f not in listed_for(url)]
            if unlisted:
                problems.append(f"{urlsplit(url).netloc} is not listed for {unlisted} in "
                                "config/sources.yaml independent_fields / independent_paths")
        if problems:
            raise ValueError(f"source rule {r.get('id')!r}: " + "; ".join(problems))
    # programme-agnostic: no programme name or slug inside the rules
    text = Path(path or RULES_PATH).read_text(encoding="utf-8").lower()
    progs = yaml.safe_load((ROOT / "config" / "programmes.yaml").read_text(encoding="utf-8"))
    named = [t for p in progs["programmes"] for t in (p.get("slug"), p.get("name"))
             if t and re.search(rf"(?<![\w-]){re.escape(t.lower())}(?![\w-])", text)]
    if named:
        raise ValueError(f"source rules name a programme: {named}; rules must work for any programme")
    return rules


def search_url_for(rule: dict, programme: dict) -> str:
    return rule["search_url"].replace("{name}", quote(programme["name"]))


def _title_key(text: str) -> str:
    """'<Name>, <English name> (grundständig)' -> '<name>': the head before ',' or ' ('."""
    return re.split(r",| \(", re.sub(r"\s+", " ", text or "").strip(), maxsplit=1)[0].strip().lower()


def pick_result(rule: dict, programme: dict, html: str, base_url: str):
    """(url, reason): the one result whose title head (before ',' or ' (') IS the programme
    name, on the search page's own host; otherwise None and why."""
    pattern = re.compile(rule["result_link"])
    name = re.sub(r"\s+", " ", programme["name"]).strip().lower()
    own_host = urlsplit(base_url).netloc.lower()
    hits, other, seen = [], [], set()
    for a in BeautifulSoup(html or "", "html.parser").find_all("a", href=True):
        href = a["href"].split("#")[0]
        path = re.sub(r"^https?://[^/]+", "", href)
        if not pattern.search(path) or href in seen:
            continue
        seen.add(href)
        title = a.get_text(" ", strip=True)
        if rule.get("pick") == "title_equals_name" and _title_key(title) == name:
            full = urljoin(base_url, href)
            (hits if urlsplit(full).netloc.lower() == own_host else other).append((title, full))
    if not hits and other:
        return None, "the matching result is on another host than the search page (other host): " \
            + "; ".join(u for _, u in other)
    if not hits:
        return None, f"no result on the search page starts with {programme['name']!r}"
    if len(hits) > 1:
        return None, "ambiguous: " + "; ".join(t for t, _ in hits)
    title, url = hits[0]
    return url + (rule.get("page_suffix") or ""), f"the one result whose title is the name: {title!r}"


def discover(programme: dict, rules: list[dict], sources_cfg: dict, out_dir: Path, *,
             renderer=None, transport=None, pause_seconds: float = 1.0,
             backoff_seconds: float = 2.0, user_agent: str | None = None,
             quality: dict | None = None) -> dict:
    """Find, fetch and check the independent pages for one programme. quality: E5 snapshot
    quality (config/snapshot_quality.yaml): a cookie wall or error page is never saved."""
    kw = {"transport": transport, "pause_seconds": pause_seconds, "renderer": renderer,
          "backoff_seconds": backoff_seconds, "manifest_name": "manifest_discover.json",
          **({"quality": quality} if quality else {})}
    if user_agent:
        kw["user_agent"] = user_agent
    pages, decisions = [], []
    slug = programme["slug"]
    fetched: dict[str, tuple[str, str]] = {}    # rule id -> (url, snapshot id) of its page
    for rule in rules:
        base = {"rule": rule["id"], "fields": rule["fields"]}
        if rule["kind"] == "follow":
            _follow(rule, base, programme, fetched, sources_cfg, out_dir, kw, pages, decisions)
            continue
        if rule["kind"] == "disabled":
            decisions.append({**base, "action": "none", "reason": rule.get("reason", "disabled")})
            continue
        if rule["kind"] == "topic":
            for url in rule["urls"]:
                m = fetch_all([], [], sources_cfg, out_dir, independent=[
                    {"url": url, "programme": None, "render": bool(rule.get("render")),
                     "rule": rule["id"]}], **kw)
                ok = m["independent"][0]["id"]
                if ok:
                    pages.append({"url": url, "programme": None,
                                  "render": bool(rule.get("render")), "rule": rule["id"],
                                  "term": None})
                decisions.append({**base, "action": "source" if ok else "none", "url": url,
                                  "reason": "topic page for every programme" if ok else
                                  _failure(m, url)})
            continue
        search = search_url_for(rule, programme)
        # a search results page is a list, not a content page: no E5 quality check (2026-12-05)
        m = fetch_all([], [], sources_cfg, out_dir, independent=[
            {"url": search, "programme": slug, "render": bool(rule.get("render")),
             "role": "search", "rule": rule["id"]}], **{k: v for k, v in kw.items() if k != "quality"})
        sid = m["independent"][0]["id"]
        if not sid:
            decisions.append({**base, "action": "none", "url": search,
                              "reason": "search page not fetched: " + _failure(m, search)})
            continue
        html = (Path(out_dir) / sid / "snapshot.html").read_text(encoding="utf-8")
        url, why = pick_result(rule, programme, html, search)
        if not url:
            decisions.append({**base, "action": "none", "url": search, "reason": why})
            continue
        m = fetch_all([], [], sources_cfg, out_dir, independent=[
            {"url": url, "programme": slug, "render": bool(rule.get("render")),
             "rule": rule["id"], "term": programme["name"]}], **kw)
        ok = m["independent"][0]["id"]
        if ok:
            fetched[rule["id"]] = (url, ok)
            pages.append({"url": url, "programme": slug, "render": bool(rule.get("render")),
                          "rule": rule["id"], "term": programme["name"]})
        decisions.append({**base, "action": "source" if ok else "none", "url": url,
                          "reason": why if ok else "found but not fetched: " + _failure(m, url)})
    per_field = [{**{k: v for k, v in d.items() if k != "fields"}, "field": f, "fields": [f]}
                 for d in decisions for f in d["fields"]]
    return {"pages": pages, "decisions": per_field}


JOB_NAME_MAX = 80
_JOB_HREF = re.compile(r"(?:^|/)beruf/(\d+)(?:[#?].*)?$")


def job_links(html: str, base_url: str, label: str) -> list[dict]:
    """[{id, name}] of the jobs a BERUFENET study page names: links "beruf/<id>" whose own entry
    (the nearest parent holding only this one job link) reads "<name> <label>", e.g.
    "Psychologe/Psychologin Hochschulberuf". Studienfach links and page navigation never count."""
    out, seen = [], set()
    for a in BeautifulSoup(html or "", "html.parser").find_all("a", href=True):
        m = _JOB_HREF.search(a["href"])
        if not m or m.group(1) in seen:
            continue
        node = a
        for _ in range(4):
            node = node.parent
            if node is None:
                break
            if len([x for x in node.find_all("a", href=True) if _JOB_HREF.search(x["href"])]) > 1:
                break
            text = " ".join(node.get_text(" ", strip=True).split())
            if text.endswith(label) and text != label:
                name = text[: -len(label)].strip()
                # a job name is short; a long text means the climb reached a big container
                if name and len(name) <= JOB_NAME_MAX and len(name.split()) <= 8:
                    seen.add(m.group(1))
                    out.append({"id": m.group(1), "name": name})
                break
    return out


def _follow(rule, base, programme, fetched, sources_cfg, out_dir, kw, pages, decisions):
    """kind follow: the job(s) the parent rule's BERUFENET page names -> url_template."""
    parent = fetched.get(rule["from_rule"])
    if not parent:
        decisions.append({**base, "action": "none",
                          "reason": f"needs the page of rule {rule['from_rule']}, which was not "
                                    "found or fetched for this programme"})
        return
    html = (Path(out_dir) / parent[1] / "snapshot.html").read_text(encoding="utf-8")
    found = job_links(html, parent[0], rule["label"])
    jobs = found[: int(rule.get("max_jobs", 1))]
    others = [j["name"] for j in found[len(jobs):]]
    if not jobs:
        decisions.append({**base, "action": "none", "url": parent[0],
                          "reason": f"BERUFENET names no job ('{rule['label']}' link) on "
                                    f"{parent[0]}"})
        return
    for job in jobs:
        url = rule["url_template"].replace("{id}", job["id"])
        m = fetch_all([], [], sources_cfg, out_dir, independent=[
            {"url": url, "programme": programme["slug"], "render": bool(rule.get("render")),
             "rule": rule["id"], "term": programme["name"], "job": job["name"],
             "job_id": job["id"]}], **kw)
        ok = m["independent"][0]["id"]
        if ok:
            pages.append({"url": url, "programme": programme["slug"],
                          "render": bool(rule.get("render")), "rule": rule["id"],
                          "term": programme["name"], "job": job["name"], "job_id": job["id"]})
        decisions.append({**base, "action": "source" if ok else "none", "url": url,
                          "reason": (f"the job BERUFENET names for the subject: {job['name']}"
                                     + (f" (first of {len(found)}; not used: "
                                        f"{', '.join(others)})" if others else "")
                                     if ok else "found but not fetched: " + _failure(m, url))})


def _failure(manifest: dict, url: str) -> str:
    for f in manifest.get("failures", []):
        return f"{f['reason']} ({f['url']})"
    return f"not fetched ({url})"
