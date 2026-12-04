"""The three page agents: writer, judge, reviser. Each is one structured call through an
injected runner (pipeline.llm.claude_code_runner in real runs, a fake in tests).
A missing or malformed answer raises ValueError; the loop never guesses its way past one."""
from __future__ import annotations

import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = ROOT / "prompts"

_SENTENCE = {"type": "object", "additionalProperties": False,
             "required": ["text", "type", "fact_ids"],
             "properties": {"text": {"type": "string", "minLength": 1},
                            "type": {"enum": ["fact", "framing"]},
                            "fact_ids": {"type": "array", "items": {"type": "string"}}}}

WRITER_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "meta_description", "sections"],
    "properties": {
        "title": {"type": "string", "minLength": 1},
        "meta_description": {"type": "string", "minLength": 1},
        # the hero's hook line (overview basics 2026-12-04): framing, no number, no claim
        "hook": {"type": "string", "minLength": 1},
        "sections": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["key", "sentences"],
            "properties": {"key": {"type": "string"},
                           "sentences": {"type": "array", "items": _SENTENCE}}}},
        "faq": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["question", "sentences"],
            "properties": {"question": {"type": "string", "minLength": 1},
                           "sentences": {"type": "array", "items": _SENTENCE}}}},
        # per `user_feedback` wish: what was changed for it, in a few English words (the user
        # 2026-12-04: the rationale names the feedback behind each change)
        "feedback_used": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["id", "change"],
            "properties": {"id": {"type": "string"}, "change": {"type": "string"}}}}},
}

JUDGE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["sentences", "coverage", "tone"],
    "properties": {
        "tone": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["rule", "id", "evidence", "fix"],
            "properties": {"rule": {"type": "string"}, "id": {"type": "string"},
                           "evidence": {"type": "string", "minLength": 1},
                           "fix": {"type": "string"}}}},
        "sentences": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "verdict", "reason"],
            "properties": {"id": {"type": "string"},
                           "verdict": {"enum": ["supported", "partly", "unsupported",
                                                "framing_ok", "framing_has_claim"]},
                           "reason": {"type": "string"}}}},
        "coverage": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["section", "answer", "reason"],
            "properties": {"section": {"type": "string"},
                           "answer": {"enum": ["yes", "partly", "no"]},
                           "reason": {"type": "string"}}}}},
}


# The prompt gate's choice for this build (pipeline/build/prompt_gate.py): name -> prompt text of
# the last passing set when the current change was rejected. Empty = the files in prompts/.
ACTIVE_PROMPTS: dict[str, str] = {}


def _call(name: str, schema: dict, runner, model: str, payload: dict) -> dict:
    system = ACTIVE_PROMPTS.get(name) or (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    answer = runner(system=system, user=json.dumps(payload, ensure_ascii=False, indent=1),
                    schema=schema, model=model)
    if answer is None:
        raise ValueError(f"{name}: model gave no structured answer")
    try:
        jsonschema.validate(answer, schema)
    except jsonschema.ValidationError as e:
        raise ValueError(f"{name}: answer does not fit the schema: {e.message}") from e
    return answer


def write(runner, model: str, payload: dict) -> dict:
    return _call("writer", WRITER_SCHEMA, runner, model, payload)


def judge(runner, model: str, payload: dict) -> dict:
    return _call("judge", JUDGE_SCHEMA, runner, model, payload)


def fresh_check(runner, model: str, payload: dict) -> dict:
    """The user's plan (2026-12-03), item 6: a separate judge call with a new context reads
    the finished page from scratch before release. Same rubric and schema as the judge."""
    system = ((PROMPTS / "fresh_check.md").read_text(encoding="utf-8") + "\n\n"
              + (PROMPTS / "judge.md").read_text(encoding="utf-8"))
    answer = runner(system=system, user=json.dumps(payload, ensure_ascii=False, indent=1),
                    schema=JUDGE_SCHEMA, model=model)
    if answer is None:
        raise ValueError("fresh_check: model gave no structured answer")
    try:
        jsonschema.validate(answer, JUDGE_SCHEMA)
    except jsonschema.ValidationError as e:
        raise ValueError(f"fresh_check: answer does not fit the schema: {e.message}") from e
    return answer


def revise(runner, model: str, payload: dict) -> dict:
    return _call("reviser", WRITER_SCHEMA, runner, model, payload)
