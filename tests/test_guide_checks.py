"""Guideline update A–E (the user, 2026-12-04: "Yes, send all"; plan
docs/superpowers/plans/2026-12-04-guideline-update.md). Every countable rule has a check with a
planted error and a known-good case. Control's call 2026-12-04: C5 may repeat ONE table/block
value in the lead sentence (fact_once allows exactly that); C6 counts a code-built block as the
section's hard fact and applies to prose paragraphs of why, why_iu, admission, content,
recognition and FAQ answers."""
import copy
from pathlib import Path

from bs4 import BeautifulSoup

from pipeline.build import guide_checks as G
from pipeline.build.basics_checks import check_fact_once
from pipeline.build.gates import status
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx
from tests.test_basics_images_lead import contract_facts
from tests.test_basics_prompts import basics_page
from pipeline.util import read_yaml

ROOT = Path(__file__).resolve().parent.parent
CFG = fx.real_build_cfg()
RULES = read_yaml(ROOT / "config/text_rules.yaml")


def dated(fs, day="2026-11-20"):
    out = copy.deepcopy(fs)
    for i, x in enumerate(out):
        x["source"] = {"retrieved_at": ("2026-10-02" if i % 2 else day) + "T10:00:00Z"}
    return out


def page_html(fs=None, mutate=None):
    fs = fs or dated(contract_facts())
    page = basics_page(fs)
    if mutate:
        mutate(page)
    return page, render(page), {x["id"]: x for x in fs}


def soup_of(html):
    return BeautifulSoup(html, "html.parser")


# ---------- S3: Stand der Angaben ----------

def test_stand_line_names_month_year_of_the_newest_cited_fact_and_iu():
    page, html, by_id = page_html()
    line = soup_of(html).find(attrs={"data-stand": True}).get_text(" ", strip=True)
    assert line == "Stand der Angaben: November 2026 · IU Internationale Hochschule"
    assert status(G.check_stand_line(html, by_id, CFG)) == "pass"


def test_plant_a_wrong_month_or_a_person_name_fails_the_stand_line():
    page, html, by_id = page_html()
    bad = html.replace("Stand der Angaben: November 2026", "Stand der Angaben: Dezember 2026")
    assert status(G.check_stand_line(bad, by_id, CFG)) == "fail"
    bad = html.replace("· IU Internationale Hochschule", "· geprüft von Max Muster")
    assert status(G.check_stand_line(bad, by_id, CFG)) == "fail"


def test_no_dated_fact_is_not_run():
    page, html, _ = page_html(contract_facts())
    assert soup_of(html).find(attrs={"data-stand": True}) is None
    assert status(G.check_stand_line(html, {x["id"]: x for x in contract_facts()}, CFG)) == "not_run"


# ---------- S6: finder facts also as text ----------

def test_finder_facts_also_show_outside_the_finder():
    _, html, _ = page_html()
    assert status(G.check_finder_text(html)) == "pass"


def test_plant_a_finder_fact_only_in_the_finder_fails():
    _, html, _ = page_html()
    s = soup_of(html)
    ids = s.find(attrs={"data-interactive": "finder"}).find(attrs={"data-fact-ids": True})["data-fact-ids"].split()
    for el in s.find_all(attrs={"data-fact-ids": True}):
        if not el.find_parent(attrs={"data-interactive": True}) and el.get("data-interactive") is None:
            el["data-fact-ids"] = " ".join(i for i in el["data-fact-ids"].split() if i not in ids)
    r = G.check_finder_text(str(s))
    assert status(r) == "fail" and ids[0] in " ".join(r.issues)


# ---------- U1: lead form ----------

def test_lead_form_passes():
    _, html, _ = page_html()
    r = G.check_lead_form(html, CFG)
    assert status(r) == "pass", r.issues


def test_plant_too_many_required_fields_or_no_email_type_fails():
    _, html, _ = page_html()
    bad = html.replace('name="phone" type="tel"', 'name="phone" type="tel" required')
    bad = bad.replace('name="interest" type="text"', 'name="interest" type="text" required')
    assert status(G.check_lead_form(bad, CFG)) == "fail"
    assert status(G.check_lead_form(html.replace('name="email" type="email"', 'name="email" type="text"'), CFG)) == "fail"


def test_plant_validation_while_typing_fails():
    _, html, _ = page_html()
    assert status(G.check_lead_form(html.replace('data-inline-validation="blur"', 'data-inline-validation="input"'), CFG)) == "fail"


# ---------- U3: deciding answers never collapsed ----------

def test_deciding_sections_are_open_role_details_are_extra():
    _, html, _ = page_html()
    assert status(G.check_deciding_open(html, CFG)) == "pass"


def test_plant_a_collapsed_answer_in_a_deciding_section_fails():
    _, html, _ = page_html()
    s = soup_of(html)
    sec = s.find("section", attrs={"data-section": "cost_time"})
    sec.find(attrs={"data-cost-time": True}).wrap(s.new_tag("details"))
    r = G.check_deciding_open(str(s), CFG)
    assert status(r) == "fail" and "cost_time" in " ".join(r.issues)


# ---------- U4: the first screen shows the page continues ----------

def test_the_hero_is_followed_by_a_cue_to_the_next_section():
    _, html, _ = page_html()
    assert status(G.check_continue_cue(html)) == "pass"


def test_plant_no_cue_or_a_full_screen_hero_fails():
    _, html, _ = page_html()
    s = soup_of(html)
    s.find(attrs={"data-continue-cue": True}).decompose()
    assert status(G.check_continue_cue(str(s))) == "fail"
    assert status(G.check_continue_cue(html.replace(".hero { padding: 0 0 2rem; }",
                                                    ".hero { padding: 0 0 2rem; min-height: 100vh; }"))) == "fail"


# ---------- D3: models with equal weight ----------

def test_model_cards_equal_weight():
    _, html, _ = page_html()
    assert status(G.check_model_equal_weight(html, CFG)) == "pass"


def test_plant_a_badge_on_one_model_fails():
    _, html, _ = page_html()
    s = soup_of(html)
    s.find(attrs={"data-model-cards": True}).find("li").append("Beliebt")
    r = G.check_model_equal_weight(str(s), CFG)
    assert status(r) == "fail" and "Beliebt" in " ".join(r.issues)


# ---------- D7 / K4: one sticky bar, the CTA bar off ----------

def test_one_sticky_bar_and_no_sticky_cta_by_default():
    _, html, _ = page_html()
    assert CFG["cta"]["sticky_bar"] is False
    assert status(G.check_sticky_bars(html, CFG)) == "pass"


def test_plant_a_second_sticky_bar_fails():
    _, html, _ = page_html()
    bad = html.replace("</style>", ".mobile-cta { position: fixed; bottom: 0; }</style>", 1)
    assert status(G.check_sticky_bars(bad, CFG)) == "fail"
    bad = html.replace("</main>", '<div data-sticky-cta></div></main>')
    assert status(G.check_sticky_bars(bad, CFG)) == "fail"                # flag is off


def test_consent_bar_is_not_counted_but_a_lookalike_second_bar_is():
    _, html, _ = page_html()
    consent = ".consent-bar { position: fixed; bottom: 0; }"
    real = ('<div id="consent" class="consent-bar"><button data-consent="ja"></button>'
            '<button data-consent="nein"></button></div>')
    ok = html.replace("</style>", consent + "</style>", 1).replace("</main>", "</main>" + real, 1)
    assert status(G.check_sticky_bars(ok, CFG)) == "pass"
    bad = html.replace("</style>", consent + ".consent-bar-promo { position: fixed; bottom: 0; }</style>", 1)
    assert status(G.check_sticky_bars(bad, CFG)) == "fail"


def test_consent_exemption_needs_the_one_real_consent_bar():
    _, html, _ = page_html()
    css = html.replace("</style>", ".consent-bar { position: fixed; bottom: 0; }</style>", 1)
    real = ('<div id="consent" class="consent-bar"><button data-consent="ja"></button>'
            '<button data-consent="nein"></button></div>')
    assert status(G.check_sticky_bars(css.replace("</main>", "</main>" + real, 1), CFG)) == "pass"
    fake = css.replace("</main>", '</main><div class="consent-bar">Werbung</div>', 1)
    assert status(G.check_sticky_bars(fake, CFG)) == "fail"                # no #consent, no buttons
    two = css.replace("</main>", "</main>" + real + '<div class="consent-bar"></div>', 1)
    assert status(G.check_sticky_bars(two, CFG)) == "fail"


# ---------- D10: finder ----------

def test_finder_rules_pass():
    _, html, _ = page_html()
    assert status(G.check_finder_rules(html, CFG)) == "pass"


def test_plant_a_finder_asking_for_email_or_five_questions_fails():
    _, html, _ = page_html()
    s = soup_of(html)
    f = s.find(attrs={"data-interactive": "finder"})
    f.append(s.new_tag("input", attrs={"type": "email", "name": "email"}))
    assert status(G.check_finder_rules(str(s), CFG)) == "fail"
    s = soup_of(html)
    f = s.find(attrs={"data-interactive": "finder"})
    fs = f.find("fieldset")
    for _ in range(4):
        f.append(copy.copy(fs))
    assert status(G.check_finder_rules(str(s), CFG)) == "fail"


# ---------- C5: hard fact first; fact_once allows ONE lead repeat ----------

def _sec(key, sentences, table=()):
    return {"key": key, "sentences": [{"id": f"s{i}", **x} for i, x in enumerate(sentences, 1)],
            "table": list(table)}


TABLE = [{"fact_id": "p1", "value": "259 € mtl."}, {"fact_id": "d1", "value": "36 Monate"}]
LEAD = {"text": "Das Fernstudium kostet regulär ab 259 € im Monat: Du zahlst monatlich.", "type": "fact",
        "fact_ids": ["p1"]}


def test_fact_once_allows_one_table_value_in_the_lead_sentence():
    page = {"sections": [_sec("cost_time", [LEAD, {"text": "So planst Du sicher.", "type": "framing", "fact_ids": []}], TABLE)]}
    assert status(check_fact_once(page)) == "pass"


def test_plant_a_second_repeat_still_fails_fact_once():
    two = {**LEAD, "text": "Das Fernstudium kostet ab 259 € im Monat und dauert 36 Monate.", "fact_ids": ["p1", "d1"]}
    page = {"sections": [_sec("cost_time", [two], TABLE)]}
    assert status(check_fact_once(page)) == "fail"
    later = {"text": "Es kostet 259 € im Monat.", "type": "fact", "fact_ids": ["p1"]}
    page = {"sections": [_sec("cost_time", [LEAD, later], TABLE)]}
    assert status(check_fact_once(page)) == "fail"


def test_hard_fact_first():
    page = {"sections": [_sec("admission", [{"text": "Du brauchst Abitur.", "type": "fact", "fact_ids": ["a"]}])]}
    assert status(G.check_hard_fact_first(page, CFG)) == "pass"
    page = {"sections": [_sec("admission", [{"text": "Der Weg ins Studium ist einfach.", "type": "framing", "fact_ids": []},
                                            {"text": "Du brauchst Abitur.", "type": "fact", "fact_ids": ["a"]}])]}
    r = G.check_hard_fact_first(page, CFG)
    assert status(r) == "fail" and "admission" in " ".join(r.issues)


# ---------- C6: fact density ----------

def test_every_prose_paragraph_has_a_hard_fact():
    fact = {"text": "Du brauchst Abitur.", "type": "fact", "fact_ids": ["a"]}
    frame = {"text": "Das ist gut zu wissen.", "type": "framing", "fact_ids": []}
    page = {"sections": [_sec("admission", [fact, frame, fact, frame]),
                         _sec("lead", [frame, frame])]}              # lead is exempt
    assert status(G.check_fact_density(page, CFG)) == "pass"
    page = {"sections": [_sec("admission", [fact, frame, frame, frame])]}   # second paragraph: no fact
    r = G.check_fact_density(page, CFG)
    assert status(r) == "fail" and "s3" in " ".join(r.issues)


# ---------- C7: no vague filler ----------

def test_fact_density_follows_the_blocks_of_a_models_section():
    fact = {"type": "fact", "fact_ids": ["a"]}
    sec = {"key": "content", "sentences": [{"id": "s1", "text": "A.", **fact},
                                           {"id": "s2", "text": "B.", "type": "framing", "fact_ids": []},
                                           {"id": "s3", "text": "C.", "type": "framing", "fact_ids": []}],
           "blocks": [{"model": "X", "sentence_ids": ["s1"]}, {"model": "Y", "sentence_ids": ["s2", "s3"]}]}
    r = G.check_fact_density({"sections": [sec]}, CFG)
    assert status(r) == "fail" and "s2, s3" in " ".join(r.issues)      # per block, not s1+s2


def test_a_badge_word_inside_a_sentence_is_no_badge():
    _, html, _ = page_html()
    s = soup_of(html)
    li = s.find(attrs={"data-model-cards": True}).find("li")
    li.append(BeautifulSoup("<p>Top-Arbeitgeber suchen Fachkräfte.</p>", "html.parser"))
    assert status(G.check_model_equal_weight(str(s), CFG)) == "pass"


def test_a_two_column_wrapper_around_the_form_is_not_the_form():
    _, html, _ = page_html()
    ok = html.replace("</style>", ".lead-grid { display: grid; grid-template-columns: 1fr 1fr; }</style>", 1)
    assert status(G.check_lead_form(ok, CFG)) == "pass"
    bad = html.replace("</style>", ".lead { display: grid; grid-template-columns: 1fr 1fr; }</style>", 1)
    assert status(G.check_lead_form(bad, CFG)) == "fail"


def test_plant_vague_filler_fails():
    page = {"sections": [_sec("why", [{"text": "Dich erwarten vielfältige und spannende Aufgaben.", "type": "framing", "fact_ids": []}])]}
    r = G.check_vague_filler(page, RULES)
    assert status(r) == "fail" and "vielfältig" in " ".join(r.issues).lower()
    ok = {"sections": [_sec("why", [{"text": "Du berätst Familien.", "type": "fact", "fact_ids": ["x"]}])]}
    assert status(G.check_vague_filler(ok, RULES)) == "pass"


# ---------- C8: hook and chips together ----------

def test_hook_with_chips_directly_under_it():
    _, html, _ = page_html()
    assert status(G.check_hook_chips(html)) == "pass"


def test_plant_a_hook_alone_fails():
    _, html, _ = page_html()
    s = soup_of(html)
    s.find(attrs={"data-chips": True}).decompose()
    assert status(G.check_hook_chips(str(s))) == "fail"


# ---------- C9: trade-offs in numbers ----------

def test_plant_flexibel_without_a_number_fails():
    bad = {"sections": [_sec("why_iu", [{"text": "Du studierst flexibel.", "type": "framing", "fact_ids": []}])]}
    assert status(G.check_tradeoff_numbers(bad, RULES)) == "fail"
    ok = {"sections": [_sec("why_iu", [{"text": "Du studierst flexibel: in Teilzeit 15 Stunden pro Woche.", "type": "fact", "fact_ids": ["w"]}])]}
    assert status(G.check_tradeoff_numbers(ok, RULES)) == "pass"


# ---------- E, K1–K3: buttons in their roles ----------

def test_cta_roles_pass():
    _, html, _ = page_html()
    assert status(G.check_cta_roles(html)) == "pass", G.check_cta_roles(html).issues


def test_plant_a_third_button_type_or_a_button_in_a_card_fails():
    _, html, _ = page_html()
    bad = html.replace("</main>", '<a class="cta" data-cta="advice" href="#">Beratung</a></main>')
    assert status(G.check_cta_roles(bad)) == "fail"
    s = soup_of(html)
    s.find(attrs={"data-model-cards": True}).find("li").append(
        BeautifulSoup('<a class="cta" data-cta="primary" href="#">Studienplatz sichern</a>', "html.parser"))
    assert status(G.check_cta_roles(str(s))) == "fail"
    bad = html.replace('class="cta cta-secondary"', 'class="cta"', 1)          # secondary filled
    assert status(G.check_cta_roles(bad)) == "fail"


# ---------- wiring ----------

def test_rows_and_fixes():
    rows, fixes = CFG["checks"], CFG["check_fixes"]
    code = ["stand_line", "finder_text", "lead_form", "deciding_open", "continue_cue",
            "model_equal_weight", "sticky_bars", "finder_rules", "hook_chips", "cta_roles"]
    writer = ["hard_fact_first", "fact_density", "vague_filler", "tradeoff_numbers"]
    for c in code:
        assert rows[c]["members"] == [c] and rows[c].get("hidden_unless_fail") and fixes[c]["owner"] == "pipeline"
    for c in writer:
        assert rows[c]["members"] == [c] and fixes[c]["owner"] == "writer"


def test_basics_gates_run_the_guide_checks():
    from pipeline.build.gates import _basics_gates
    page, html, by_id = page_html()
    names = {g.name for g in _basics_gates(page, by_id, CFG, html, rules=RULES, source_urls={}, sources_cfg={})}
    assert {"stand_line", "finder_text", "lead_form", "deciding_open", "continue_cue", "model_equal_weight",
            "sticky_bars", "finder_rules", "hard_fact_first", "fact_density", "vague_filler", "hook_chips",
            "tradeoff_numbers", "cta_roles"} <= names
