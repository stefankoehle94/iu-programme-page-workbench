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
EXPLAIN_PATH = Path(__file__).resolve().parents[2] / "config" / "check_explanations.yaml"
BLOCK_TAGS = ["p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "div", "section", "article",
              "header", "footer", "td", "th", "dt", "dd", "summary", "nav", "ul", "ol", "form"]
VOWELS = "aeiouäöüy"
ONE_SYLLABLE_PAIRS = {"ei", "ie", "au", "eu", "äu", "ai", "ey", "ay", "aa", "ee", "oo"}


STATUSES = ("pass", "fail", "not_run")


@dataclass
class CheckResult:
    """One check's result. Contract shared with the build gates (Control, 2026-12-02):
    status is pass | fail | not_run; not_run (input missing) is never a pass."""
    name: str
    kind: str                      # "gate" or "score"
    passed: bool
    score: float | None = None
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    hits: list[str] = field(default_factory=list)   # exact page text to highlight
    status: str | None = None      # derived from passed when not given
    input: dict = field(default_factory=dict)       # what the check used, e.g. {"keywords": 0}
    checked: str = ""              # what and how many, in plain words

    def __post_init__(self):
        if self.status is None:
            self.status = "pass" if self.passed else "fail"
        if self.status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        if self.status == "not_run":
            self.passed = False
            if not (self.issues and self.issues[0].startswith("not run:")):
                self.issues = ["not run: input missing"] + list(self.issues)
        elif self.status == "fail":
            self.passed = False


def status(result) -> str:
    """'pass' | 'fail' | 'not_run' for a CheckResult (or anything with .status/.passed)."""
    st = getattr(result, "status", None)
    if st in STATUSES:
        return st
    return "pass" if getattr(result, "passed", False) else "fail"


def not_run(name: str, kind: str, missing: str, input: dict) -> CheckResult:
    """A check that could not run because its input is missing."""
    return CheckResult(name, kind, False, None, [f"not run: {missing}"], status="not_run",
                       input=input, checked=f"nothing: {missing}")


def to_report(result) -> dict:
    """The shared per-check report shape (text checks and build gates, report.json)."""
    inp = getattr(result, "input", {}) or {}
    return {"name": result.name, "status": status(result),
            "checked": getattr(result, "checked", "") or "",
            "input": ", ".join(f"{k}: {v}" for k, v in inp.items()) if isinstance(inp, dict)
            else str(inp),
            "issues": list(result.issues)}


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

def _page_texts(html: str) -> list[str]:
    """Visible body lines plus <title> and meta description: everything a text check reads."""
    soup = _soup(html)
    return [t for t in _body_lines(html) + [_title(soup), _meta(soup, "description") or ""] if t]


NO_TEXT = "no text on the page (body, title and meta description are empty)"


def check_du(html: str, rules: dict) -> CheckResult:
    """Fail on capitalised formal address mid-sentence; warn at a sentence start."""
    if not rules.get("formal_address"):
        return not_run("du", "gate", "no formal_address word list in config/text_rules.yaml",
                       {"formal_address": 0})
    words = "|".join(map(re.escape, rules["formal_address"]))
    pattern = re.compile(rf"(?<![\wäöüÄÖÜß])({words})(?![\wäöüÄÖÜß])")
    texts = _page_texts(html)
    if not texts:
        return not_run("du", "gate", NO_TEXT, {"text_lines": 0})
    issues, warnings, hits = [], [], []
    for line in (_protect_abbreviations(t, rules) for t in texts if t):
        for m in pattern.finditer(line):
            before = line[:m.start()].rstrip().rstrip(OPENERS).rstrip()
            at_start = before == "" or before[-1] in ".!?:"
            msg = f"'{m.group(1)}': {_snippet(line, m.start(), m.end())}"
            (warnings if at_start else issues).append(msg)
            if not at_start and m.group(1) not in hits:
                hits.append(m.group(1))
    return CheckResult("du", "gate", not issues, None, issues, warnings, hits,
                       input={"formal_address": len(rules["formal_address"]),
                              "text_lines": len([t for t in texts if t])},
                       checked=f"{len([t for t in texts if t])} text lines for "
                               f"{len(rules['formal_address'])} formal words (Sie, Ihr…)")


def check_one_primary_cta(html: str, rules: dict) -> CheckResult:
    """One primary next step: 1 to max_primary buttons marked primary, all with the same label
    and target (the user via Control, 2026-12-03: "Yes, same CTA up to 3×"). Never two
    different primary actions."""
    attr, value = rules["cta"]["attribute"], rules["cta"]["primary_value"]
    most = int(rules["cta"].get("max_primary", 1))
    links = _soup(html).find_all(["a", "button"])
    found = [t for t in links if t.get(attr) == value]
    labels = sorted({" ".join(t.get_text(" ").split()) for t in found})
    targets = sorted({t.get("href") or "" for t in found})
    issues = []
    if not found:
        issues.append("found 0 primary CTAs, need 1")
    elif len(found) > most:
        issues.append(f"found {len(found)} primary CTAs, at most {most} allowed")
    if len(labels) > 1:
        issues.append(f"primary CTAs have {len(labels)} different labels: {labels}; need one label")
    if len(targets) > 1:
        issues.append(f"primary CTAs have {len(targets)} different targets: {targets}; need one target")
    return CheckResult("one_primary_cta", "gate", not issues, None, issues,
                       input={"links_and_buttons": len(links), "marked_primary": len(found),
                              "labels": labels, "targets": targets, "max_primary": most},
                       checked=f"{len(links)} links/buttons, {len(found)} marked {attr}={value} "
                               f"(1–{most}, one label, one target)")


def _find_phrase(text: str, phrase: str) -> list[str]:
    """Whole-phrase, case-insensitive matches (as written in the page)."""
    body = r"\s+".join(map(re.escape, phrase.split()))
    return [m.group(0) for m in
            re.finditer(rf"(?<![\wäöüÄÖÜß]){body}(?![\wäöüÄÖÜß])", text, re.I)]


def check_pressure(html: str, rules: dict) -> CheckResult:
    """Pressure or banned phrases in visible text, <title> or meta description."""
    if not (rules.get("pressure_phrases") or rules.get("banned_phrases")):
        return not_run("no_pressure", "gate", "no pressure_phrases or banned_phrases in "
                       "config/text_rules.yaml", {"pressure_phrases": 0, "banned_phrases": 0})
    text = " ".join(_page_texts(html))
    if not text:
        return not_run("no_pressure", "gate", NO_TEXT, {"text_lines": 0})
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
    n = {k: len(rules.get(k) or []) for k in ("pressure_phrases", "banned_phrases",
                                               "warning_phrases")}
    return CheckResult("no_pressure", "gate", not issues, None, issues, warnings, hits,
                       input=n, checked=f"{sum(n.values())} phrases against the page text")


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


WORDS = re.compile(r"[A-Za-zÄÖÜäöüß]+")


def fixed_terms(programme_name: str, facts=(), glossary: dict | None = None,
                min_syllables: int = 4) -> set[str]:
    """Words the writer can't avoid (the user 2026-12-03: "Leave fixed terms out", option 2
    "Only fact values + glossary"): every word of the programme name, plus words of at least
    `min_syllables` syllables from a fact's VALUE or the glossary (preferred and use_instead
    terms). Words that are only in a quote or statement count normally: they are how we
    write. Sources: config/text_rules.yaml readability.fixed_terms_from; syllable floor:
    readability.fixed_terms_min_syllables. Lower case."""
    out = {w.lower() for w in WORDS.findall(programme_name or "")}
    texts = [str(f.get("value") or "") for f in facts or []]
    for key in ("preferred", "forbidden"):
        for e in (glossary or {}).get(key) or []:
            texts += [str(e.get("term") or ""), str(e.get("use_instead") or "")]
    out |= {w.lower() for t in texts for w in WORDS.findall(t) if count_syllables(w) >= min_syllables}
    return out


def _asw(words: list[str], rules: dict) -> tuple[float, int]:
    """Syllables per word over our own words: fixed terms (rules["fixed_terms"]) left out.
    Returns (asw, number of fixed words left out). All fixed → every word counts."""
    fixed = rules.get("fixed_terms") or set()
    own = [w for w in words if w.lower() not in fixed] or words
    return sum(count_syllables(w) for w in own) / len(own), len(words) - len(own)


def check_readability(html: str, rules: dict) -> CheckResult:
    """Flesch-Amstad: 180 − words/sentence − 58.5 × syllables/word, clamped 0–100.
    Syllables per word leave out fixed terms (rules["fixed_terms"], the user 2026-12-03);
    words per sentence count every word. The score with every word is reported too."""
    if (rules.get("readability") or {}).get("target_min") is None:
        return not_run("readability", "score", "no readability target_min in "
                       "config/text_rules.yaml", {"target_min": None})
    sentences = [s for line in _body_lines(html)
                 for s in re.split(r"[.!?]+", _protect_abbreviations(line, rules))]
    sentences = [re.findall(r"[A-Za-zÄÖÜäöüß]+", s) for s in sentences]
    sentences = [s for s in sentences if s]
    words = [w for s in sentences for w in s]
    if not words:
        return not_run("readability", "score", "no text on the page", {"words": 0})
    asl = len(words) / len(sentences)
    asw, fixed_n = _asw(words, rules)
    asw_all = sum(count_syllables(w) for w in words) / len(words)
    score = round(min(100.0, max(0.0, 180 - asl - 58.5 * asw)), 1)
    score_all = round(min(100.0, max(0.0, 180 - asl - 58.5 * asw_all)), 1)
    target = rules["readability"]["target_min"]
    issues = [] if score >= target else [f"readability {score} below target {target}"]
    return CheckResult("readability", "score", not issues, score, issues,
                       input={"words": len(words), "sentences": len(sentences),
                              "fixed_words": fixed_n, "score_all_words": score_all},
                       checked=f"{len(words)} words in {len(sentences)} sentences"
                               + (f"; {fixed_n} fixed terms left out of syllables per word "
                                  f"(with them: {score_all})" if fixed_n else ""))


def readability_reach(html: str, rules: dict) -> dict:
    """Can this text reach the Flesch-Amstad target by shorter sentences alone? At its own
    syllables per word (ASW, set by the subject's vocabulary: "Studiengebühren",
    "Lehrveranstaltungen") the target needs ASL = 180 − target − 58.5 × ASW words per sentence.
    Below readability.min_reachable_asl that is not a natural German sentence: out of reach,
    so the loop reports the numbers instead of spending rounds (Control 2026-12-03)."""
    cfg = rules.get("readability") or {}
    target, min_asl = cfg.get("target_min"), cfg.get("min_reachable_asl", 7)
    sentences = [s for line in _body_lines(html)
                 for s in re.split(r"[.!?]+", _protect_abbreviations(line, rules))]
    sentences = [s for s in (re.findall(r"[A-Za-zÄÖÜäöüß]+", x) for x in sentences) if s]
    words = [w for s in sentences for w in s]
    if target is None or not words:
        return {"reachable": True, "reason": "not measured"}
    asl = len(words) / len(sentences)
    asw, _ = _asw(words, rules)
    needed = round(180 - target - 58.5 * asw, 1)
    return {"reachable": needed >= min_asl, "target": target, "asl": round(asl, 1),
            "asw": round(asw, 2), "asl_needed": needed, "min_asl": min_asl}


def check_seo(html: str, rules: dict) -> CheckResult:
    """Five items × 20 points; see docs/seo_rules.md for sources."""
    soup, seo = _soup(html), rules.get("seo") or {}
    need = ("german_stopwords", "english_stopwords", "language", "points_per_item")
    if any(k not in seo for k in need):
        return not_run("seo", "score", "no complete seo block in config/text_rules.yaml "
                       f"(needs {', '.join(need)})", {"items": 0})
    if not (soup.find(["head", "title", "meta", "h1"]) or _body_lines(html)):
        return not_run("seo", "score", "page has no head and no body text", {"items": 0})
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
    return CheckResult("seo", "score", not issues, float(score), issues, warnings,
                       input={"items": 5, "points_per_item": seo["points_per_item"]},
                       checked="title, meta description, one h1, html lang, no noindex")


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
    forbidden = [e for e in glossary.get("forbidden") or [] if isinstance(e, dict) and e.get("term")]
    if not forbidden:
        return not_run("glossary", "gate", "the glossary has no forbidden terms "
                       "(docs/glossary.yaml)", {"forbidden_terms": 0})
    text = " ".join(_page_texts(html))
    if not text:
        return not_run("glossary", "gate", NO_TEXT, {"text_lines": 0})
    issues, hits = [], []
    for entry in forbidden:
        found = _find_phrase(text, entry["term"])
        if found:
            issues.append(f"forbidden term '{entry['term']}', use '{entry.get('use_instead', '')}'")
            hits += [f for f in dict.fromkeys(found) if f not in hits]
    return CheckResult("glossary", "gate", not issues, None, issues, [], hits,
                       input={"forbidden_terms": len(forbidden)},
                       checked=f"{len(forbidden)} forbidden terms against the page text")


def check_keywords(html: str, keywords: list[str]) -> CheckResult:
    """Score: is each brief keyword in title, h1, meta description and body text?"""
    if not keywords:
        return not_run("keywords", "score", "no keyword map for this page "
                       "(data/keywords/<slug>.json): no keyword research yet",
                       {"keywords": 0, "keyword_map": "missing"})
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
    return CheckResult("keywords", "score", ok, score, issues, [], hits,
                       input={"keywords": len(keywords)},
                       checked=f"{len(keywords)} keywords in title, h1, meta description, body: "
                               f"{found_count} of {4 * len(keywords)} places")


def _flesch(text: str, rules: dict) -> float | None:
    sentences = [re.findall(r"[A-Za-zÄÖÜäöüß]+", s)
                 for s in re.split(r"[.!?]+", _protect_abbreviations(text, rules))]
    sentences = [s for s in sentences if s]
    words = [w for s in sentences for w in s]
    if not words:
        return None
    asl = len(words) / len(sentences)
    asw, _ = _asw(words, rules)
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


# ---------- explanations (Stefan, 2026-12-02: every check explained in plain words) ----------

def load_explanations(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or EXPLAIN_PATH).read_text(encoding="utf-8")) or {}


def _numbers_text(result, rules: dict) -> str:
    if status(result) == "not_run":
        return "not run"
    if result.name == "readability" and result.score is not None:
        return (f"{result.score:.1f}, needed ≥ {rules['readability']['target_min']}"
                + (f" ({result.checked})" if result.checked else ""))
    if result.score is not None:
        return f"{result.score:.1f} of 100" + (f" ({result.checked})" if result.checked else "")
    found = f"{len(result.issues)} problem(s)" if result.issues else "no problems"
    return found + (f" in {result.checked}" if result.checked else "")


def explain(result, rules: dict | None = None, explanations: dict | None = None) -> dict:
    """Plain-words explanation of one result: label, what, how, threshold, numbers, missing.
    Raises KeyError for a check without an entry in config/check_explanations.yaml."""
    rules = rules or load_rules()
    entries = explanations if explanations is not None else load_explanations()
    if result.name not in entries:
        raise KeyError(f"no explanation for check {result.name!r} in config/check_explanations.yaml")
    e = entries[result.name]
    missing = ""
    if status(result) == "not_run":
        missing = (result.issues[0][len("not run:"):].strip() if result.issues else "input missing")
    return {"label": e["label"], "what": e["what"], "how": e["how"],
            "threshold": e["threshold"], "numbers": _numbers_text(result, rules),
            "missing": missing}
