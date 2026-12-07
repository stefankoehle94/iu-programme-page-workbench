"""Code-built blocks of the overview page (spec docs/superpowers/specs/2026-12-04-overview-page-basics-design.md
§4; contracts in docs/superpowers/plans/2026-12-04-overview-page-basics.md). Built from usable
facts only, never by a model: a block without facts is left out, never filled.

build_hero(facts)                  hero chips (degree · shortest duration · lowest regular price,
                                   or „0 € im …" when a model's funding fact says 0 €) and the
                                   proof strip (state recognition, rating, award)
build_model_cards(facts, links)    one card per study model (layer) with its live iu.de page
build_interactive(kind, facts)     the one interactive slot: finder | calculator | boxes
build_cost_time(facts, links)      the ONE cost & time table: model · time model · duration ·
                                   hours per week · regular price · start
build_role_cards(facts)            up to 3 career roles (career_roles)
build_contact(facts)               Studienberatung channels (contact_channels) or None
build_lead(facts)                  what the brochure holds (brochure_contents) or None
"""
from __future__ import annotations

import re

from pipeline.build.inputs import is_regular_price

INTERACTIVE_KINDS = ("finder", "calculator", "boxes")
MAX_ROLES = 3
MAX_BULLETS = 3
TRIAL_CONDITION = re.compile(r"\b(bis zu|bis zum|nicht|außer|ausgenommen|nur)\b", re.I)
# "1.234,50" (German thousands and decimal comma), "9,5", "9.5", "36"
NUM = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")


def _by_field(facts, field):
    return [f for f in facts or [] if f.get("field") == field]


def _num(text) -> float | None:
    m = NUM.search(str(text or ""))
    if not m:
        return None
    s = m.group(0)
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", s):      # German thousands separator
        s = s.replace(".", "")
    return float(s.replace(",", "."))


UNITS = (("monat", 1, "Monaten"), ("semester", 6, "Semestern"), ("jahr", 12, "Jahren"))


def _duration(value) -> tuple[float, float, str] | None:
    """'36 Monate (Vollzeit)' -> (36, 36, 'Monaten'); '7 Semester' -> (7, 42, 'Semestern');
    '3 Jahre' -> (3, 36, 'Jahren'); None when no number or no known unit."""
    n, v = _num(value), str(value or "").lower()
    for word, factor, dative in UNITS:
        if n is not None and word in v:
            return n, n * factor, dative
    return None


def _months(value) -> float | None:
    d = _duration(value)
    return d[1] if d else None


def _de(n: float) -> str:
    """36 -> '36', 199.9 -> '199,9' (German decimal comma)."""
    return str(int(n)) if n == int(n) else f"{n:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _short(value: str) -> str:
    return re.sub(r"\s*\([^)]*\)", "", str(value or "")).strip()


def _zero_euro(f) -> bool:
    """A funding fact that says the student pays 0 € („0€ für Studierende", „0,00 Euro")."""
    return bool(re.search(r"(?<![\d.,])0(?:,00)?\s?(?:€|Euro)", f"{f.get('quote') or ''} {f.get('value') or ''}"))


# ---------- layers (study models) ----------

def layers(facts) -> list[str]:
    """The programme's study models: study_models facts with a model, else the programme-level
    list split on commas (spec §10a.1: layer = study model)."""
    own = [f["model"] for f in _by_field(facts, "study_models") if f.get("model")]
    if not own:
        own = [m.strip() for f in _by_field(facts, "study_models") for m in str(f.get("value") or "").split(",")
               if m.strip()]
    own = sorted(dict.fromkeys(own))
    # a variant ("Fernstudium Vollzeit") is a bullet inside its layer's card, never a layer
    return [m for m in own if not any(m.startswith(o + " ") for o in own if o != m)]


def family(model: str | None, names) -> str | None:
    """The layer a (variant) model belongs to: itself, or the longest layer name it starts with."""
    if not model:
        return None
    hits = [n for n in names if model == n or model.startswith(n + " ")]
    return max(hits, key=len) if hits else None


# ---------- hero ----------

def build_hero(facts) -> dict:
    chips = []
    deg = _by_field(facts, "degree")
    if deg:
        chips.append({"label": "Abschluss", "value": str(deg[0]["value"]), "fact_ids": [deg[0]["id"]]})
    durs = [(d, f) for f in _by_field(facts, "duration") if (d := _duration(f.get("value")))]
    if durs:
        (n, _, unit), f = min(durs, key=lambda x: (x[0][1], x[1]["id"]))
        chips.append({"label": "Dauer", "value": f"ab {_de(n)} {unit}", "fact_ids": [f["id"]]})
    zero = [f for f in _by_field(facts, "funding") if f.get("model") and _zero_euro(f)]
    prices = [(p, f) for f in _by_field(facts, "price") if is_regular_price(f)
              and (p := _num(f.get("value"))) is not None]
    if zero:
        f = sorted(zero, key=lambda x: x["id"])[0]
        chips.append({"label": "Kosten", "value": f"0 € im {_dative(f['model'])}", "fact_ids": [f["id"]]})
    elif prices:
        p, f = min(prices, key=lambda x: (x[0], x[1]["id"]))
        chips.append({"label": "Kosten", "value": f"ab {_de(p)} € im Monat",
                      "fact_ids": [f["id"]]})
    proof = []
    for f in _by_field(facts, "state_recognition")[:1]:
        lab = _short(f["value"])
        proof.append({"kind": "recognition", "label": lab[:1].upper() + lab[1:], "fact_id": f["id"]})
    for f in _by_field(facts, "rating"):
        v = f.get("value") or {}
        if isinstance(v, dict) and v.get("score"):
            proof.append({"kind": "rating", "fact_id": f["id"],
                          "label": f"{v['score']} von {v.get('scale') or '5'}"
                                   + (f" · {v['label']}" if v.get("label") else "")})
    for f in _by_field(facts, "award"):
        v = f.get("value") or {}
        if isinstance(v, dict) and v.get("name"):
            year = str(v.get("year") or "")
            proof.append({"kind": "award", "fact_id": f["id"],
                          "label": v["name"] + (f" {year}" if year and year not in v["name"] else "")})
    note = _trial_note(facts)
    return {"chips": chips, "proof": proof, **({"note": note} if note else {})}


def _trial_note(facts) -> dict | None:
    """The small line under the hero buttons, only from a trial-month fact that names its study
    model, a number of months and that it costs nothing or binds to nothing; else no line."""
    for f in sorted(_by_field(facts, "trial_month"), key=lambda x: x["id"]):
        value, model = str(f.get("value") or ""), f.get("model")
        # number and word must stand together, and a value with a condition makes no line
        offer = re.search(r"\b(\d+)\s+Monate?\s+(?:lang\s+)?(unverbindlich|kostenlos)\b", value, re.I)
        if model and offer and not TRIAL_CONDITION.search(value):
            n = offer.group(1)
            return {"text": f"{model}: {n} {'Monat' if n == '1' else 'Monate'} "
                            f"{offer.group(2).lower()} testen", "fact_id": f["id"]}
    return None


def _dative(model: str) -> str:
    """'Duales Studium' -> 'Dualen Studium' (adjective + neuter noun after „im")."""
    words = str(model).split()
    if len(words) >= 2 and words[0].endswith("es"):
        words[0] = words[0][:-2] + "en"
    return " ".join(words)


# ---------- model cards ----------

def _model_facts(facts, model, names, field):
    return [f for f in _by_field(facts, field) if family(f.get("model"), names) == model]


def all_models_for(facts, field: str, model: str, names=()) -> list[dict]:
    """The all-models facts of a field that still hold for this study model. Only a fact Facts
    resolved per model counts: it is marked superseded_for the models (or variants, compared
    by family) that have their own value (rule model_specific, 2026-12-05); a plain all-models
    fact keeps its old place, so existing pages don't change."""
    out = []
    for f in _by_field(facts, field):
        sup = f.get("superseded_for") or []
        if f.get("model") or not sup:
            continue
        if model in sup or model in {family(x, names) for x in sup}:
            continue
        out.append(f)
    return sorted(out, key=lambda x: x["id"])


def model_values(facts, model, names, field) -> list[dict]:
    """A study model's own facts for a field; without any, the all-models ones that hold for it."""
    return _model_facts(facts, model, names, field) or all_models_for(facts, field, model, names)


def build_model_cards(facts, links: dict) -> list[dict]:
    names = layers(facts)
    cards = []
    for m in names:
        what = _model_facts(facts, m, names, "learning_method")
        who = _model_facts(facts, m, names, "target_group")
        bullets, bullet_ids, ids = [], [], [f["id"] for f in what[:1] + who[:1]]
        for field in ("duration", "study_start", "funding"):
            for f in sorted(model_values(facts, m, names, field), key=lambda x: x["id"]):
                if len(bullets) >= MAX_BULLETS:
                    break
                rest = f["model"][len(m):].strip() if f.get("model") else ""
                bullets.append(f"{rest}: {f['value']}" if rest else str(f["value"]))
                bullet_ids.append(f["id"])
                ids.append(f["id"])
        sm = [f for f in _by_field(facts, "study_models") if f.get("model") == m]
        href = links.get(m) or ""
        cards.append({"model": m, "href": href if href.startswith("https://") else "", "what": str(what[0]["value"]) if what else "",
                      "who": str(who[0]["value"]) if who else "", "bullets": bullets, "image": None,
                      "fact_ids": [x["id"] for x in sm[:1]] + ids,
                      # for the judge: which fact each shown value comes from
                      "what_id": what[0]["id"] if what else None,
                      "who_id": who[0]["id"] if who else None, "bullet_ids": bullet_ids})
    return cards


# ---------- cost & time ----------

def build_cost_time(facts, links: dict | None = None) -> dict:
    names = layers(facts)
    rows: dict = {}

    def row(model_str):
        fam = family(model_str, names) or model_str
        key = model_str
        if key not in rows:
            rows[key] = {"model": fam, "time_model": model_str[len(fam):].strip() if model_str.startswith(fam) else "",
                         "duration": None, "weekly_hours": None, "price": None, "start": None, "fact_ids": []}
        return rows[key]

    def cell(f):
        return {"value": str(f["value"]), "fact_id": f["id"]}

    for field, col in (("price", "price"), ("duration", "duration"), ("weekly_hours", "weekly_hours")):
        for f in sorted(_by_field(facts, field), key=lambda x: x["id"]):
            if not f.get("model") or (field == "price" and not is_regular_price(f)):
                continue
            r = row(f["model"])
            if r[col] is None:
                r[col] = cell(f)
    # a model without its own value: the all-models fact that still holds for it (superseded_for)
    for m in names:
        mine = [r for r in rows.values() if r["model"] == m]
        for field, col in (("duration", "duration"), ("weekly_hours", "weekly_hours"), ("price", "price")):
            if any(r[col] for r in mine):
                continue
            general = [f for f in all_models_for(facts, field, m, names)
                       if field != "price" or is_regular_price(f)]
            if not general:
                continue
            for r in mine or [row(m)]:
                r[col] = cell(general[0])
            mine = [r for r in rows.values() if r["model"] == m]
    for r in rows.values():                      # a model's start applies to each of its rows
        st = [f for f in _by_field(facts, "study_start") if family(f.get("model"), names) == r["model"]]
        if st:
            r["start"] = cell(sorted(st, key=lambda x: x["id"])[0])
        r["fact_ids"] = [c["fact_id"] for c in (r["duration"], r["weekly_hours"], r["price"], r["start"]) if c]
    order = {m: i for i, m in enumerate(names)}
    return {"rows": sorted(rows.values(), key=lambda r: (order.get(r["model"], 99), r["time_model"]))}


def table_rows(cost_time: dict) -> list[dict]:
    """The cost & time table as the flat section rows the gates, the judge and fact_once read."""
    labels = {"duration": "Dauer", "weekly_hours": "Stunden pro Woche", "price": "Regulärer Preis pro Monat",
              "start": "Start"}
    out, seen = [], set()
    for r in cost_time.get("rows") or []:
        name = f"{r['model']} {r['time_model']}".strip()
        for col, label in labels.items():
            c = r.get(col)
            if c and c["fact_id"] not in seen:     # a model's start shows on each row, judged once
                seen.add(c["fact_id"])
                out.append({"model": name, "field": "study_start" if col == "start" else col,
                            "label": label, "value": c["value"], "fact_id": c["fact_id"]})
    return out


# ---------- interactive slot ----------

def _question(qid, text, options, fact_ids):
    sets = {tuple(sorted(o["models"])) for o in options}
    if len(options) < 2 or len(sets) < 2 or not fact_ids:
        return None                              # a question that doesn't split models is noise
    return {"id": qid, "text": text, "options": options, "fact_ids": fact_ids}


def _finder(facts, cfg: dict | None = None) -> list[dict]:
    """Questions from config build.yaml finder.questions. A model belongs to an option only
    through an explicit fact (field + word); a question is asked only when EVERY study model
    is in some option (a missing fact is a gap, never a „no") and the options split them."""
    names = layers(facts)
    if len(names) < 2:
        return []
    if cfg is None:
        from pipeline.build.inputs import load_build_config
        cfg = load_build_config()
    qs = []
    for spec in (cfg.get("finder") or {}).get("questions") or []:
        options, ids = [], []
        if spec.get("from_values"):                 # one option per value of this field
            by_val: dict = {}
            for f in _by_field(facts, spec["from_values"]):
                fam = family(f.get("model"), names)
                if fam:
                    by_val.setdefault(str(f["value"]), set()).add(fam)
                    ids.append(f["id"])
            options = [{"label": k, "models": sorted(v)} for k, v in by_val.items()]
        else:
            for opt in spec.get("options") or []:
                models = set()
                for f in facts or []:
                    text = f"{f.get('quote') or ''} {f.get('value') or ''}".lower()
                    if f.get("field") in (opt.get("fields") or []) and any(w.lower() in text for w in opt.get("words") or []):
                        fam = family(f.get("model"), names)
                        hit = [fam] if fam else (names if not f.get("model") else [])
                        models |= set(hit)
                        ids.append(f["id"])
                options.append({"label": opt["label"], "models": sorted(models)})
        covered = set().union(*[set(o["models"]) for o in options]) if options else set()
        if covered >= set(names):
            q = _question(spec["id"], spec["text"], options, list(dict.fromkeys(ids)))
            if q:
                qs.append(q)
    return qs


def build_interactive(kind: str, facts, cfg: dict | None = None, preset: dict | None = None) -> dict:
    if kind not in INTERACTIVE_KINDS:
        raise ValueError(f"interactive kind {kind!r}: allowed {', '.join(INTERACTIVE_KINDS)}")
    out = {"kind": kind, "questions": _finder(facts, cfg) if kind == "finder" else []}
    if kind == "calculator":
        rows = []
        for r in build_cost_time(facts)["rows"]:
            if r["price"] and r["duration"]:
                months = _months(r["duration"]["value"])
                price = _num(r["price"]["value"])
                if months and price is not None:
                    rows.append({"label": f"{r['model']} {r['time_model']}".strip(), "price": price,
                                 "months": int(months), "fact_ids": [r["price"]["fact_id"], r["duration"]["fact_id"]]})
        out["rows"] = rows
    if preset is not None:
        out["preset"] = preset               # stored only; rendering ignores it until resolve uses it
    return out


# ---------- the judge reads every code-built value; a rejected one leaves its block ----------

def block_values(page: dict) -> list[tuple[str, str, dict]]:
    """(judge id, where, entry{fact_id, field, label, model, value}) for each value a block shows."""
    out = []

    def add(prefix, where, fid, label, value, model=None):
        if fid and str(value or "").strip():
            out.append((f"{prefix}:{fid}", where, {"fact_id": fid, "field": label, "label": label,
                                                   "model": model, "value": str(value)}))
    hero = page.get("hero") or {}
    for c in hero.get("chips") or []:
        for fid in c.get("fact_ids") or []:
            add("chip", "hero", fid, c["label"], c["value"])
    for p in hero.get("proof") or []:
        add("proof", "hero", p.get("fact_id"), p["kind"], p["label"])
    note = hero.get("note") or {}
    add("note", "hero", note.get("fact_id"), "trial_month", note.get("text"))
    for r in page.get("role_cards") or []:
        for fid in r.get("fact_ids") or []:
            add("role", "why", fid, r["role"], f"{r['role']}: {r['text']}")
    for c in page.get("model_cards") or []:
        add("card", "models", c.get("what_id"), "Was es ist", c.get("what"), c["model"])
        add("card", "models", c.get("who_id"), "Für wen", c.get("who"), c["model"])
        for fid, b in zip(c.get("bullet_ids") or [], c.get("bullets") or []):
            add("card", "models", fid, "Eckdaten", b, c["model"])
    for key, where, text in (("lead", "lead", lambda b: "; ".join(b["contents"])),
                             ("contact", "contact", lambda b: "; ".join(x["label"] for x in b["channels"]))):
        b = page.get(key)
        if b:
            for fid in b.get("fact_ids") or []:
                add(key, where, fid, key, text(b))
    # judge ids are unique: one entry per id (a fact shown twice is judged once)
    seen, uniq = set(), []
    for vid, where, e in out:
        if vid not in seen:
            seen.add(vid)
            uniq.append((vid, where, e))
    return uniq


def _drop_rejected_tool(inter: dict | None, rejected: set) -> None:
    """One interactive block (finder questions, calculator rows): rejected facts leave it."""
    if inter:
        inter["questions"] = [q for q in inter.get("questions") or [] if not set(q.get("fact_ids") or []) & rejected]
        if "rows" in inter:
            inter["rows"] = [r for r in inter["rows"] if not set(r.get("fact_ids") or []) & rejected]


def drop_rejected_variants(page: dict, rejected: set) -> None:
    """The same for every copy of the tool block inside page["variants"] (each interest's
    alternative and each test arm), so resolve() can never bring back a rejected value."""
    slot = ((page.get("variants") or {}).get("slots") or {}).get("slot_tool") or {}
    for alt in (slot.get("alternatives") or {}).values():
        _drop_rejected_tool((alt or {}).get("block"), rejected)
    for block in (slot.get("arm_blocks") or {}).values():
        _drop_rejected_tool(block, rejected)


def drop_rejected(page: dict, rejected: set) -> None:
    """Take every value whose fact the judge rejected out of the blocks (in place)."""
    hero = page.get("hero")
    if hero:
        hero["chips"] = [c for c in hero.get("chips") or [] if not set(c.get("fact_ids") or []) & rejected]
        hero["proof"] = [p for p in hero.get("proof") or [] if p.get("fact_id") not in rejected]
        if (hero.get("note") or {}).get("fact_id") in rejected:
            del hero["note"]
    if "role_cards" in page:
        page["role_cards"] = [r for r in page["role_cards"] if not set(r.get("fact_ids") or []) & rejected]
    for c in page.get("model_cards") or []:
        if c.get("what_id") in rejected:
            c["what"], c["what_id"] = "", None
        if c.get("who_id") in rejected:
            c["who"], c["who_id"] = "", None
        keep = [(i, b) for i, b in zip(c.get("bullet_ids") or [], c.get("bullets") or []) if i not in rejected]
        c["bullet_ids"], c["bullets"] = [i for i, _ in keep], [b for _, b in keep]
        c["fact_ids"] = [i for i in c.get("fact_ids") or [] if i not in rejected]
    for key in ("lead", "contact"):
        if page.get(key) and set(page[key].get("fact_ids") or []) & rejected:
            page[key] = None
    _drop_rejected_tool(page.get("interactive"), rejected)
    ct = page.get("cost_time") or {}
    for r in ct.get("rows") or []:
        for col in ("duration", "weekly_hours", "price", "start"):
            if r.get(col) and r[col]["fact_id"] in rejected:
                r[col] = None
        r["fact_ids"] = [i for i in r.get("fact_ids") or [] if i not in rejected]
    if ct.get("rows"):                     # a row with no value left is no row
        ct["rows"] = [r for r in ct["rows"] if any(r.get(c) for c in ("duration", "weekly_hours", "price"))]


def set_blocks(page: dict, facts, build_cfg: dict, kind: str) -> None:
    """All code-built blocks of a basics page, from usable facts only (in place)."""
    links = page.get("model_links") or {}
    hero = page.setdefault("hero", {})
    hero.update(build_hero(facts))
    page["model_cards"] = build_model_cards(facts, links)
    page["interactive"] = build_interactive(kind, facts, build_cfg)
    page["cost_time"] = build_cost_time(facts, links)
    page["role_cards"] = build_role_cards(facts)
    page["lead"] = build_lead(facts)
    page["contact"] = build_contact(facts)


# ---------- pictures ----------

def image_log(programme: str, root) -> list[dict]:
    """The pictures the images step chose for this programme, each with whether the selection
    log says why (gate images_logged): [{slot, source_url, logged, why}]."""
    import json
    from pathlib import Path
    from pipeline.images.reuse import images_dir
    d = images_dir(root) / programme
    mf = d / "manifest.json"
    if not mf.exists():
        return []
    manifest = json.loads(mf.read_text(encoding="utf-8"))
    lp = d / "selection_log.json"
    log = json.loads(lp.read_text(encoding="utf-8")) if lp.exists() else {}
    kept = {c.get("source_url"): c for c in log.get("candidates") or [] if c.get("kept")}
    fallback = {x.get("slot") for x in log.get("fallbacks") or [] if isinstance(x, dict)}
    out = []
    for e in manifest.get("images") or []:
        c = kept.get(e.get("source_url"))
        logged = c is not None or e.get("slot") in fallback
        out.append({"slot": e.get("slot"), "source_url": e.get("source_url"), "logged": logged,
                    "why": (c or {}).get("reason") or (c or {}).get("slot_hint") or e.get("pool_reason")})
    return out


def attach_images(page: dict, images: list[dict]) -> None:
    """Cards name their picture slot when the images step filled it (contract: image str|None)."""
    have = {e["slot"] for e in images}
    page["images"] = images
    for i, r in enumerate(page.get("role_cards") or [], 1):
        r["image"] = f"role:{i}" if f"role:{i}" in have else None
    for c in page.get("model_cards") or []:
        c["image"] = f"model:{c['model']}" if f"model:{c['model']}" in have else None


# ---------- roles, contact, lead ----------

def build_role_cards(facts) -> list[dict]:
    cards, seen = [], set()
    for f in _by_field(facts, "career_roles"):
        v = f.get("value") or {}
        if not isinstance(v, dict) or not v.get("role") or v["role"] in seen:
            continue
        seen.add(v["role"])
        cards.append({"role": v["role"], "text": v.get("description") or "", "image": None, "fact_ids": [f["id"]]})
    return cards[:MAX_ROLES]


def build_contact(facts) -> dict | None:
    fs = [f for f in _by_field(facts, "contact_channels") if isinstance(f.get("value"), list) and f["value"]]
    if not fs:
        return None
    return {"channels": [dict(c) for c in fs[0]["value"] if isinstance(c, dict) and c.get("label")],
            "fact_ids": [fs[0]["id"]]}


def build_lead(facts) -> dict | None:
    fs = [f for f in _by_field(facts, "brochure_contents") if isinstance(f.get("value"), list) and f["value"]]
    if not fs:
        return None
    return {"contents": [str(x) for x in fs[0]["value"]], "fact_ids": [fs[0]["id"]]}
