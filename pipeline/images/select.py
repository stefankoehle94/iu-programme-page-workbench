"""Reproducible picture selection for any programme (Handover §7; Stefan 2026-12-02: "write a
system that's reproducible"). Rules: config/images.yaml. No programme names in this code.

    python -m pipeline.images.select --all            # every programme in config/programmes.yaml
    python -m pipeline.images.select <slug> [<slug>]  # some

Steps: candidates from the programme's own snapshots → coded exclusions (each logged with rule +
reason) → slots → alt text and AI label from IU's own alt → download (only new or changed) →
GENERATED data/images/<slug>/manifest.json + selection_log.json → templates/assets.j2.
`select()` is pure (no network) and deterministic; `run()` adds downloads and writes files.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import yaml
from bs4 import BeautifulSoup

from pipeline.images import reuse, stock
from pipeline.build.safe_path import segment   # no ../ in file paths (audit 2026-12-05)

ROOT = Path(__file__).resolve().parents[2]
RULES = Path("config/images.yaml")
SITE = reuse.SITE
GENERATED_BY = "pipeline.images.select"
BASE_URL = "https://www.iu.de/"
MENU_LINK = re.compile(r"^(https://www\.iu\.de)?/(bachelor|master)/[^/]+/$")


# ---------- inputs ----------

def load_rules(root: Path = ROOT) -> dict:
    return yaml.safe_load((root / RULES).read_text(encoding="utf-8"))


def rules_version(root: Path = ROOT) -> str:
    return "sha256:" + hashlib.sha256((root / RULES).read_bytes()).hexdigest()[:16]


def load_facts(programme: str, root: Path = ROOT) -> list[dict]:
    path = root / "data" / "facts" / f"{programme}.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("facts") or []


def allowed_statuses(root: Path = ROOT) -> set[str]:
    path = root / "config" / "build.yaml"
    if path.exists():
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if cfg.get("allowed_statuses"):
            return set(cfg["allowed_statuses"])
    return {"approved", "auto_accepted"}


def _programmes(root: Path) -> list[dict]:
    data = yaml.safe_load((root / "config" / "programmes.yaml").read_text(encoding="utf-8"))
    return data.get("programmes") or []


def programme_names(root: Path = ROOT) -> dict[str, str]:
    return {p["slug"]: p["name"] for p in _programmes(root)}


def load_brief(programme: str, root: Path = ROOT) -> dict | None:
    """Programme brief for a programme without an IU page (data/briefs/<slug>.yaml)."""
    path = root / "data" / "briefs" / f"{programme}.yaml"
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else None


def programme_level(programme: str, root: Path = ROOT) -> str | None:
    """Degree level = first path segment of the hub URL (e.g. "bachelor")."""
    for p in _programmes(root):
        if p["slug"] == programme and p.get("hub_url"):
            return urlsplit(p["hub_url"]).path.strip("/").split("/")[0].lower() or None
    return None


def snapshots(programme: str, root: Path) -> list[dict]:
    """The programme's own snapshots: hub first, then the others by id."""
    out = []
    for meta_path in sorted((root / "data" / "sources").glob("*/meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        snap = meta_path.parent / "snapshot.html"
        if meta.get("programme") == programme and snap.is_file():
            out.append({**meta, "id": meta.get("id") or meta_path.parent.name, "path": snap})
    return sorted(out, key=lambda m: (m.get("role") != "hub", m["id"]))


# ---------- candidates ----------

def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\xad", "")).strip().lower()


def _heading(sec) -> str:
    h = sec.find(["h2", "h3"]) if sec else None
    return " ".join(h.get_text(" ", strip=True).split()) if h else ""


def candidates(programme: str, root: Path) -> tuple[list[dict], set[str]]:
    """Every <img> in the programme's own pages, deduped by image id (first = best rank),
    plus the programme names from IU's own menu (used by the other_programme rule)."""
    found, seen, menu = [], set(), set()
    for rank, snap in enumerate(snapshots(programme, root)):
        soup = BeautifulSoup(snap["path"].read_text(encoding="utf-8"), "html.parser")
        menu |= {_norm(a.get_text(" ", strip=True)) for a in soup.find_all("a", href=MENU_LINK)}
        main = soup.find("main") or soup.body or soup
        for i, tag in enumerate(main.find_all("img")):
            src = (tag.get("src") or "").strip()
            if not src or src.startswith("data:"):
                continue
            url = urljoin(BASE_URL, src)
            image_id = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
            if image_id in seen:
                continue
            seen.add(image_id)
            sec = tag.find_parent("section")
            found.append({
                "image_id": image_id, "source_url": url, "source_id": snap["id"],
                "page_url": snap.get("url"),
                "page_role": snap.get("role"), "rank": (rank, i),
                "position": "hero" if sec is None and snap.get("role") == "hub" else "section",
                "section_id": sec.get("id") if sec else None, "heading": _heading(sec),
                "iu_alt": (tag.get("alt") or "").strip()})
    menu.discard("")
    return found, menu


# ---------- rules ----------

def clean_alt(raw: str, rules: dict) -> tuple[str, bool]:
    """IU alt → (alt that describes the picture, ai_generated). Empty when nothing is left."""
    c = rules["alt_cleanup"]
    text = (raw or "").strip()
    ai = bool(re.search(c["ai_suffix_regex"], text))
    text = re.sub(c["ai_suffix_regex"], "", text).strip()
    if re.match(c["meta_only_regex"], text):
        return "", ai
    for pattern in c["drop_prefix_regex"]:
        text = re.sub(pattern, "", text).strip()
    text = text.strip(" ,:;\"“”„")
    return text, ai


def _mentions(raw: str, rules: dict) -> list[str]:
    return [_norm(m) for m in re.findall(rules["programme_mention_regex"], raw or "")]


def _other_programme(raw: str, rules: dict, own: str, menu: set[str]) -> str | None:
    """A mention that is not this programme but matches another entry of IU's own menu."""
    own_n = _norm(own)
    for m in _mentions(raw, rules):
        if m == own_n or m.startswith(own_n):
            continue
        for entry in menu:
            if entry != own_n and (m == entry or m in entry or entry in m):
                return m
    return None


def _granted(profession: dict, facts: list[dict], rules: dict, statuses: set[str]) -> bool:
    fields = set(rules.get("grant_fact_fields") or [])
    for f in facts:
        if f.get("status") in statuses and f.get("field") in fields:
            if any(re.search(p, f.get("value") or "") for p in profession["granted_by"]):
                return True
    return False


def _other_level(url: str, rules: dict, level: str | None) -> str | None:
    if not level:
        return None
    folders = set(unquote(urlsplit(url).path).split("/"))
    for other, names in (rules.get("level_folders") or {}).items():
        if other != level:
            hit = folders & set(names)
            if hit:
                return sorted(hit)[0]
    return None


def _exclusion(c: dict, rules: dict, own: str, menu: set[str], facts: list[dict],
               statuses: set[str], level: str | None = None) -> tuple[str, str] | None:
    reasons = {r["rule"]: r["reason"] for r in rules["exclude"]}
    host = urlsplit(c["source_url"]).netloc
    if host not in rules["allowed_hosts"]:
        return "other_host", f"host {host!r} is not in allowed_hosts"
    for r in rules["exclude"]:
        if r.get("url_regex") and re.search(r["url_regex"], c["source_url"]):
            return r["rule"], r["reason"]
        if r.get("alt_regex") and re.search(r["alt_regex"], c["iu_alt"]):
            return r["rule"], r["reason"]
        if r.get("heading_regex") and re.search(r["heading_regex"], c["heading"]):
            return r["rule"], r["reason"]
    folder = _other_level(c["source_url"], rules, level)
    if folder:
        return "other_degree_level", f"{reasons['other_degree_level']} (folder {folder!r})"
    other = _other_programme(c["iu_alt"], rules, own, menu)
    if other:
        return "other_programme", f"{reasons['other_programme']} ({other!r})"
    alt, _ = clean_alt(c["iu_alt"], rules)
    if not alt:
        return "no_alt_text", reasons["no_alt_text"]
    for p in rules.get("licensed_professions") or []:
        if re.search(p["alt_regex"], alt) and not _granted(p, facts, rules, statuses):
            return "implies_licensed_profession", (f"{reasons['implies_licensed_profession']}: "
                                                   f"{p['title']}, no usable fact grants it")
    m = reuse.CLAIM_WORDS.search(alt)
    if m:
        return "claim_in_alt", f"{reasons['claim_in_alt']} ({m.group(0)!r})"
    return None


def _slot_of(c: dict, rules: dict) -> str | None:
    if c["position"] == "hero":
        return "hero"
    for slot, how in (rules.get("slot_from_section") or {}).items():
        if c["section_id"] in (how.get("ids") or []):
            return slot
    for slot, how in (rules.get("slot_from_section") or {}).items():
        if any(w.lower() in c["heading"].lower() for w in how.get("heading_words") or []):
            return slot
    return None


def _profession_problem(alt: str, facts: list[dict], rules: dict, statuses: set[str]) -> tuple[str, str] | None:
    reasons = {r["rule"]: r["reason"] for r in rules["exclude"]}
    for p in rules.get("licensed_professions") or []:
        if re.search(p["alt_regex"], alt) and not _granted(p, facts, rules, statuses):
            return "implies_licensed_profession", (f"{reasons['implies_licensed_profession']}: "
                                                   f"{p['title']}, no usable fact grants it")
    m = reuse.CLAIM_WORDS.search(alt)
    if m:
        return "claim_in_alt", f"{reasons['claim_in_alt']} ({m.group(0)!r})"
    return None


def _hint_fits(hint: str | None, slot: str) -> bool:
    """A hint fills its own slot, and "role" fills role:1, role:2 … in rank order."""
    return bool(hint) and (hint == slot or slot.startswith(hint + ":"))


def with_model_slots(rules: dict, facts: list[dict]) -> tuple[dict, dict]:
    """One slot model:<study model> per study model linked in the facts (overview basics,
    2026-12-04), and page url -> that slot (the model's own iu.de page feeds it)."""
    from pipeline.build.loop import model_links
    links = model_links(facts or [])
    by_url = {u.rstrip("/"): f"model:{m}" for m, u in links.items()}
    return {**rules, "slots": list(rules["slots"]) + [f"model:{m}" for m in links]}, by_url


def slot_misfit(k: dict, slot: str, rules: dict) -> str | None:
    """E6 image fit (2026-12-04): why this picture doesn't fit this slot (config images.yaml
    slot_fit.<slot family>.avoid_words in IU's alt text or the section heading), or None."""
    fam = slot.split(":")[0]
    words = ((rules.get("slot_fit") or {}).get(fam) or {}).get("avoid_words") or []
    text = f"{k.get('alt') or k.get('iu_alt') or ''} {k.get('heading') or ''}"
    hit = [w for w in words if re.search(rf"(?<!\w){re.escape(w)}", text, re.I)]
    return f"„{', '.join(hit)}“ in the alt text or heading doesn't fit the {fam} slot" if hit else None


def _assign(kept: list[dict], rules: dict, any_hero: bool = False,
            misses: list | None = None) -> dict[str, dict]:
    """Slots in rules order: by slot hint (rank order), then spare pictures fill the gaps.
    any_hero: without a hero-position picture the best-ranked picture becomes the hero.
    A picture that doesn't fit a slot (slot_misfit) is skipped for it, logged in `misses`;
    the next candidate takes the slot, or it stays empty."""
    chosen: dict[str, dict] = {}
    misses = misses if misses is not None else []

    def fits(k, slot) -> bool:
        why = slot_misfit(k, slot, rules)
        if why:
            misses.append({"slot": slot, "image_id": k["image_id"], "rule": "image_fit_slot", "reason": why})
        return why is None

    for slot in rules["slots"]:
        for k in kept:
            if _hint_fits(k["slot_hint"], slot) and slot not in chosen and k not in chosen.values() \
                    and fits(k, slot):
                chosen[slot] = k
                break
    if any_hero and "hero" not in chosen and kept and fits(kept[0], "hero"):
        chosen["hero"] = kept[0]
    for slot in rules.get("spare_fills") or []:
        if slot in chosen:
            continue
        for k in kept:
            if k not in chosen.values() and k["position"] != "hero" and fits(k, slot):
                chosen[slot] = k
                break
    return chosen


def _entry(k: dict, slot: str, rules: dict, origin: str) -> dict:
    e = {"slot": slot, "origin": origin, "source_url": k["source_url"], "source_id": k["source_id"],
         "section_id": k["section_id"], "alt": k["alt"], "alt_source": "iu", "ai_generated": k["ai"],
         "ai_basis": "IU's alt text says 'AI-generated'" if k["ai"] else "IU gives no AI label",
         "rights": rules["site_assets"]["rights"]}
    if k.get("pool_reason"):
        e["pool_reason"] = k["pool_reason"]
    return e


def _finish(programme: str, mode: str, chosen: dict, log: list, rules: dict, origin: str,
            note: str | None = None, fit: list | None = None) -> tuple[dict, dict]:
    for entry in log:
        hit = [s for s, k in chosen.items() if k["image_id"] == entry["image_id"]]
        entry["slot"] = hit[0] if hit else None
    images = [_entry(chosen[s], s, rules, origin) for s in rules["slots"] if s in chosen]
    manifest = {"programme": programme, "generated_by": GENERATED_BY, "mode": mode, "images": images}
    out_log = {"programme": programme, "mode": mode, "candidates": log,
               "empty_slots": [s for s in rules["slots"] if s not in chosen],
               "fit": list(fit or [])}           # E6: pictures skipped for a slot, and why
    if note:
        out_log["note"] = note
    return manifest, out_log


def _none(programme: str, rules: dict, note: str, log: list | None = None) -> tuple[dict, dict]:
    return ({"programme": programme, "generated_by": GENERATED_BY, "mode": "none", "images": []},
            {"programme": programme, "mode": "none", "note": note, "candidates": log or [],
             "empty_slots": list(rules["slots"])})


def _judge(c: dict, rules: dict, name: str, menu: set[str], facts: list[dict],
           statuses: set[str], level: str | None) -> tuple[dict, tuple[str, str] | None]:
    why = _exclusion(c, rules, name, menu, facts, statuses, level)
    entry = {k: c[k] for k in ("image_id", "source_url", "source_id", "section_id", "heading", "iu_alt")}
    return entry, why


def _hub_base(programme: str, root: Path) -> str | None:
    """This programme's own iu.de page (its hub snapshot, else config/programmes.yaml hub_url)."""
    for s in snapshots(programme, root):
        if s.get("role") == "hub" and s.get("url"):
            return _page_key(s["url"])
    try:
        progs = _programmes(root)
    except (OSError, ValueError, TypeError, AttributeError):
        progs = []
    for p in progs:
        if p.get("slug") == programme and p.get("hub_url"):
            return _page_key(p["hub_url"])
    return None


def _page_key(url: str) -> str:
    """host + path, lower case, no scheme, query or fragment, one trailing slash."""
    u = urlsplit(str(url or ""))
    return (u.netloc.lower().removeprefix("www.") + u.path.lower()).rstrip("/") + "/"


def _safe_names(root: Path) -> dict:
    try:
        return programme_names(root)
    except (OSError, ValueError, TypeError, AttributeError):
        return {}                 # no programmes.yaml: no other programme to name


def page_misfit(c: dict, own_slug: str, hub: str | None, others: dict) -> tuple[str, str] | None:
    """E6 image fit (2026-12-04): the picture's page must lie under this programme's own page,
    and IU's alt text must not name another programme (config/programmes.yaml)."""
    if hub and c.get("page_url") and not _page_key(c["page_url"]).startswith(hub):
        return ("image_fit_other_page",
                f"source page {c['page_url']} is not under this programme's page {hub}")
    alt = c.get("iu_alt") or ""
    own = (others.get(own_slug) or "").lower()
    if own and own in alt.lower():
        return None                                   # the alt names this programme
    for slug, name in others.items():
        n = (name or "").lower()
        if slug == own_slug or not n or n in own:     # a name inside this programme's own name
            continue
        if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", alt, re.I):
            return "image_fit_other_programme", f"IU's alt text names another programme ({name!r})"
    return None


def _select_snapshots(programme, root, rules, facts, name, level, statuses):
    cands, menu = candidates(programme, root)
    rules, model_slot = with_model_slots(rules, facts)
    hub, others = _hub_base(programme, root), _safe_names(root)
    log, kept, misses = [], [], []
    for c in cands:
        entry, why = _judge(c, rules, name, menu, facts, statuses, level)
        why = why or page_misfit(c, programme, hub, others)
        if why:
            log.append({**entry, "kept": False, "rule": why[0], "reason": why[1]})
            continue
        alt, ai = clean_alt(c["iu_alt"], rules)
        page = str(c.get("page_url") or "").split("?")[0].rstrip("/")
        # a picture from a study model's own page fills only that model's slot, nothing else
        hint = model_slot.get(page) if page in model_slot else (
            None if c.get("page_role") == "model" else _slot_of(c, rules))
        kept.append({**c, "alt": alt, "ai": ai, "slot_hint": hint})
        log.append({**entry, "kept": True, "rule": None, "reason": None, "slot_hint": kept[-1]["slot_hint"]})
    if hub is None:          # fail-open is logged, never silent
        misses.append({"slot": None, "image_id": None, "rule": "image_fit_hub_unknown",
                       "reason": "this programme's own page is unknown: the page check didn't run"})
    chosen = _assign(kept, rules, misses=misses)
    return _finish(programme, "snapshots", chosen, log, rules, "snapshot", fit=misses)


def _select_pool(programme, root, rules, facts, statuses, images_cfg):
    topics = [t for t in images_cfg.get("topics") or [] if str(t).strip()]
    if not topics:
        return _none(programme, rules, "pool needs images.topics in the brief; none given → no pictures")
    pool_rules = (rules.get("pool") or {})
    min_hits = pool_rules.get("min_topic_hits", 1)
    log, kept = [], []
    for order, (slug, other) in enumerate(programme_names(root).items()):
        if slug == programme or not snapshots(slug, root):
            continue
        cands, menu = candidates(slug, root)
        for c in cands:
            entry, why = _judge(c, rules, other, menu, facts, statuses, programme_level(slug, root))
            alt, ai = clean_alt(c["iu_alt"], rules)
            if not why:
                for r in pool_rules.get("exclude") or []:
                    if re.search(r["alt_regex"], alt):
                        why = (r["rule"], r["reason"])
                        break
            hits = [t for t in topics if re.search(re.escape(t), f"{alt} {c['heading']}", re.I)]
            if not why and len(hits) < min_hits:
                why = ("pool_no_topic_match", f"none of the topics {topics} in alt or section heading")
            entry["source_programme"] = slug
            if why:
                log.append({**entry, "kept": False, "rule": why[0], "reason": why[1]})
                continue
            reason = f"pool: topics {hits} matched in alt/heading; from programme {slug} ({c['source_id']})"
            kept.append({**c, "alt": alt, "ai": ai, "slot_hint": _slot_of(c, rules), "hits": len(hits),
                         "order": order, "pool_reason": reason})
            log.append({**entry, "kept": True, "rule": None, "reason": reason, "slot_hint": kept[-1]["slot_hint"]})
    kept.sort(key=lambda k: (-k["hits"], k["order"], k["rank"]))
    return _finish(programme, "pool", _assign(kept, rules, any_hero=True), log, rules, "pool")


def _select_upload(programme, root, rules, facts, statuses, images_cfg):
    folder = root / "data" / "briefs" / programme
    log, chosen = [], {}
    for f in images_cfg.get("files") or []:
        file, alt = (f.get("file") or "").strip(), (f.get("alt") or "").strip()
        entry = {"image_id": file or "?", "file": file, "source": f.get("source"), "alt": alt}
        why = None
        if f.get("slot") not in rules["slots"]:
            why = ("unknown_slot", f"slot {f.get('slot')!r} is not one of {rules['slots']}")
        elif not file or Path(file).name != file or not (folder / file).is_file():
            why = ("upload_file_missing", f"data/briefs/{programme}/{file} not found")
        elif not (f.get("source") or "").strip():
            why = ("upload_no_source", "an uploaded picture needs its source (who made it, when)")
        elif not alt:
            why = ("no_alt_text", "the brief gives no alt text; we write none by hand")
        else:
            why = _profession_problem(alt, facts, rules, statuses)
        if why or f["slot"] in chosen:
            log.append({**entry, "kept": False, "rule": why[0] if why else "slot_taken",
                        "reason": why[1] if why else f"slot {f['slot']} already has a picture"})
            continue
        chosen[f["slot"]] = {"slot": f["slot"], "origin": "upload", "upload_file": file,
                             "source": f["source"].strip(), "alt": alt, "alt_source": "brief",
                             "ai_generated": bool(f.get("ai_generated")),
                             "ai_basis": "stated in the brief" if f.get("ai_generated") else "the brief states no AI",
                             "rights": (f.get("rights") or "").strip()}
        log.append({**entry, "kept": True, "rule": None, "reason": None, "slot": f["slot"]})
    images = [chosen[s] for s in rules["slots"] if s in chosen]
    return ({"programme": programme, "generated_by": GENERATED_BY, "mode": "upload", "images": images},
            {"programme": programme, "mode": "upload", "candidates": log,
             "empty_slots": [s for s in rules["slots"] if s not in chosen]})


def select(programme: str, root: Path = ROOT, rules: dict | None = None,
           facts: list[dict] | None = None, name: str | None = None,
           level: str | None = None) -> tuple[dict, dict]:
    """Pure and deterministic: snapshots (or the brief) + rules + facts → (manifest without
    download fields, log). A programme with its own IU page always uses its snapshots."""
    rules = rules or load_rules(root)
    facts = load_facts(programme, root) if facts is None else facts
    name = name or programme_names(root).get(programme, programme)
    statuses = allowed_statuses(root)
    if snapshots(programme, root):
        level = level or programme_level(programme, root)
        return _select_snapshots(programme, root, rules, facts, name, level, statuses)
    brief = load_brief(programme, root)
    if brief is None:
        return _none(programme, rules, "no brief and no IU page → no pictures")
    images_cfg = brief.get("images") or {}
    mode = images_cfg.get("mode") or "none"
    if mode not in rules.get("brief_modes", []):
        return _none(programme, rules, f"unknown images.mode {mode!r} in the brief → used none")
    if mode == "generate":                       # every slot goes to the fallbacks (run → stock.fill)
        manifest, log = _none(programme, rules, "images.mode generate: no IU pictures; the fallbacks fill the slots")
        manifest["mode"] = log["mode"] = "generate"
        return manifest, log
    if mode == "none":
        return _none(programme, rules, "the brief chose images.mode none")
    if mode == "upload":
        return _select_upload(programme, root, rules, facts, statuses, images_cfg)
    return _select_pool(programme, root, rules, facts, statuses, images_cfg)


# ---------- downloads + files ----------

def _ext(url: str) -> str:
    return ".jpg" if "f_jpg" in url else (Path(urlsplit(url).path).suffix or ".bin")


def _copy_uploads(entries: list[dict], programme: str, root: Path, folder: Path) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    for e in entries:
        data = (root / "data" / "briefs" / programme / e["upload_file"]).read_bytes()
        e["file"] = "upload-" + reuse.sha256(data)[:12] + Path(e["upload_file"]).suffix.lower()
        (folder / e["file"]).write_bytes(data)
        e["sha256"] = reuse.sha256(data)
    return []


def _download(entries: list[dict], folder: Path, rules: dict, keep_extra: set | None = None) -> list[str]:
    """Fill file, sha256, fetched_at for each entry. Cache: downloads.json in the folder
    (source_url → file, sha256, fetched_at); a file is fetched only when missing."""
    import httpx
    from pipeline.fetch import robots_allows
    cache_path = folder / "downloads.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    problems, robots = [], {}
    folder.mkdir(parents=True, exist_ok=True)
    with httpx.Client(headers={"User-Agent": reuse.USER_AGENT}, timeout=30, follow_redirects=False) as c:
        for e in entries:
            url = e["source_url"]
            hit = cache.get(url)
            if hit and (folder / hit["file"]).is_file() and \
                    reuse.sha256((folder / hit["file"]).read_bytes()) == hit["sha256"]:
                e.update(hit)
                continue
            p = urlsplit(url)
            if p.netloc not in rules["allowed_hosts"]:
                problems.append(f"{url}: host not allowed")
                continue
            host = f"{p.scheme}://{p.netloc}"
            if host not in robots:
                r = c.get(host + "/robots.txt")
                robots[host] = r.text if r.status_code == 200 else ""
            if not robots_allows(robots[host], url, reuse.USER_AGENT):
                problems.append(f"{url}: robots.txt disallows")
                continue
            r = c.get(url)
            ctype = r.headers.get("content-type", "")
            is_font = url.endswith(".woff2") and r.content[:4] == b"wOF2"   # iu.de: binary/octet-stream
            if r.status_code != 200 or not (ctype.startswith(("image/", "font/")) or is_font):
                problems.append(f"{url}: HTTP {r.status_code} {ctype}")
                continue
            file = hashlib.sha1(url.encode(), usedforsecurity=False).hexdigest()[:12] + _ext(url)
            (folder / file).write_bytes(r.content)
            hit = {"file": file, "sha256": reuse.sha256(r.content),
                   "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            cache[url] = hit
            e.update(hit)
            time.sleep(1)                                        # polite
    cache_path.write_text(json.dumps(dict(sorted(cache.items())), ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    keep = {"manifest.json", "selection_log.json", "downloads.json"} | {e.get("file") for e in entries} \
        | (keep_extra or set())
    for f in folder.iterdir():                                   # our own folder: drop unused files
        if f.is_file() and f.name not in keep:
            f.unlink()
    return problems


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def site_manifest(root: Path, rules: dict) -> dict:
    """Logo (alt from IU's own <img> in a hub snapshot) + fonts, from config/images.yaml."""
    logo = rules["site_assets"]["logo"]
    path = urlsplit(logo["source_url"]).path
    alt, source_id = "", None
    for meta_path in sorted((root / "data" / "sources").glob("*/meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("role") != "hub":
            continue
        soup = BeautifulSoup((meta_path.parent / "snapshot.html").read_text(encoding="utf-8"), "html.parser")
        tag = soup.find("img", src=lambda s: s and urlsplit(urljoin(BASE_URL, s)).path == path)
        if tag and (tag.get("alt") or "").strip():
            alt, source_id = tag["alt"].strip(), meta.get("id") or meta_path.parent.name
            break
    images = [{"slot": "logo", "source_url": logo["source_url"], "source_id": source_id, "alt": alt,
               "alt_source": "iu", "ai_generated": False, "rights": rules["site_assets"]["rights"]}] if alt else []
    fonts = [dict(f) for f in rules["site_assets"]["fonts"]]
    return {"programme": SITE, "generated_by": GENERATED_BY, "images": images, "fonts": fonts}


def _topic(programme: str, root: Path) -> str:
    """{topic} for the fallback queries: the brief's first images.topics entry, else the name."""
    topics = [t for t in (((load_brief(programme, root) or {}).get("images") or {}).get("topics") or [])
              if str(t).strip()]
    return str(topics[0]) if topics else programme_names(root).get(programme, programme)


def run(programmes: list[str], root: Path = ROOT, site: bool = False) -> dict:
    """Select, download, write the programmes' manifests + logs. Returns a summary per
    programme. The committed site assets (logo, fonts: data/images/_site, templates/assets.j2,
    templates/fonts.css) are rebuilt only when missing or with site=True (`--site`), never by a
    programme build (Control 2026-12-03)."""
    rules = load_rules(root)
    summary = {}
    site_path = root / reuse.IMAGES / SITE / "manifest.json"
    if site or not site_path.is_file():
        site_m = site_manifest(root, rules)
        problems = _download(site_m["images"] + site_m["fonts"], root / reuse.IMAGES / SITE, rules)
        _write_json(site_path, site_m)
        reuse.write(root)
    else:
        site_m, problems = json.loads(site_path.read_text(encoding="utf-8")), []
    # the shared logo/fonts are not this page's programme: their problems are warnings, never
    # a stop (Control 2026-12-03: a stale site manifest blocked a Rebuild)
    summary[SITE] = {"warnings": problems + reuse.image_problems(site_m, root)}
    for slug in programmes:
        manifest, log = select(slug, root, rules)
        if manifest.get("mode") != "none":       # the brief's "none" means no pictures at all
            stock.fill(manifest, log, slug, _topic(slug, root), root, rules, load_facts(slug, root))
        folder = root / reuse.IMAGES / segment(slug)
        problems = _copy_uploads([e for e in manifest["images"] if e.get("origin") == "upload"], slug, root, folder)
        problems += _download([e for e in manifest["images"] if e.get("origin") not in ("upload", "generated")],
                              folder, rules, keep_extra={e.get("file") for e in manifest["images"]})
        manifest["rules_version"] = rules_version(root)
        manifest["snapshots"] = {s["id"]: s.get("hash") for s in snapshots(slug, root)}
        _write_json(folder / "manifest.json", manifest)
        _write_json(folder / "selection_log.json", log)
        summary[slug] = {"slots": [e["slot"] for e in manifest["images"]],
                         "empty_slots": log["empty_slots"],
                         "problems": problems + reuse.image_problems(manifest, root)}
    return summary


def exit_code(summary: dict, programmes: list[str]) -> int:
    """1 only if one of the requested programmes has a problem of its own."""
    return 1 if any((summary.get(p) or {}).get("problems") for p in programmes) else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    site = "--site" in args
    args = [a for a in args if a != "--site"]
    slugs = list(programme_names().keys()) if args == ["--all"] else args
    if not slugs:
        print(__doc__)
        sys.exit(1)
    result = run(slugs, site=site)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(exit_code(result, slugs))
