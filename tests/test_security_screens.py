"""Security on the screens (code audit, the user 2026-12-05). PLANT: a script payload in every
kind of data a screen shows (programme name, fact values and quotes, gaps, wishes, hosts, chat
text, decision reasons, the build report, leads); no screen may render it as HTML. PLANT: a
secret in the environment and in .env; no screen may show it."""
import json
import re

import pytest
import yaml

from tests.test_sixth_programme import SLUG, _run, root  # noqa: F401

def pay(label: str) -> str:
    """One payload per data source, so each field is shown to be rendered (escaped)."""
    return f"<script>alert('{label}')</script><img src=x onerror=alert('{label}')>"


PAY = pay("generic")
# the fields the screens render as HTML (the rest go out as dataframes or plain markdown,
# which Streamlit escapes itself): each must be seen escaped, or it was never tested
SHOWN = {"approval", "exception", "gate", "host", "lead", "name", "stopcard", "termgap"}
RAW = ("<script", "<img src=x")
SCREENS = ({"screen": "overview"}, {"screen": "workspace", "page": SLUG, "pid": f"{SLUG}__overview"},
           {"screen": "rules"}, {"screen": "how"}, {"screen": "system"})


def _plant(root):
    progs = yaml.safe_load((root / "config/programmes.yaml").read_text())
    progs["programmes"][0]["name"] = "Fach " + pay("name")
    (root / "config/programmes.yaml").write_text(yaml.safe_dump(progs, allow_unicode=True))
    (root / "data/facts" / f"{SLUG}.json").write_text(json.dumps({
        "programme": SLUG, "facts": [{"id": "f1", "field": "price", "value": pay("fact"), "quote": pay("fact"),
                                      "statement": pay("fact"), "source_id": "s1", "status": "auto_accepted",
                                      "decision_reason": pay("fact"), "scope": "", "url": "https://x.test/"}],
        "gaps": [{"field": "price", "reason": pay("gap")}], "conflicts": [], "rejected": [
            {"id": "f2", "field": "price", "value": pay("rejected"), "reason": pay("rejected")}]}))
    (root / "data/briefs").mkdir(parents=True, exist_ok=True)
    (root / "data/briefs" / f"{SLUG}.yaml").write_text(yaml.safe_dump({
        "programme": SLUG, "instructions": [{"text": pay("wish"), "provided_by": "editor",
                                              "provided_at": "2026-12-05"}]}, allow_unicode=True))
    from pipeline.decisions import append_decision
    d = append_decision(root / "data/decisions", "_sources", step="research", subject="source:x",
                        action="reject", reason=pay("hostlog"), evidence={})
    (root / "data/sources/host_evals.json").write_text(json.dumps({"hosts": {
        pay("host"): {"host": pay("host"), "status": "rejected", "failed": [pay("host")],
                      "decision_id": d["id"], "publisher": pay("host"), "evals": []}}}))
    with (root / "data/pages" / SLUG / "feedback.jsonl").open("w") as f:
        f.write(json.dumps({"who": "user", "text": pay("chat"), "at": "2026-12-05T10:00:00Z"}) + "\n")
    append_decision(root / "data/decisions", SLUG, step="write", subject=f"page:{SLUG}__overview",
                    action="exception", exception_kind="step_failed", reason=pay("exception"),
                    evidence={"error": pay("exception")})
    rp = root / "data/pages" / SLUG / "report.json"
    rep = json.loads(rp.read_text())
    rep["stop_card"] = {"title": pay("stopcard"), "action": {"button": "rebuild", "label": pay("stopcard"),
                                                              "why": pay("stopcard")},
                        "approvals": [{"host": pay("approval"), "term": pay("approval")}],
                        "term_gaps": [{"term": pay("termgap")}]}
    rep["rounds"][-1]["gates"].append({"name": "du", "kind": "gate", "status": "fail",
                                       "passed": False, "issues": [pay("gate")], "checked": pay("gate")})
    rep["prompt_gate"] = {"status": "rejected", "use": "active", "reason": pay("promptgate")}
    rp.write_text(json.dumps(rep))
    (root / "data/leads").mkdir(parents=True, exist_ok=True)
    (root / "data/leads" / f"{SLUG}.jsonl").write_text(json.dumps(
        {"mock": True, "at": pay("lead"), "programme": SLUG, "first_name": pay("lead"), "email": pay("lead")}) + "\n")


def _rendered(at) -> list[str]:
    """Everything a screen sends to the browser as HTML: st.html, and markdown or captions
    that allow HTML."""
    out = [str(e.value) for e in at.get("html")]
    for kind in ("markdown", "caption"):
        out += [str(e.value) for e in at.get(kind) if getattr(e.proto, "allow_html", False)]
    return out


def test_plant_script_in_every_data_source_is_escaped_on_every_screen(root):  # noqa: F811
    _plant(root)
    seen = []
    for qp in SCREENS:
        at = _run(**qp)
        html = _rendered(at)
        bad = [h for h in html if any(r in h for r in RAW)]
        assert not bad, f"{qp['screen']}: unescaped payload in {bad[0][:300]}"
        seen += html
    joined = " ".join(seen)
    shown = set(re.findall(r"&lt;script&gt;alert\((?:&#x27;|')(\w+)", joined))
    assert SHOWN <= shown, f"planted but never shown (so never tested): {sorted(SHOWN - shown)}"


def test_plant_script_in_the_improve_chat_is_escaped(root):  # noqa: F811
    _plant(root)
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    at.button(key="pd-improve").click().run()
    assert not at.exception
    html = _rendered(at)
    bad = [h for h in html if any(r in h for r in RAW)]
    assert not bad, bad[0][:300]
    texts = " ".join(html + [str(m.value) for m in at.markdown] + [str(c.value) for c in at.caption])
    assert "wish" in set(re.findall(r"alert\((?:&#x27;|')(\w+)", texts)), "the wish list was never shown"


@pytest.mark.parametrize("where", ["env", "dotenv"])
def test_plant_secret_never_on_a_screen(root, monkeypatch, where):  # noqa: F811
    secret = "sk-ant-PLANTED-0123456789abcdef"
    if where == "env":
        for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "DATAFORSEO_PASSWORD"):
            monkeypatch.setenv(k, secret)
    else:
        (root / ".env").write_text(f"ANTHROPIC_API_KEY={secret}\nDATAFORSEO_PASSWORD={secret}\n")
    for qp in SCREENS:
        at = _run(**qp)
        texts = _rendered(at) + [str(getattr(e, "value", "")) for k in
                                 ("markdown", "caption", "text", "code", "json", "info", "warning",
                                  "error", "success", "text_input", "text_area")
                                 for e in at.get(k)]
        assert not [t for t in texts if "PLANTED" in t], qp["screen"]
