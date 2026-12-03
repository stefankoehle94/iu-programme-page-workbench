"""state_recognition research (Control, 2026-12-03, after the first real soziale-arbeit run).
Written BEFORE the code.

1. A page counts as "checked" for a field only if the rule that found it is about that field
   (or the hand-saved entry names it). The KMK admission page was listed as "checked" for
   state_recognition only because www.kmk.org is listed for both fields: a false trail.
2. The state_recognition gap names exactly what was tried and what the user can approve.
Fixtures only.
"""
from pathlib import Path

import yaml

from pipeline.facts import independent_checked
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
CFG = {"tiers": {2: {"domains": ["www.kmk.org"]}},
       "independent_fields": {"www.kmk.org": ["admission_legal_basis", "state_recognition"]}}
NOW = "2026-12-03T10:00:00Z"


def _snap(d, url, meta):
    return write_snapshot(d, url, "<html><body><p>x</p></body></html>", NOW, 2,
                          {"role": "independent", **meta}).name


def test_rule_page_counts_only_for_its_rule_fields(tmp_path):
    sid = _snap(tmp_path, "https://www.kmk.org/a.html", {"rule": "kmk_hochschulzugang"})
    rules = {"kmk_hochschulzugang": {"fields": ["admission_legal_basis"]}}
    got = independent_checked("x", tmp_path, CFG, rules=rules)
    assert got == {"admission_legal_basis": [sid]}


def test_hand_saved_page_counts_for_its_listed_fields(tmp_path):
    sid = _snap(tmp_path, "https://www.kmk.org/b.html", {"fields": ["state_recognition"],
                                                         "fetch_method": "hand-saved"})
    assert independent_checked("x", tmp_path, CFG, rules={}) == {"state_recognition": [sid]}


def test_planted_page_without_rule_or_fields_keeps_the_host_list(tmp_path):
    """Older snapshots without a rule: unchanged behaviour (host list)."""
    sid = _snap(tmp_path, "https://www.kmk.org/c.html", {})
    got = independent_checked("x", tmp_path, CFG, rules={})
    assert got == {"admission_legal_basis": [sid], "state_recognition": [sid]}


def test_state_recognition_gap_reason_names_tries_and_the_user_action():
    rules = yaml.safe_load((ROOT / "config" / "source_rules.yaml").read_text(encoding="utf-8"))
    r = next(r for r in rules["rules"] if "state_recognition" in r["fields"])
    assert r["kind"] == "disabled"
    why = r["reason"]
    for must in ("Wartungsarbeiten", "landesrecht.thueringen.de", "Wissenschaftsrat", "by hand"):
        assert must in why, must


# ---------------- approved 2026-12-03 (the user, in Control's question card) ----------------
# (1) www.wissenschaftsrat.de may prove state_recognition, read from its PDF statement (pypdf).
# (2) new host verwaltung.bund.de for the external field professional_recognition, shown only
#     for programmes the official entry names.
import httpx  # noqa: E402

from pipeline.discover import discover, load_rules  # noqa: E402
from pipeline.facts import build_fact_file, load_fields, rule_extract_raws  # noqa: E402
from pipeline.fetch import pdf_text_to_html  # noqa: E402

WR_PDF = "https://www.wissenschaftsrat.de/download/2021/8813-21.pdf?__blob=publicationFile&v=8"
BUND = ("https://verwaltung.bund.de/leistungsverzeichnis/DE/leistung/99018095016000/"
        "herausgeber/TH-355328/region/160000000000")
# text as pypdf 7.2 gives it for the real PDF (page 7), checked 2026-12-03
WR_TEXT = ("Der Wissenschaftsrat hat die Stellungnahme am 22 Januar 2021 in Köln verab-\n"
           "schiedet. \n \n7 \nA. Kenngrößen \nDie IUBH Internationale Hochschule (IUBH) ist "
           "seit 1999 staatlich anerkannt, \nseit 2009 unbefristet. |3 Ihr institutioneller "
           "Anspruch entspricht dem einer \nHochschule für angewandte Wissenschaften.")
BUND_HTML = """<html><body><p>Letzte Aktualisierung bzw. Veröffentlichungsdatum</p><p>15. Oktober 2013</p>
<p>Folgende</p><p>sozialpädagogische</p><p>Berufsabschlüsse</p><p>werden staatlich anerkannt:</p><p>1.</p>
<p>Erfolgreicher Abschluss eines Bachelor-Studiengangs der dem vom Fachbereichstag Soziale Arbeit am 4. Dezember 2008 beschlossenen "Qualifikationsrahmen Soziale Arbeit" entspricht und an einer staatlichen oder staatlich anerkannten Hochschule in Thüringen oder der Berufsakademien Eisenach und Gera absolviert wurde, als:</p>
<p>staatlich anerkannte/r Sozialpädagogin/-Sozialpädagoge,</p><p>staatlich anerkannte/r Sozialarbeiter/-in,</p>
<p>staatlich anerkannte Sozialpädagogin/-Sozialarbeiterin,</p></body></html>"""


def _real_cfg():
    return yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))


def test_pdf_text_becomes_one_sentence_per_paragraph():
    html = pdf_text_to_html(WR_TEXT)
    assert ("Die IUBH Internationale Hochschule (IUBH) ist seit 1999 staatlich anerkannt, "
            "seit 2009 unbefristet.</p>") in html                # one paragraph ends with it
    assert "verabschiedet." in html                      # hyphen at line end joined
    assert "|3" not in html                              # footnote marker dropped


def test_config_approvals_are_in_place():
    cfg = _real_cfg()
    assert "state_recognition" in cfg["independent_fields"]["www.wissenschaftsrat.de"]
    assert "verwaltung.bund.de" in cfg["tiers"][2]["domains"]
    assert cfg["independent_fields"]["verwaltung.bund.de"] == ["professional_recognition"]
    assert cfg["publishers"]["verwaltung.bund.de"]["publisher"]
    f = next(f for f in load_fields() if f["key"] == "professional_recognition")
    assert f["authority"] == "external" and f["owner_pages"] == ["independent"]
    rules = {r["id"]: r for r in load_rules()}
    assert rules["wissenschaftsrat_institution"]["fields"] == ["state_recognition"]
    assert rules["bundesportal_sozialberufe_th"]["extract"]["professional_recognition"][
        "needs_programme_name"] is True
    assert "pypdf" in (ROOT / "requirements.txt").read_text(encoding="utf-8")


def _pdf_bytes(text: str) -> bytes:
    """A minimal one-page PDF with the text (Helvetica, WinAnsi), built by hand for the test."""
    lines = text.split("\n")
    ops = "BT /F1 9 Tf 20 800 Td 11 TL " + " ".join(
        "(" + ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T*"
        for ln in lines) + " ET"
    stream = ops.encode("cp1252")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream +
            b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
            ).encode()
    return out


def _transport(pdf: bytes):
    def handler(req):
        url = str(req.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if "wissenschaftsrat" in url:
            return httpx.Response(200, content=pdf, headers={"content-type": "application/pdf"})
        return httpx.Response(200, text=BUND_HTML, headers={"content-type": "text/html"})
    return httpx.MockTransport(handler)


def _run(tmp_path, slug, name, pdf_text=WR_TEXT, degree="B.A."):
    rules = [r for r in load_rules() if r["id"] in ("wissenschaftsrat_institution",
                                                    "bundesportal_sozialberufe_th")]
    discover({"slug": slug, "name": name}, rules, _real_cfg(), tmp_path,
             transport=_transport(_pdf_bytes(pdf_text)), pause_seconds=0, backoff_seconds=0)
    raws = rule_extract_raws(slug, tmp_path, programme_name=name, degree=degree)
    return build_fact_file(slug, raws, load_fields(), tmp_path, _real_cfg())


def _live(doc, field):
    return [f for f in doc["facts"] if f["field"] == field]


def test_state_recognition_from_the_wissenschaftsrat_pdf(tmp_path):
    doc = _run(tmp_path, "soziale-arbeit", "Soziale Arbeit")
    sr = _live(doc, "state_recognition")
    assert len(sr) == 1, doc["rejected"]
    f = sr[0]
    assert "seit 1999 staatlich anerkannt" in f["value"]
    assert f["source"]["data_as_of"] == "22 Januar 2021"
    assert "laut Wissenschaftsrat" in f["statement"]
    d = next(p for p in tmp_path.iterdir() if p.name.startswith("src_wissenschaftsrat"))
    assert (d / "source.pdf").exists()                    # the original PDF is kept as proof
    assert json.loads((d / "meta.json").read_text())["content_type"] == "application/pdf"


def test_planted_pdf_without_the_sentence_gives_no_fact(tmp_path):
    doc = _run(tmp_path, "soziale-arbeit", "Soziale Arbeit",
               pdf_text="Der Wissenschaftsrat hat die Stellungnahme verabschiedet.")
    assert not _live(doc, "state_recognition")


def test_professional_recognition_only_for_the_named_programme(tmp_path):
    doc = _run(tmp_path, "soziale-arbeit", "Soziale Arbeit")
    pr = _live(doc, "professional_recognition")
    assert len(pr) == 1, doc["rejected"]
    assert "staatlich anerkannte/r Sozialarbeiter/-in" in pr[0]["value"]
    assert pr[0]["source"]["data_as_of"] == "15. Oktober 2013"
    other = _run(tmp_path / "bwl", "betriebswirtschaftslehre", "Betriebswirtschaftslehre")
    assert not _live(other, "professional_recognition")          # planted: other programme



def test_name_suffix_is_ignored_and_master_gets_no_title(tmp_path):
    assert _live(_run(tmp_path / "a", "sa-dual", "Soziale Arbeit (dual)"),
                 "professional_recognition")
    assert not _live(_run(tmp_path / "b", "sa-master", "Soziale Arbeit", degree="M.A."),
                     "professional_recognition")                 # planted: Master programme


def test_planted_scanned_pdf_fails_loudly(tmp_path):
    rules = [r for r in load_rules() if r["id"] == "wissenschaftsrat_institution"]
    res = discover({"slug": "x", "name": "X"}, rules, _real_cfg(), tmp_path,
                   transport=_transport(_pdf_bytes("")), pause_seconds=0, backoff_seconds=0)
    d = res["decisions"][0]
    assert d["action"] == "none" and "no text layer" in d["reason"]


def test_pdf_hash_is_checked(tmp_path):
    from pipeline.fetch import verify_snapshot
    _run(tmp_path, "soziale-arbeit", "Soziale Arbeit")
    d = next(p for p in tmp_path.iterdir() if p.name.startswith("src_wissenschaftsrat"))
    assert verify_snapshot(d) == []
    (d / "source.pdf").write_bytes(b"%PDF-1.4 changed")
    assert "hash does not match source.pdf" in verify_snapshot(d)


def test_shared_page_whose_rule_has_no_extract_gives_nothing(tmp_path):
    from pipeline.fetch import write_snapshot as ws
    ws(tmp_path, "https://www.kmk.org/x.html", "<html><body><p>Die IU ist seit 1999 staatlich "
       "anerkannt.</p></body></html>", NOW, 2, {"role": "independent", "for_programme": None,
                                                "rule": "kmk_hochschulzugang"})
    assert rule_extract_raws("x", tmp_path, programme_name="X", degree="B.A.") == []


import json  # noqa: E402
