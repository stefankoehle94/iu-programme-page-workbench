"""Text checks that need no facts (Handover §3.3, §3.4): Du, one CTA, no pressure,
readability, SEO basics. Word lists and thresholds come from config/text_rules.yaml.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

RULES_PATH = Path(__file__).resolve().parents[2] / "config" / "text_rules.yaml"
BLOCK_TAGS = ["p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "div", "section", "article",
              "header", "footer", "td", "th", "dt", "dd", "summary", "nav", "ul", "ol", "form"]
VOWELS = "aeiouäöüy"
ONE_SYLLABLE_PAIRS = {"ei", "ie", "au", "eu", "äu", "ai", "ey", "ay", "aa", "ee", "oo"}


@dataclass
class CheckResult:
    name: str
    kind: str                      # "gate" or "score"
    passed: bool
    score: float | None = None
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    hits: list[str] = field(default_factory=list)   # exact page text to highlight


def load_rules(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or RULES_PATH).read_text(encoding="utf-8"))


# ---------- helpers ----------

def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def _body_lines(html: str) -> list[str]:
    """Visible body text, one line per block element (no script/style, no <head>)."""
    soup = _soup(html)
    for tag in soup(["script", "style", "noscript", "template", "head"]):
        tag.decompose()
    for tag in soup.find_all(BLOCK_TAGS):
        tag.insert_before("\n")
        tag.insert_after("\n")
    root = soup.body or soup
    lines = (re.sub(r"\s+", " ", line).strip() for line in root.get_text("").splitlines())
    return [line for line in lines if line]


def _protect_abbreviations(text: str, rules: dict) -> str:
    """'z. B.' -> 'zB' so abbreviation dots don't end a sentence."""
    for abbr in rules.get("abbreviations") or []:
        pattern = r"\s*".join(re.escape(part) for part in abbr.split())
        text = re.sub(rf"(?<![\wäöüÄÖÜß]){pattern}", abbr.replace(".", "").replace(" ", ""), text)
    return text


OPENERS = "\"'„“‚‘»«(["


def _title(soup: BeautifulSoup) -> str:
    return soup.title.get_text(" ", strip=True) if soup.title else ""


def _meta(soup: BeautifulSoup, name: str) -> str | None:
    tag = soup.find("meta", attrs={"name": re.compile(f"^{name}$", re.I)})
    return tag.get("content", "") if tag else None


def _snippet(text: str, start: int, end: int, width: int = 25) -> str:
    return "…" + text[max(0, start - width):end + width] + "…"


# ---------- gates ----------

def check_du(html: str, rules: dict) -> CheckResult:
    """Fail on capitalised formal address mid-sentence; warn at a sentence start."""
    words = "|".join(map(re.escape, rules["formal_address"]))
    pattern = re.compile(rf"(?<![\wäöüÄÖÜß])({words})(?![\wäöüÄÖÜß])")
    soup = _soup(html)
    texts = _body_lines(html) + [_title(soup), _meta(soup, "description") or ""]
    issues, warnings, hits = [], [], []
    for line in (_protect_abbreviations(t, rules) for t in texts if t):
        for m in pattern.finditer(line):
            before = line[:m.start()].rstrip().rstrip(OPENERS).rstrip()
            at_start = before == "" or before[-1] in ".!?:"
            msg = f"'{m.group(1)}': {_snippet(line, m.start(), m.end())}"
            (warnings if at_start else issues).append(msg)
            if not at_start and m.group(1) not in hits:
                hits.append(m.group(1))
    return CheckResult("du", "gate", not issues, None, issues, warnings, hits)


def check_one_primary_cta(html: str, rules: dict) -> CheckResult:
    attr, value = rules["cta"]["attribute"], rules["cta"]["primary_value"]
    found = [t for t in _soup(html).find_all(["a", "button"]) if t.get(attr) == value]
    issues = [] if len(found) == 1 else [f"found {len(found)} primary CTAs, need exactly 1"]
    return CheckResult("one_primary_cta", "gate", not issues, None, issues)


def _find_phrase(text: str, phrase: str) -> list[str]:
    """Whole-phrase, case-insensitive matches (as written in the page)."""
    body = r"\s+".join(map(re.escape, phrase.split()))
    return [m.group(0) for m in
            re.finditer(rf"(?<![\wäöüÄÖÜß]){body}(?![\wäöüÄÖÜß])", text, re.I)]


def check_pressure(html: str, rules: dict) -> CheckResult:
    """Pressure or banned phrases in visible text, <title> or meta description."""
    soup = _soup(html)
    text = " ".join(_body_lines(html) + [_title(soup), _meta(soup, "description") or ""])
    issues, warnings, hits = [], [], []
    for kind in ("pressure_phrases", "banned_phrases", "warning_phrases"):
        for phrase in rules.get(kind) or []:
            found = _find_phrase(text, phrase)
            if not found:
                continue
            if kind == "warning_phrases":
                warnings.append(f"check in context: '{phrase}'")
            else:
                issues.append(f"{kind[:-1].replace('_', ' ')}: '{phrase}'")
            for f in found:
                if f not in hits:
                    hits.append(f)
    return CheckResult("no_pressure", "gate", not issues, None, issues, warnings, hits)


# ---------- scores ----------

def count_syllables(word: str) -> int:
    """German syllables ≈ vowel groups; only listed pairs merge into one syllable."""
    w = word.lower()
    count, i = 0, 0
    while i < len(w):
        if w[i] in VOWELS:
            count += 1
            if i + 1 < len(w) and w[i:i + 2] in ONE_SYLLABLE_PAIRS:
                i += 1
        i += 1
    return max(count, 1) if re.search(r"[a-zäöüß]", w) else 0


def check_readability(html: str, rules: dict) -> CheckResult:
    """Flesch-Amstad: 180 − words/sentence − 58.5 × syllables/word, clamped 0–100."""
    sentences = [s for line in _body_lines(html)
                 for s in re.split(r"[.!?]+", _protect_abbreviations(line, rules))]
    sentences = [re.findall(r"[A-Za-zÄÖÜäöüß]+", s) for s in sentences]
    sentences = [s for s in sentences if s]
    words = [w for s in sentences for w in s]
    if not words:
        return CheckResult("readability", "score", False, 0.0, ["no text"])
    asl = len(words) / len(sentences)
    asw = sum(count_syllables(w) for w in words) / len(words)
    score = round(min(100.0, max(0.0, 180 - asl - 58.5 * asw)), 1)
    target = rules["readability"]["target_min"]
    issues = [] if score >= target else [f"readability {score} below target {target}"]
    return CheckResult("readability", "score", not issues, score, issues)


def check_seo(html: str, rules: dict) -> CheckResult:
    """Five items × 20 points; see docs/seo_rules.md for sources."""
    soup, seo = _soup(html), rules["seo"]
    german_words, english_words = set(seo["german_stopwords"]), set(seo["english_stopwords"])
    issues, warnings = [], []
    if not _title(soup):
        issues.append("title missing or empty")
    desc = _meta(soup, "description")
    if not desc:
        issues.append("meta description missing")
    else:
        tokens = re.findall(r"[a-zäöüß]+", desc.lower())
        german = sum(t in german_words or bool(re.search("[äöüß]", t)) for t in tokens)
        english = sum(t in english_words for t in tokens)
        if english > german:
            issues.append(f"meta description does not look German: '{desc[:60]}'")
        elif german == 0:
            warnings.append(f"meta description language unclear: '{desc[:60]}'")
    h1 = len(soup.find_all("h1"))
    if h1 != 1:
        issues.append(f"found {h1} h1, need exactly 1")
    lang = (soup.html.get("lang", "") if soup.html else "").lower()
    if not lang.startswith(seo["language"]):
        issues.append(f"html lang is '{lang}', need '{seo['language']}'")
    for name in ("robots", "googlebot"):
        if "noindex" in (_meta(soup, name) or "").lower():
            issues.append(f"noindex set in meta {name}")
            break
    score = 100 - seo["points_per_item"] * len(issues)
    return CheckResult("seo", "score", not issues, float(score), issues, warnings)


def run_text_checks(html: str, rules: dict | None = None) -> list[CheckResult]:
    rules = rules or load_rules()
    return [check_du(html, rules), check_one_primary_cta(html, rules),
            check_pressure(html, rules), check_readability(html, rules),
            check_seo(html, rules)]


# ---------- v2: glossary, keywords, paragraph readability ----------

GLOSSARY_PATH = Path(__file__).resolve().parents[2] / "docs" / "glossary.yaml"


def load_glossary(path: Path | None = None) -> dict:
    data = yaml.safe_load(Path(path or GLOSSARY_PATH).read_text(encoding="utf-8")) or {}
    data.setdefault("preferred", [])
    data.setdefault("forbidden", [])
    return data


def check_glossary(html: str, glossary: dict) -> CheckResult:
    """Gate: forbidden glossary terms in visible text, title or meta description."""
    soup = _soup(html)
    text = " ".join(_body_lines(html) + [_title(soup), _meta(soup, "description") or ""])
    issues, hits = [], []
    for entry in glossary.get("forbidden") or []:
        found = _find_phrase(text, entry["term"])
        if found:
            issues.append(f"forbidden term '{entry['term']}', use '{entry.get('use_instead', '')}'")
            hits += [f for f in dict.fromkeys(found) if f not in hits]
    return CheckResult("glossary", "gate", not issues, None, issues, [], hits)


def check_keywords(html: str, keywords: list[str]) -> CheckResult:
    """Score: is each brief keyword in title, h1, meta description and body text?"""
    if not keywords:
        return CheckResult("keywords", "score", True, None, [], ["no keyword brief"])
    soup = _soup(html)
    h1 = " ".join(t.get_text(" ", strip=True) for t in soup.find_all("h1"))
    for tag in soup.find_all("h1"):
        tag.decompose()
    places = {"title": _title(soup), "h1": h1,
              "meta description": _meta(soup, "description") or "",
              "body": " ".join(_body_lines(str(soup)))}
    found_count, issues, hits, ok = 0, [], [], True
    for kw in keywords:
        here = {p: kw.lower() in t.lower() for p, t in places.items()}
        found_count += sum(here.values())
        issues += [f"keyword '{kw}' missing in {p}" for p, v in here.items() if not v]
        if not ((here["title"] or here["h1"]) and here["body"]):
            ok = False
        m = re.search(re.escape(kw), places["body"], re.I)
        if m and m.group(0) not in hits:
            hits.append(m.group(0))
    score = round(100 * found_count / (4 * len(keywords)), 1)
    return CheckResult("keywords", "score", ok, score, issues, [], hits)


def _flesch(text: str, rules: dict) -> float | None:
    sentences = [re.findall(r"[A-Za-zÄÖÜäöüß]+", s)
                 for s in re.split(r"[.!?]+", _protect_abbreviations(text, rules))]
    sentences = [s for s in sentences if s]
    words = [w for s in sentences for w in s]
    if not words:
        return None
    asl = len(words) / len(sentences)
    asw = sum(count_syllables(w) for w in words) / len(words)
    return round(min(100.0, max(0.0, 180 - asl - 58.5 * asw)), 1)


def paragraph_readability(html: str, rules: dict) -> list[dict]:
    """Flesch-Amstad per <p> with at least 5 words."""
    out = []
    for p in _soup(html).find_all("p"):
        text = re.sub(r"\s+", " ", p.get_text(" ")).strip()
        if len(re.findall(r"[A-Za-zÄÖÜäöüß]+", text)) < 5:
            continue
        out.append({"text": text, "score": _flesch(text, rules)})
    return out
