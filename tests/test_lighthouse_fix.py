"""STEP 7: Lighthouse after the tree, wired as agreed with IU · 7. A score, never a gate.
A page failing on fixable audits gets config lighthouse_fix.rounds reviser round(s) from THAT
page (the existing loop, revise_from); a fix that un-releases a released page is thrown away.
No Chrome = not run, never a pass. Offline: the audit is faked (writes lighthouse.json)."""
import hashlib
import json

import pytest

from pipeline import registry
from pipeline.build import command
from pipeline.decisions import load_decisions
from tests.fixtures import demo_root as demo
from tests.test_phase5_offline import EchoRunner

DUAL = f"{demo.SLUG}__overview"   # the released overview
GOOD = {"performance": 0.99, "accessibility": 1.0, "best-practices": 1.0, "seo": 1.0}
FAST = {"lcp_ms": 900, "cls": 0.0, "tbt_ms": 10}


def fake_audit(failing_by_call):
    """An audit that writes a lighthouse.json for the page as it is now. Call k uses
    failing_by_call[k] (a list of failing audits; [] = everything passes)."""
    calls = []

    def audit(root, slug, rel, cfg):
        k = min(len(calls), len(failing_by_call) - 1)
        calls.append(rel)
        folder = root / "data/pages" / slug / rel if rel else root / "data/pages" / slug
        sha = hashlib.sha256((folder / "default.html").read_bytes()).hexdigest()
        failing = failing_by_call[k]
        seo = 0.8 if failing else 1.0
        res = {ff: {"scores": {**GOOD, "seo": seo}, "metrics": FAST, "failing": failing}
               for ff in cfg["form_factors"]}
        (folder / "lighthouse.json").write_text(json.dumps({"page_sha256": sha, "results": res}),
                                                encoding="utf-8")
    audit.calls = calls
    return audit


META = {"id": "meta-description", "title": "No meta description", "score": 0,
        "plain": "The page needs a meta description.", "fixable": True}
WEIGHT = {"id": "total-byte-weight", "title": "Large page", "score": 0.3,
          "plain": "Big images (image pipeline)", "fixable": False}


class Recorder(EchoRunner):
    def __init__(self):
        super().__init__()
        self.reviser_inputs = []

    def __call__(self, *, system, user, schema, model):
        if model == "fake-reviser":
            data = json.loads(user)
            self.reviser_inputs.append(data)
            self.calls.append("reviser")
            p = data["page"]                                 # the page back, unchanged
            return {"title": p["title"], "meta_description": p["meta_description"], "faq": [],
                    "sections": [{"key": sec["key"], "sentences": [
                        {k: s[k] for k in ("text", "type", "fact_ids")} for s in sec["sentences"]]}
                        for sec in p["sections"]]}
        return super().__call__(system=system, user=user, schema=schema, model=model)


@pytest.fixture
def droot(tmp_path):
    return demo.build_demo_root(tmp_path / "root")


def _report(root, pid):
    return json.loads((root / registry.get(pid, root=root)["build"]["report_path"])
                      .read_text(encoding="utf-8"))


def test_a_passing_page_is_audited_once_and_not_revised(droot):
    audit, rec = fake_audit([[]]), Recorder()
    out = command.lighthouse_fix(DUAL, rec, root=droot, audit=audit)
    assert out["status"] == "pass" and out["revised"] is None and len(audit.calls) == 1
    assert rec.reviser_inputs == []
    assert _report(droot, DUAL)["lighthouse"]["status"] == "pass"


def test_fixable_audits_go_to_the_reviser_from_this_page(droot):
    audit, rec = fake_audit([[META, WEIGHT], []]), Recorder()
    out = command.lighthouse_fix(DUAL, rec, root=droot, audit=audit)
    assert len(rec.reviser_inputs) == 1                       # rounds: 1 from config
    sent = rec.reviser_inputs[0]["failures"]["lighthouse"]
    assert [a["id"] for a in sent] == ["meta-description"]   # never the image-pipeline audit
    assert out["fixable"] == ["meta-description"] and out["revised"].startswith("kept")
    assert out["status"] == "pass" and len(audit.calls) == 2  # audited again after the fix


def test_plant_only_unfixable_audits_never_call_a_model(droot):
    audit, rec = fake_audit([[WEIGHT]]), Recorder()
    out = command.lighthouse_fix(DUAL, rec, root=droot, audit=audit)
    assert rec.calls == [] and out["status"] == "fail" and out["revised"] is None


def test_plant_a_fix_that_unreleases_the_page_is_thrown_away(droot, monkeypatch):
    folder = droot / registry.get(DUAL, root=droot)["build"]["report_path"].rsplit("/", 1)[0]
    before = (folder / "default.html").read_bytes()
    real_build = command.build

    def breaking_build(*a, **k):
        code, summary = real_build(*a, **k)
        rep = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        rep["status"] = "exception"
        (folder / "report.json").write_text(json.dumps(rep), encoding="utf-8")
        (folder / "default.html").write_text("<html>worse</html>", encoding="utf-8")
        return 1, summary
    monkeypatch.setattr(command, "build", breaking_build)
    out = command.lighthouse_fix(DUAL, Recorder(), root=droot, audit=fake_audit([[META]]))
    assert out["revised"].startswith("thrown away")
    assert (folder / "default.html").read_bytes() == before
    assert _report(droot, DUAL)["status"] == "auto_released"


def test_no_chrome_is_not_run_and_never_a_pass(droot):
    def no_chrome(*a):
        raise RuntimeError("Chrome not found")
    out = command.lighthouse_fix(DUAL, Recorder(), root=droot, audit=no_chrome)
    assert out["status"] == "not_run" and "audit failed" in out["audit"]


def test_it_is_logged_with_the_request_id(droot):
    command.lighthouse_fix(DUAL, Recorder(), root=droot, audit=fake_audit([[]]))
    rows = [d for d in load_decisions(droot / "data/decisions", demo.SLUG)
            if d["action"] == "lighthouse"]
    assert rows and rows[-1]["evidence"]["request_id"] == DUAL


def test_the_reviser_prompt_explains_lighthouse_failures():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "prompts/reviser.md").read_text(encoding="utf-8")
    assert "failures.lighthouse" in text


def test_plant_a_model_error_mid_fix_leaves_the_page_as_it_was(droot):
    folder = droot / registry.get(DUAL, root=droot)["build"]["report_path"].rsplit("/", 1)[0]
    before = {n: (folder / n).read_bytes() for n in ("page.json", "default.html", "report.json")}

    class Boom(Recorder):
        def __call__(self, *, system, user, schema, model):
            if model == "fake-reviser":
                raise TimeoutError("model timed out")
            return super().__call__(system=system, user=user, schema=schema, model=model)
    with pytest.raises(TimeoutError):
        command.lighthouse_fix(DUAL, Boom(), root=droot, audit=fake_audit([[META]]))
    assert {n: (folder / n).read_bytes() for n in before} == before


def test_plant_an_old_result_never_stands_in_when_the_audit_fails(droot):
    command.lighthouse_fix(DUAL, Recorder(), root=droot, audit=fake_audit([[]]))   # a pass on file

    def no_chrome(*a):
        raise RuntimeError("Chrome not found")
    out = command.lighthouse_fix(DUAL, Recorder(), root=droot, audit=no_chrome)
    assert out["status"] == "not_run"


@pytest.mark.parametrize("error", [RuntimeError("chrome crashed"), OSError("disk"),
                                   KeyError("rounds")])
def test_plant_a_lighthouse_crash_never_fails_a_released_build(monkeypatch, capsys, error):
    """Lighthouse is a score, never a gate: `build` keeps the build's exit code."""
    from pipeline import run

    def boom(*a, **k):
        raise error
    monkeypatch.setattr(command, "build", lambda *a, **k: (0, "built"))
    monkeypatch.setattr(command, "lighthouse_fix", boom)
    assert run.main(["build", "--programme", "x"]) == 0
    assert "lighthouse not run" in capsys.readouterr().out
