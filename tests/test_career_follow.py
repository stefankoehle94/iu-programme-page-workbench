"""Career sources per job (the user, 2026-12-03: "Yes, find addresses"), written BEFORE the code.

Verified by hand in a browser on 2026-12-03:
- The BERUFENET study-subject page (rule berufenet_study_subject) names its job as a link
  "beruf/<id>" whose entry reads "<Job> Hochschulberuf" (e.g. 58770 Psychologe/Psychologin).
  That link is the Q2 proof that BERUFENET names the job.
- Entgeltatlas: https://web.arbeitsagentur.de/entgeltatlas/beruf/<id> says
  'Das Medianentgelt für den Beruf "<Job>" ... beträgt 5.336 €.' and in its footer
  "Datenstand: Entgeltatlas 2025".
- IAB Job-Futuromat: https://job-futuromat.iab.de/?job=<id> says (rendered, live run 2026-12-03)
  "7% der typischen Aufgaben könnten vollständig von Maschinen ausgeführt werden." and "auf
  Basis der technologischen Möglichkeiten im Jahr 2022" (its "Stand: 31.12.2024" is for job counts).
New: discover kind "follow" (from the parent rule's page, take the BERUFENET-named job links,
fill url_template, fetch with meta job + job_id); a path-level allowlist
(sources.yaml independent_paths) so only /entgeltatlas/ on web.arbeitsagentur.de proves pay;
rule-level data_as_of_pattern (page text or html); the statement names the job and, for the
future field, "keine Prognose". Fixtures only, no network.
"""
import json
from pathlib import Path

import httpx
import yaml

from pipeline.discover import discover, job_links, load_rules
from pipeline.fact_record import record_fields
from pipeline.facts import (authority_problems, build_fact_file, career_link, fields_for_source,
                            load_fields, rule_extract_raws)
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
NOW = "2026-12-03T10:00:00+00:00"
SUBJECT = "https://web.arbeitsagentur.de/berufenet/beruf/93692#perspektiven"
EGA = "https://web.arbeitsagentur.de/entgeltatlas/beruf/58770"
JFM = "https://job-futuromat.iab.de/?job=58770"
SUBJECT_HTML = """<html><body><h1>Psychologie (grundständig)</h1><ul>
<li><a href="beruf/93854#ueberblick"></a><span>Psychologie (weiterführend)</span> Studienfach</li>
<li><div><a href="beruf/58770#ueberblick"></a><span>Psychologe/Psychologin</span>
<span>Hochschulberuf</span></div></li>
</ul></body></html>"""
EGA_HTML = """<html><body><h1>Entgelt für den Beruf: Psychologe/Psychologin</h1>
<p>Mittleres monatliches Vollzeit Bruttoentgelt (Median) Deutschland</p>
<p>Das Medianentgelt für den Beruf "Psychologe/Psychologin" in der Berufsgattung "Berufe in der klinischen Psychologie - hoch komplexe Tätigkeiten" beträgt 5.336 €.</p>
<p>Das untere Quartil liegt bei 4.173 € und das obere Quartil beträgt 6.671 €.</p>
<footer><p>Datenstand: Entgeltatlas 2025</p></footer></body></html>"""
JFM_HTML = """<html><body><h1>Psychologe/Psychologin</h1>
<p>Davon ist genau eine automatisierbar. Das heißt, 7% der typischen Aufgaben könnten vollständig von Maschinen ausgeführt werden. Die Automatisierbarkeit in diesem Beruf liegt also bei 7%.</p>
<p>Beschäftigte: 40.227</p><p>Stand: 31.12.2024</p>
<p>Automatisierbarkeit von Tätigkeiten auf Basis der technologischen Möglichkeiten im Jahr 2022. Ob tatsächlich automatisiert wird, hängt von vielen Faktoren ab.</p>
<a href="http://doku.iab.de/kurzber/2018/kb0418.pdf">IAB-Kurzbericht 4/2018</a></body></html>"""


def _cfg():
    return yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))


def _rules():
    return {r["id"]: r for r in load_rules()}


# ---------------- job links from the BERUFENET study page ----------------

def test_job_links_take_only_the_named_job():
    jobs = job_links(SUBJECT_HTML, SUBJECT, "Hochschulberuf")
    assert jobs == [{"id": "58770", "name": "Psychologe/Psychologin"}]


def test_planted_page_without_a_named_job_gives_none():
    html = SUBJECT_HTML.replace("Hochschulberuf", "Studienfach")
    assert job_links(html, SUBJECT, "Hochschulberuf") == []


def test_two_named_jobs_keep_page_order():
    html = SUBJECT_HTML.replace("</ul>", '<li><div><a href="beruf/11111#ueberblick"></a>'
                                "<span>Rechtspsychologe/-psychologin</span><span>Hochschulberuf"
                                "</span></div></li></ul>")
    assert [j["id"] for j in job_links(html, SUBJECT, "Hochschulberuf")] == ["58770", "11111"]


def test_planted_single_link_in_a_big_block_gives_no_runaway_name():
    html = ("<html><body><main><p>" + "Viel Text über das Studium. " * 20 + "</p>"
            '<a href="beruf/58770#ueberblick"></a><p>Mehr dazu: Hochschulberuf</p></main>'
            "</body></html>")
    assert job_links(html, SUBJECT, "Hochschulberuf") == []


def test_follow_reason_lists_jobs_not_used(tmp_path):
    two = SUBJECT_HTML.replace("</ul>", '<li><div><a href="beruf/11111#ueberblick"></a>'
                               "<span>Rechtspsychologe/-psychologin</span><span>Hochschulberuf"
                               "</span></div></li></ul>")

    class Two(Renderer):
        def __call__(self, url, user_agent, allow_host):
            got = super().__call__(url, user_agent, allow_host)
            return (url, two, 200) if "/berufenet/beruf/93692" in url else got

    r = _rules()
    res = discover({"slug": "psy", "name": "Psychologie"},
                   [r["berufenet_study_subject"], r["entgeltatlas_occupation"]], _cfg(), tmp_path,
                   renderer=Two(), pause_seconds=0, backoff_seconds=0,
                   transport=httpx.MockTransport(
                       lambda req: httpx.Response(200, text="User-agent: *\nAllow: /\n")))
    d = next(d for d in res["decisions"] if d["rule"] == "entgeltatlas_occupation")
    assert "Psychologe/Psychologin" in d["reason"] and "not used: Rechtspsychologe" in d["reason"]


# ---------------- config ----------------

def test_follow_rules_are_live_for_pay_and_future():
    r = _rules()
    for rid, field, tmpl in (("entgeltatlas_occupation", "career_pay",
                              "https://web.arbeitsagentur.de/entgeltatlas/beruf/{id}"),
                             ("iab_job_futuromat_occupation", "career_future",
                              "https://job-futuromat.iab.de/?job={id}")):
        rule = r[rid]
        assert rule["kind"] == "follow" and rule["fields"] == [field]
        assert rule["from_rule"] == "berufenet_study_subject"
        assert rule["url_template"] == tmpl and rule.get("data_as_of_pattern")
        assert field in rule["extract"]
    assert r["ba_engpassanalyse_occupation"]["kind"] == "disabled"


def test_pay_only_under_the_entgeltatlas_path():
    cfg, pay = _cfg(), next(f for f in load_fields() if f["key"] == "career_pay")
    assert authority_problems(pay, EGA, cfg) == []
    assert authority_problems(pay, SUBJECT, cfg)                 # BERUFENET page: refused
    berufenet = {"role": "independent", "url": SUBJECT, "rule": "berufenet_study_subject"}
    assert "career_pay" not in {f["key"] for f in fields_for_source(berufenet, load_fields(), cfg)}


# ---------------- discover: follow ----------------

class Renderer:
    def __init__(self):
        self.calls = []

    def __call__(self, url, user_agent, allow_host):
        self.calls.append(url)
        if "ergebnisseite" in url:
            return (url, '<html><body><a href="/berufenet/beruf/93692">Psychologie '
                         '(grundständig)</a></body></html>', 200)
        if "/berufenet/beruf/93692" in url:
            return (url, SUBJECT_HTML, 200)
        if "entgeltatlas" in url:
            return (url, EGA_HTML, 200)
        return (url, JFM_HTML, 200)


def _discover(tmp_path, rules):
    return discover({"slug": "psy", "name": "Psychologie"}, rules, _cfg(), tmp_path,
                    renderer=Renderer(), pause_seconds=0, backoff_seconds=0,
                    transport=httpx.MockTransport(
                        lambda req: httpx.Response(200, text="User-agent: *\nAllow: /\n")))


def test_follow_fetches_the_job_pages_with_the_job_named(tmp_path):
    r = _rules()
    res = _discover(tmp_path, [r["berufenet_study_subject"], r["entgeltatlas_occupation"],
                               r["iab_job_futuromat_occupation"]])
    urls = {p["url"] for p in res["pages"]}
    assert EGA in urls and JFM in urls
    metas = [json.loads(p.read_text(encoding="utf-8")) for p in tmp_path.glob("*/meta.json")]
    ega = next(m for m in metas if m["url"] == EGA)
    assert ega["job"] == "Psychologe/Psychologin" and ega["for_programme"] == "psy"
    assert ega["rule"] == "entgeltatlas_occupation"


def test_planted_follow_without_parent_page_decides_none(tmp_path):
    res = _discover(tmp_path, [_rules()["entgeltatlas_occupation"]])
    assert res["pages"] == []
    d = [d for d in res["decisions"] if d["rule"] == "entgeltatlas_occupation"]
    assert d and d[0]["action"] == "none" and "berufenet_study_subject" in d[0]["reason"]


# ---------------- facts end to end ----------------

def _snap(base, url, html, rule):
    return write_snapshot(base, url, html, NOW, 2,
                          {"role": "independent", "for_programme": "psy", "rule": rule,
                           "job": "Psychologe/Psychologin", "job_id": "58770"}).name


def test_pay_fact_read_by_rule_with_date_job_and_publisher(tmp_path):
    _snap(tmp_path, EGA, EGA_HTML, "entgeltatlas_occupation")
    raws = rule_extract_raws("psy", tmp_path)
    assert [r["field"] for r in raws] == ["career_pay"]
    doc = build_fact_file("psy", raws, load_fields(), tmp_path, _cfg())
    pay = [f for f in doc["facts"] if f["field"] == "career_pay"]
    assert len(pay) == 1, doc["rejected"]
    f = pay[0]
    assert f["source"]["data_as_of"] == "2025"
    assert f["source"]["about_job"] == "Psychologe/Psychologin"
    assert "laut Bundesagentur für Arbeit, Stand 2025" in f["statement"]
    assert "5.336 €" in f["statement"] and "Median" in f["statement"]


def test_future_fact_dated_by_its_study_and_framed_no_forecast(tmp_path):
    _snap(tmp_path, JFM, JFM_HTML, "iab_job_futuromat_occupation")
    doc = build_fact_file("psy", rule_extract_raws("psy", tmp_path), load_fields(), tmp_path,
                          _cfg())
    fut = [f for f in doc["facts"] if f["field"] == "career_future"]
    assert len(fut) == 1, doc["rejected"]
    f = fut[0]
    assert f["source"]["data_as_of"] == "2022"           # the share's basis, not the 31.12.2024 jobs count
    assert f["statement"].startswith("Psychologe/Psychologin: ")
    assert "keine Prognose" in f["statement"] and "7%" in f["statement"]


def test_planted_pay_page_without_datenstand_is_rejected(tmp_path):
    _snap(tmp_path, EGA, EGA_HTML.replace("Datenstand: Entgeltatlas 2025", ""),
          "entgeltatlas_occupation")
    doc = build_fact_file("psy", rule_extract_raws("psy", tmp_path), load_fields(), tmp_path,
                          _cfg())
    assert not [f for f in doc["facts"] if f["field"] == "career_pay"]
    assert any("data_as_of" in p for r in doc["rejected"] for p in r["problems"])


def test_job_named_by_berufenet_link_counts_for_q2():
    pay = {"id": "p", "field": "career_pay", "status": "auto_accepted",
           "value": 'Das Medianentgelt für den Beruf "Psychologe/Psychologin" beträgt 5.336 €.',
           "source": {"about_job": "Psychologe/Psychologin"}}
    kept, rejected = career_link([pay], load_fields())
    assert kept == [pay] and rejected == []


def test_planted_job_statistic_without_berufenet_job_is_still_rejected():
    pay = {"id": "p", "field": "career_pay", "status": "auto_accepted",
           "value": 'Das Medianentgelt für den Beruf "Pilot/in" beträgt 9.000 €.', "source": {}}
    kept, rejected = career_link([pay], load_fields())
    assert kept == [] and len(rejected) == 1


def test_record_reads_rule_date_from_html_when_asked():
    meta = {"role": "independent", "url": JFM, "fetched_at": NOW, "rule": "x",
            "job": "Psychologe/Psychologin"}
    fact = {"field": "career_future", "authority": "external", "url": JFM,
            "value": "1 der 15 Kerntätigkeiten in diesem Beruf, also 7%, ist automatisierbar.",
            "quote": "1 der 15 Kerntätigkeiten in diesem Beruf, also 7%, ist automatisierbar."}
    field = next(f for f in load_fields() if f["key"] == "career_future")
    rule = {"data_as_of_pattern": r"kurzber/((?:19|20)\d{2})/", "data_as_of_in": "html"}
    out, probs = record_fields(fact, meta, "Stand: 31.12.2024", _cfg(), field=field,
                               rule=rule, page_html=JFM_HTML)
    assert probs == [] and out["source"]["data_as_of"] == "2018"        # only in the html link


def test_query_is_part_of_the_source_id():
    """Planted collision: two jobs on the same tool must not overwrite one snapshot."""
    from pipeline.fetch import source_id
    assert source_id("https://job-futuromat.iab.de/?job=58770") != \
        source_id("https://job-futuromat.iab.de/?job=12345")
    assert source_id("https://www.iu.de/bachelor/x/") == "src_iu-de_bachelor_x"
