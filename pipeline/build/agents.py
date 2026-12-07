"""The three page agents: writer, judge, reviser. Each is one structured call through an
injected runner (pipeline.llm.claude_code_runner in real runs, a fake in tests).
A missing or malformed answer raises ValueError; the loop never guesses its way past one."""
from __future__ import annotations

import json
import time
from pathlib import Path

import jsonschema

from pipeline.llm import ClaudeRetryable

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
    # `hooks` is the answer (`default` required inside it); no hook at all, or the old single
    # `hook` string, is still read (older outputs, fixtures, non-overview pages): Control ruling
    "properties": {
        "title": {"type": "string", "minLength": 1},
        "meta_description": {"type": "string", "minLength": 1},
        # the hero's hook lines (overview basics 2026-12-04; one per interest 2026-12-06): framing,
        # no number, no claim. `default` is the hero hook; the other keys are interests
        "hooks": {"type": "object", "required": ["default"],
                  "additionalProperties": {"type": "string", "minLength": 1}},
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
            # `kind` (2026-12-07): what the finding is worth. formal_address, pressure and
            # unsupported_claim block; style never does. Optional so an older answer still
            # validates: it then takes the kind of its rule (pipeline/build/tone_kinds.py).
            "properties": {"rule": {"type": "string"}, "id": {"type": "string"},
                           "kind": {"enum": ["formal_address", "pressure", "unsupported_claim",
                                             "style"]},
                           "evidence": {"type": "string", "minLength": 1},
                           "fix": {"type": "string"}}}},
        "sentences": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "verdict", "reason"],
            "properties": {"id": {"type": "string"},
                           "verdict": {"enum": ["supported", "partly", "unsupported",
                                                "framing_ok", "framing_has_claim"]},
                           "reason": {"type": "string"},
                           # only on a `hook:<interest>` item that carries `interest_topic`:
                           # does the hook speak to that topic? (task V1; missing = not run)
                           "topic": {"enum": ["on_topic", "off_topic"]}}}},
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


class AnswerError(ValueError):
    """The model answered nothing usable: no structured answer, or not the schema."""


RETRY_PAUSE_S = 20   # one retry after a pause: empty / malformed answer, timeout, overload


def _call(name: str, schema: dict, runner, model: str, payload: dict, system: str | None = None) -> dict:
    """The agent's answer, checked against its schema. An empty or malformed answer, a timeout
    or an overload is asked once more (audit 2026-12-05, never stuck); a second failure raises
    with the agent's name. Not logged in / not installed (ClaudeUnavailable) is never retried."""
    system = system or ACTIVE_PROMPTS.get(name) or (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    user = json.dumps(payload, ensure_ascii=False, indent=1)
    for attempt in (1, 2):
        try:
            answer = runner(system=system, user=user, schema=schema, model=model)
            if answer is None:
                raise AnswerError(f"{name}: model gave no structured answer")
            try:
                jsonschema.validate(answer, schema)
            except jsonschema.ValidationError as e:
                raise AnswerError(f"{name}: answer does not fit the schema: {e.message}") from e
            return answer
        except AnswerError as e:
            if attempt == 2:
                raise AnswerError(f"{name}: failed twice: {e}") from e
            time.sleep(RETRY_PAUSE_S)
        except ClaudeRetryable as e:
            if attempt == 2:
                raise ClaudeRetryable(f"{name}: failed twice: {e}") from e
            time.sleep(RETRY_PAUSE_S)
    raise AssertionError("unreachable")


def write(runner, model: str, payload: dict) -> dict:
    return _call("writer", WRITER_SCHEMA, runner, model, payload)


def judge(runner, model: str, payload: dict) -> dict:
    return _call("judge", JUDGE_SCHEMA, runner, model, payload)


def fresh_check(runner, model: str, payload: dict) -> dict:
    """The user's plan (2026-12-03), item 6: a separate judge call with a new context reads
    the finished page from scratch before release. Same rubric and schema as the judge."""
    system = ((PROMPTS / "fresh_check.md").read_text(encoding="utf-8") + "\n\n"
              + (PROMPTS / "judge.md").read_text(encoding="utf-8"))
    return _call("fresh_check", JUDGE_SCHEMA, runner, model, payload, system=system)


def revise(runner, model: str, payload: dict) -> dict:
    return _call("reviser", WRITER_SCHEMA, runner, model, payload)
