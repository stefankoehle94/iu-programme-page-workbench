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

from pipeline.images import reuse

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


def select(programme: str, root: Path = ROOT, rules: dict | None = None,
           facts: list[dict] | None = None, name: str | None = None,
           level: str | None = None) -> tuple[dict, dict]:
    """Pure and deterministic: snapshots + rules + facts → (manifest without download fields, log)."""
    rules = rules or load_rules(root)
    facts = load_facts(programme, root) if facts is None else facts
    name = name or programme_names(root).get(programme, programme)
    level = level or programme_level(programme, root)
    statuses = allowed_statuses(root)
    cands, menu = candidates(programme, root)
    log, kept = [], []
    for c in cands:
        why = _exclusion(c, rules, name, menu, facts, statuses, level)
        entry = {k: c[k] for k in ("image_id", "source_url", "source_id", "section_id", "heading", "iu_alt")}
        if why:
            log.append({**entry, "kept": False, "rule": why[0], "reason": why[1]})
            continue
        alt, ai = clean_alt(c["iu_alt"], rules)
        kept.append({**c, "alt": alt, "ai": ai, "slot_hint": _slot_of(c, rules)})
        log.append({**entry, "kept": True, "rule": None, "reason": None, "slot_hint": kept[-1]["slot_hint"]})
    chosen: dict[str, dict] = {}
    for slot in rules["slots"]:                                  # by mapping, in rank order
        for k in kept:
            if k["slot_hint"] == slot and slot not in chosen and k not in chosen.values():
                chosen[slot] = k
                break
    for slot in rules.get("spare_fills") or []:                  # gaps: next spare picture
        if slot in chosen:
            continue
        for k in kept:
            if k not in chosen.values() and k["slot_hint"] != "hero" and k["position"] != "hero":
                chosen[slot] = k
                break
    for entry in log:
        hit = [s for s, k in chosen.items() if k["image_id"] == entry["image_id"]]
        entry["slot"] = hit[0] if hit else None
    images = [{"slot": s, "source_url": k["source_url"], "source_id": k["source_id"],
               "section_id": k["section_id"], "alt": k["alt"], "alt_source": "iu",
               "ai_generated": k["ai"],
               "ai_basis": "IU's alt text says 'AI-generated'" if k["ai"] else "IU gives no AI label",
               "rights": rules["site_assets"]["rights"]}
              for s in rules["slots"] for k in [chosen.get(s)] if k]
    manifest = {"programme": programme, "generated_by": GENERATED_BY, "images": images}
    return manifest, {"programme": programme, "candidates": log,
                      "empty_slots": [s for s in rules["slots"] if s not in chosen]}


# ---------- downloads + files ----------

def _ext(url: str) -> str:
    return ".jpg" if "f_jpg" in url else (Path(urlsplit(url).path).suffix or ".bin")


def _download(entries: list[dict], folder: Path, rules: dict) -> list[str]:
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
            file = hashlib.sha1(url.encode()).hexdigest()[:12] + _ext(url)
            (folder / file).write_bytes(r.content)
            hit = {"file": file, "sha256": reuse.sha256(r.content),
                   "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            cache[url] = hit
            e.update(hit)
            time.sleep(1)                                        # polite
    cache_path.write_text(json.dumps(dict(sorted(cache.items())), ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    keep = {"manifest.json", "selection_log.json", "downloads.json"} | {e.get("file") for e in entries}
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


def run(programmes: list[str], root: Path = ROOT) -> dict:
    """Select, download, write manifests + logs + templates. Returns a summary per programme."""
    rules = load_rules(root)
    summary = {}
    site = site_manifest(root, rules)
    problems = _download(site["images"] + site["fonts"], root / reuse.IMAGES / SITE, rules)
    _write_json(root / reuse.IMAGES / SITE / "manifest.json", site)
    summary[SITE] = {"problems": problems + reuse.image_problems(site, root)}
    for slug in programmes:
        manifest, log = select(slug, root, rules)
        folder = root / reuse.IMAGES / slug
        problems = _download(manifest["images"], folder, rules)
        manifest["rules_version"] = rules_version(root)
        manifest["snapshots"] = {s["id"]: s.get("hash") for s in snapshots(slug, root)}
        _write_json(folder / "manifest.json", manifest)
        _write_json(folder / "selection_log.json", log)
        summary[slug] = {"slots": [e["slot"] for e in manifest["images"]],
                         "empty_slots": log["empty_slots"],
                         "problems": problems + reuse.image_problems(manifest, root)}
    reuse.write(root)
    return summary


if __name__ == "__main__":
    args = sys.argv[1:]
    slugs = list(programme_names().keys()) if args == ["--all"] else args
    if not slugs:
        print(__doc__)
        sys.exit(1)
    result = run(slugs)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(1 if any(v["problems"] for v in result.values()) else 0)
