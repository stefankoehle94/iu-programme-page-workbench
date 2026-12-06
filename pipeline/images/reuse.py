"""Reuse IU's own pictures, logo and web font on our pages (Handover §7; Stefan 2026-12-02:
"you are also allowed to reuse the pictures").

Decision (logged 2026-12-02, IU · Design system): pictures are copied once into
data/images/<programme>/ with their source URL, source snapshot, fetch time and hash in
manifest.json, then embedded into the page as data: URIs. Not hot-linked, because
1. the local page server only allows 'self' and data: (pipeline/serve/pages.py CSP),
2. a hot-link would send every visitor's request to res.cloudinary.com (principle 5),
3. the page stays one self-contained file that a CMS publisher can rewrite later.

Generated files (run `python -m pipeline.images.reuse write`):
- templates/assets.j2  — `logo` and `images` (programme → slot → src/alt/ai) for the template
- templates/fonts.css  — Source Sans Pro 400/700 as data: URIs (SIL Open Font License)

Which pictures, alt texts and downloads: pipeline/images/select.py (rules in config/images.yaml);
the manifests are generated, never hand-edited.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from pipeline.util import load_yaml

ROOT = Path(__file__).resolve().parents[2]
IMAGES = Path("data/images")
SITE = "_site"                                  # logo + fonts, shared by all programmes
ALLOWED_HOSTS = {"res.cloudinary.com", "www.iu.de"}
STOCK_HOSTS = {"images.pexels.com"}             # Pexels fallback (pipeline/images/stock.py, 2026-12-03)
REQUIRED = ("slot", "file", "source_url", "source_id", "fetched_at", "sha256", "alt", "rights")
# Alt text describes the picture only. These words would turn it into a claim (seal, rank).
CLAIM_WORDS = re.compile(r"\b(staatlich|anerkannt|akkreditier\w*|platz|award|ranking|top|beste\w*|"
                         r"garantiert|zertifiz\w*|\d+\s*%)", re.I)
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
        ".svg": "image/svg+xml", ".woff2": "font/woff2"}
USER_AGENT = "IU-Case-Study-Workbench/0.1 (local research)"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def slots() -> set[str]:
    """Pictures attach to page sections; the keys come from config/build.yaml."""
    from pipeline.build.inputs import load_build_config
    cfg = load_build_config()
    # manifests saved before the overview basics (2026-12-04) name old sections (career,
    # time_model): still valid until the images step runs again
    return ({s["key"] for s in cfg.get("sections") or []}
            | set((cfg.get("section_aliases") or {}).keys()))


SLOT_PREFIXES = ("role:", "model:")      # per-card slots (overview basics contract, 2026-12-04)


def images_dir(root: Path = ROOT) -> Path:
    """Where the pictures live under a root; every reader and writer goes through here
    (tests/conftest.py redirects the checkout's own, so a test run never touches it)."""
    return Path(root) / IMAGES


def load_manifest(programme: str, root: Path = ROOT) -> dict | None:
    path = images_dir(root) / programme / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# ---------- checks ----------

def snapshot_urls(html: str) -> set[str]:
    """Every picture/file reference in a snapshot (src, srcset, data-*, href), unescaped,
    compared exactly, so a prefix of a longer URL does not count."""
    out = set()
    for tag in BeautifulSoup(html, "html.parser").find_all(True):
        for attr, val in tag.attrs.items():
            if not isinstance(val, str) or not (attr in ("src", "href") or "srcset" in attr
                                                 or attr.startswith("data-")):
                continue
            parts = [p.strip().split()[0] for p in val.split(",") if p.strip()] if "srcset" in attr else [val]
            out.update(p.strip() for p in parts)
    return out


def _in_snapshot(url: str, refs: set[str]) -> bool:
    p = urlsplit(url)
    return url in refs or (p.netloc == "www.iu.de" and p.path in refs)   # iu.de uses /iu-logo.svg


UPLOAD_REQUIRED = ("slot", "file", "source", "sha256", "alt", "rights")


def entry_problems(e: dict, refs: set[str], folder: Path, known: set[str]) -> list[str]:
    name = e.get("file") or e.get("slot") or "?"
    origin = e.get("origin")
    upload = origin in ("upload", "generated")           # our own file: no host, no snapshot
    problems = [f"{name}: missing {key}" + (" (alt text)" if key == "alt" else "")
                for key in (UPLOAD_REQUIRED if upload else REQUIRED) if not e.get(key)]
    if e.get("slot") and e["slot"] not in known and not str(e["slot"]).startswith(SLOT_PREFIXES):
        problems.append(f"{name}: unknown slot {e['slot']!r}")
    url = e.get("source_url") or ""
    hosts = STOCK_HOSTS if origin == "pexels" else ALLOWED_HOSTS
    if not upload and urlsplit(url).netloc not in hosts:
        problems.append(f"{name}: host {urlsplit(url).netloc!r} not allowed")
    if origin == "generated" and not e.get("ai_generated"):
        problems.append(f"{name}: a generated picture must be marked ai_generated (KI-generiert label)")
    if not upload and origin != "pexels" and not _in_snapshot(url, refs):
        problems.append(f"{name}: source_url not found in snapshot {e.get('source_id')}")
    file = e.get("file") or ""
    if file and Path(file).name != file:
        problems.append(f"{name}: file must be a plain name, not a path")
    elif not file or not (folder / file).is_file():
        problems.append(f"{name}: file missing")
    elif e.get("sha256") and sha256((folder / file).read_bytes()) != e["sha256"]:
        problems.append(f"{name}: hash differs from manifest")
    if e.get("alt") and CLAIM_WORDS.search(e["alt"]):
        problems.append(f"{name}: alt text makes a claim ({CLAIM_WORDS.search(e['alt']).group(0)})")
    return problems


def _refs(root: Path, source_id: str, cache: dict) -> set[str]:
    if source_id not in cache:
        snap = root / "data" / "sources" / (source_id or "") / "snapshot.html"
        cache[source_id] = snapshot_urls(snap.read_text(encoding="utf-8")) if snap.is_file() else set()
    return cache[source_id]


def image_problems(manifest: dict, root: Path = ROOT) -> list[str]:
    """Every reused picture must name its source, come from an allowed host, appear in its
    snapshot, match its stored hash, and carry a factual alt text. Slots are unique; the logo
    slot exists only in the shared _site manifest. Fonts: allowed host, file and hash."""
    problems, cache = [], {}
    site = manifest.get("programme") == SITE
    known = {"logo"} if site else slots()
    folder = images_dir(root) / manifest.get("programme", "")
    seen = set()
    for e in manifest.get("images") or []:
        if e.get("slot") in seen:
            problems.append(f"{e.get('file')}: slot {e['slot']!r} used twice")
        seen.add(e.get("slot"))
        problems += entry_problems(e, _refs(root, e.get("source_id"), cache), folder, known)
    for e in manifest.get("fonts") or []:
        name = e.get("file") or "?"
        for key in ("file", "source_url", "sha256", "fetched_at", "rights", "weight"):
            if not e.get(key):
                problems.append(f"{name}: missing {key}")
        if urlsplit(e.get("source_url") or "").netloc not in ALLOWED_HOSTS:
            problems.append(f"{name}: host not allowed")
        f = folder / (e.get("file") or "")
        if not e.get("file") or Path(e["file"]).name != e["file"] or not f.is_file():
            problems.append(f"{name}: file missing")
        elif e.get("sha256") and sha256(f.read_bytes()) != e["sha256"]:
            problems.append(f"{name}: hash differs from manifest")
    return problems


RESOURCE_ATTRS = ("src", "srcset", "poster", "data", "action", "formaction", "srcdoc")
HREF_LOADS = {"base", "image", "use", "feimage", "script"}           # href that loads something
LINK_NOT_LOADS = {"canonical", "alternate", "author", "help", "license", "next", "prev", "search"}
CSS_URL = re.compile(r"""(?:url\(\s*['"]?|@import\s+['"]|image-set\(\s*['"])([^'")\s,]+)""", re.I)
REFRESH = re.compile(r"url\s*=\s*(\S+)", re.I)


def _external(value: str) -> bool:
    v = value.strip().lower()
    return v.startswith(("http://", "https://", "//"))


def external_refs(html: str) -> list[str]:
    """Everything the page would load from another host: scripts, styles, fonts, images,
    frames, forms, base/refresh redirects, SVG references. Plain <a href> links are
    navigation, not loads, and are not listed."""
    soup = BeautifulSoup(html, "html.parser")
    found = []
    for tag in soup.find_all(True):
        for attr in RESOURCE_ATTRS:
            val = tag.get(attr)
            if not val:
                continue
            if attr == "srcdoc":
                found += external_refs(val)
                continue
            parts = [p.strip().split()[0] for p in val.split(",") if p.strip()] if "srcset" in attr else [val]
            found += [p for p in parts if _external(p)]
        rel = {r.lower() for r in (tag.get("rel") or [])}
        for attr in ("href", "xlink:href"):
            val = tag.get(attr)
            if val and _external(val) and (tag.name in HREF_LOADS
                                           or (tag.name == "link" and not rel <= LINK_NOT_LOADS)):
                found.append(val)
        if tag.name == "meta" and (tag.get("http-equiv") or "").lower() == "refresh":
            m = REFRESH.search(tag.get("content") or "")
            if m and _external(m.group(1)):
                found.append(m.group(1))
        if tag.get("style"):
            found += [u for u in CSS_URL.findall(tag["style"]) if _external(u)]
    for style in soup.find_all("style"):
        found += [u for u in CSS_URL.findall(style.get_text()) if _external(u)]
    return found


LOGO_ALT = "IU Internationale Hochschule"


def page_design_problems(html: str) -> list[str]:
    """Rules from Stefan (2026-12-02, "Yes, both"):
    - the IU logo appears only together with the case-study banner (data-case-banner, "Fallstudie");
    - a button in the header is an outline (secondary) button to the SAME target as the one
      primary CTA (repeated up to 3×, 2026-12-03), never a second primary."""
    soup = BeautifulSoup(html, "html.parser")
    problems = []
    logos = [i for i in soup.find_all("img") if (i.get("alt") or "").strip() == LOGO_ALT]
    banner = soup.find(attrs={"data-case-banner": True})
    if logos and (banner is None or "Fallstudie" not in banner.get_text()):
        problems.append("IU logo shown without the case-study banner")
    hero = soup.find("section", attrs={"data-section": "hero"})
    if hero is not None and hero.find("img") is None and hero.select_one(".frame.no-photo") is None:
        problems.append("hero has neither a photo nor the no-photo frame (looks unfinished)")
    primary = soup.find_all(attrs={"data-cta": "primary"})
    targets = {b.get("href") for b in primary}
    target = targets.pop() if len(targets) == 1 else None     # the one target, repeated up to 3×
    for header in soup.find_all("header"):
        for b in header.find_all(["a", "button"]):
            if not b.get("data-cta"):
                continue
            classes = b.get("class") or []
            if b["data-cta"] == "primary":
                problems.append("header button is marked primary")
            elif "cta" in classes and "cta-secondary" not in classes:
                problems.append("header button has primary styling, needs the outline (cta-secondary) style")
            if b.get("href") != target:
                problems.append(f"header button must link to the same target as the primary CTA "
                                f"({target!r}), not {b.get('href')!r}")
    return problems


# ---------- generated template files ----------

def data_uri(path: Path) -> str:
    mime = MIME.get(path.suffix.lower(), "application/octet-stream")
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _jinja_str(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def assets_template(root: Path = ROOT) -> str:
    """Jinja file with the SITE assets (`logo`, `case_banner`), imported by
    templates/programme.html.j2. Committed, so it holds nothing a programme build changes:
    programme pictures are embedded at render time (pipeline/build/render.picture_slots,
    Control 2026-12-03: a build must never touch committed files)."""
    lines = ["{# GENERATED by `python -m pipeline.images.reuse write`. Do not edit by hand.",
             "   Source: data/images/_site/manifest.json. #}"]
    site = load_manifest(SITE, root) or {}
    logo = next((e for e in site.get("images") or [] if e.get("slot") == "logo"), None)
    logo_src = data_uri(images_dir(root) / SITE / logo["file"]) if logo else ""
    lines.append("{% set logo = " + _jinja_str(logo_src) + " %}")
    # The logo never appears without this banner (Stefan 2026-12-02): config/images.yaml
    # `case_banner` (moved from the removed tracking config, 2026-12-02).
    import yaml
    cfg = load_yaml(root / "config" / "images.yaml")
    lines.append("{% set case_banner = " + _jinja_str(cfg.get("case_banner") or "") + " %}")
    return "\n".join(lines) + "\n"


def picture_slots(programme: str | None, root: Path = ROOT) -> dict:
    """slot -> {src (data: URI), alt, ai} from data/images/<programme>/manifest.json, read at
    render time. No manifest or a missing file -> that slot has no picture."""
    m = load_manifest(programme or "", root) if programme else None
    out = {}
    for e in (m or {}).get("images") or []:
        f = images_dir(root) / programme / str(e.get("file") or "")
        if e.get("slot") and e.get("file") and f.is_file():
            out[e["slot"]] = {"src": data_uri(f), "alt": e.get("alt") or "",
                              "ai": bool(e.get("ai_generated"))}
    return out


def fonts_css(root: Path = ROOT) -> str:
    site = load_manifest(SITE, root) or {}
    out = ["/* GENERATED by `python -m pipeline.images.reuse write` from data/images/_site/.",
           "   Source Sans Pro (Adobe, SIL Open Font License 1.1). Sources: the manifest. */"]
    for e in site.get("fonts") or []:
        out.append("@font-face{font-family:\"Source Sans Pro\";font-style:normal;"
                   f"font-weight:{e['weight']};font-display:swap;"
                   f"src:url({data_uri(images_dir(root) / SITE / e['file'])}) format(\"woff2\")}}")
    return "\n".join(out) + "\n"


def write(root: Path = ROOT) -> None:
    (root / "templates" / "assets.j2").write_text(assets_template(root), encoding="utf-8")
    (root / "templates" / "fonts.css").write_text(fonts_css(root), encoding="utf-8")


# Downloads and manifests: pipeline/images/select.py (generated, reproducible).


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "write":
        write()
        print("wrote templates/assets.j2, templates/fonts.css")
    else:
        print("usage: python -m pipeline.images.reuse write   (selection: python -m pipeline.images.select --all)")
