"""The user (2026-12-03): "Tone of voice etc should be 100% fixable by the agent". Tone wins over
keywords: a keyword that only fits as a label or stiff phrase (the judge's tone finding quotes
it) is skipped with a logged reason (skipped, not missing) and the reviser must not put it back;
the judge's concrete rewrites go to the reviser as instructions; tone reaches the user only with
the sentence and the facts it cites."""
import json

from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run, with_sentence

# no programme name in the stiff phrase: a style point on the name is ignored (2026-12-07)
STIFF = "Dein Kosten Fernstudium Monat kostet regulär 359 € im Monat."
PRICE = "Regulär kostet das Fernstudium 359 € im Monat."


class ToneJudge(FakeRunner):
    """Flags the stiff keyword phrase as a style finding while it is on the page. A style
    finding is a note (the user 2026-12-07): it never blocks, but it still skips the keyword."""
    KIND = "style"

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if "sentences" in out and STIFF in user:
            out["tone"] = [{"rule": "style", "kind": self.KIND, "id": "s3",
                            "evidence": "Dein Kosten Fernstudium Monat",
                            "fix": "Schreib: „Regulär kostet das Fernstudium 359 € im Monat.“"}]
        return out


class BlockingToneJudge(ToneJudge):
    """The same words as a blocking kind: the mechanics of an open tone check."""
    KIND = "unsupported_claim"


def km():
    return fx.keyword_map_primary(extra=[fx.keyword_entry("kosten fernstudium monat", "section",
                                                          section="cost")])


def stiff_output():
    return with_sentence(fx.good_writer_output(), PRICE, text=STIFF)


def reviser_payloads(runner):
    return [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"]


def test_plant_keyword_only_fitting_as_a_label_is_skipped_not_missing(tmp_path):
    runner = BlockingToneJudge(writer_outputs=[stiff_output()],
                               reviser_outputs=[fx.good_writer_output()])
    result = run(runner, tmp_path=tmp_path, keyword_map=km(), max_rounds=4)
    rep = result["report"]
    skipped = [k for k in rep["keywords_skipped"] if isinstance(k, dict)
               and k.get("keyword") == "kosten fernstudium monat"]
    assert skipped and "tone" in skipped[0]["reason"]
    assert result["status"] == "auto_released"
    assert "keyword_minimum" not in rep["rounds"][-1]["failed"]


def test_a_style_note_alone_never_blocks_and_never_skips_a_keyword(tmp_path):
    """Engineering call 2026-12-07: only a blocking finding may drop a must_appear keyword."""
    runner = ToneJudge(writer_outputs=[stiff_output()])
    result = run(runner, tmp_path=tmp_path, keyword_map=km(), max_rounds=4)
    assert runner.count("reviser") == 0 and result["status"] == "auto_released"
    assert not [k for k in result["report"]["keywords_skipped"]
                if isinstance(k, dict) and k.get("keyword") == "kosten fernstudium monat"]


def test_reviser_is_told_the_rewrite_and_not_to_put_the_keyword_back(tmp_path):
    runner = BlockingToneJudge(writer_outputs=[stiff_output()],
                               reviser_outputs=[fx.good_writer_output()])
    run(runner, tmp_path=tmp_path, keyword_map=km(), max_rounds=4)
    f = reviser_payloads(runner)[0]["failures"]
    assert f["keywords_skipped_for_tone"] == ["kosten fernstudium monat"]
    assert f["tone_rewrites"][0]["id"] == "s3"
    assert "Regulär kostet das Fernstudium" in f["tone_rewrites"][0]["rewrite"]


def test_primary_keyword_is_never_skipped_for_tone(tmp_path):
    class PrimaryFlag(FakeRunner):
        def __call__(self, **kw):
            out = super().__call__(**kw)
            if "sentences" in out:
                out["tone"] = [{"rule": "style", "id": "s1", "evidence": "Testprogramm studieren",
                                "fix": "x"}]
            return out
    out = fx.good_writer_output()
    out["sections"][0]["sentences"][0]["text"] = "Testprogramm studieren: Du schließt mit B.A. ab."
    result = run(PrimaryFlag(writer_outputs=[out]), tmp_path=tmp_path, max_rounds=2)
    assert not [k for k in result["report"]["keywords_skipped"]
                if isinstance(k, dict) and "tone" in str(k.get("reason"))]


def test_the_reviser_gets_a_style_note_as_a_note_not_a_failure(tmp_path):
    runner = ToneJudge(writer_outputs=[stiff_output()], reviser_outputs=[fx.good_writer_output()],
                       verdicts=[{3: "partly"}, {}])
    run(runner, tmp_path=tmp_path, keyword_map=km(), max_rounds=4)
    f = reviser_payloads(runner)[0]["failures"]
    assert f["tone_notes"][0]["id"] == "s3" and "Regulär kostet" in f["tone_notes"][0]["rewrite"]
    assert "tone_rewrites" not in f and "keywords_skipped_for_tone" not in f


def test_plant_tone_left_after_all_rounds_names_the_sentence_and_its_facts(tmp_path):
    runner = BlockingToneJudge(writer_outputs=[stiff_output()], reviser_outputs=[stiff_output()])
    result = run(runner, tmp_path=tmp_path, keyword_map=km(), max_rounds=3)
    item = next(i for i in result["report"]["open_checks"] if i["name"] == "tone_voice")
    assert "s3" in item["why_not_fixed"] and "f_price_fern" in item["why_not_fixed"]
    assert item["sentences"] == [{"id": "s3", "evidence": "Dein Kosten Fernstudium Monat",
                                  "cites": ["f_price_fern"]}]
