"""Score-loss fixes (Stefan via Control 2026-12-02: "Keep blocked, improve page"; no threshold,
weight or fact changes). Coverage lost 5 points per page because the judge was never told that
"content" is a question section; readability lost ~8 because the reviser never saw it."""
import json

from pipeline.build.loop import build_page
from tests.planted_errors.build import fixtures as fx
from tests.test_build_content import content_doc, content_writer_output
from tests.test_build_loop import FakeRunner, run


def judge_payload(runner):
    return json.loads(next(c for c in runner.calls if c["role"] == "judge")["user"])


def test_judge_payload_names_every_question_section_from_config(tmp_path):
    runner = FakeRunner(writer_outputs=[content_writer_output()])
    build_page(fx.PROGRAMME, content_doc(), runner, settings=fx.settings(),
               build_cfg=fx.real_build_cfg(), models=fx.MODELS, source_urls=fx.make_sources(tmp_path),
               sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary(), glossary=fx.CLEAN_GLOSSARY)
    qs = judge_payload(runner)["question_sections"]
    keys = [q["key"] for q in qs]
    assert keys == [s["key"] for s in fx.real_build_cfg()["sections"] if s.get("question")]
    assert "content" in keys and all(q["heading"] for q in qs)


def test_judge_prompt_uses_the_question_sections_list():
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "prompts" / "judge.md").read_text(encoding="utf-8")
    assert "question_sections" in text


def test_reviser_gets_readability_score_target_and_hardest_paragraphs(tmp_path):
    from tests.test_build_loop import BAD_NUMBER
    runner = FakeRunner(writer_outputs=[BAD_NUMBER])
    run(runner, tmp_path=tmp_path, max_rounds=2)
    rev = json.loads(next(c for c in runner.calls if c["role"] == "reviser")["user"])
    r = rev["failures"]["readability"]
    assert r["target"] == 60 and isinstance(r["score"], float)
    assert r["hardest"] and all({"text", "score"} <= set(p) for p in r["hardest"])
    assert len(r["hardest"]) <= 3


def test_writer_and_reviser_prompts_have_the_readability_and_direct_answer_rules():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / "prompts"
    for name in ("writer.md", "reviser.md"):
        text = (root / name).read_text(encoding="utf-8")
        assert "12 words" in text and "first sentence" in text
