"""Extractor agent (Handover §3.3): proposes facts from ONE source; code gates decide later.

The model runner is injected: pipeline.llm.claude_code_runner (Claude Code login) in
pipeline.run, a fake in tests.
Answers are cached by (model, prompt, field list, source text), so reruns are free and
reproducible. Invalid output is retried once, then refused.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from pipeline.facts import MODEL_NAMES
from pipeline.llm import ClaudeRetryable

ROOT = Path(__file__).resolve().parent.parent
PROMPT_PATH = ROOT / "prompts" / "extractor.md"
SCHEMA = {
    "type": "object",
    "properties": {"facts": {"type": "array", "items": {
        "type": "object",
        "properties": {"field": {"type": "string"}, "value": {"type": "string"},
                       "quote": {"type": "string"},
                       "model": {"type": ["string", "null"]}},
        "required": ["field", "value", "quote", "model"]}}},
    "required": ["facts"],
}
REQUIRED = ("field", "value", "quote", "model")
PAUSE_S = 20      # wait before retrying a temporary error (shown on the How it works screen)


class Extractor:
    def __init__(self, runner, model: str, cache_dir: Path, prompt_path: Path | None = None):
        self.runner, self.model = runner, model
        self.pause_s = PAUSE_S                    # wait before retrying a temporary error
        self.cache_dir = Path(cache_dir)
        self.prompt = Path(prompt_path or PROMPT_PATH).read_text(encoding="utf-8")

    def _key(self, text: str, fields: list[dict]) -> str:
        # the whole request (prompt, schema, field + model lists, text) decides the cache key
        blob = json.dumps(self._request(text, fields), ensure_ascii=False,
                          sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:32]

    def _request(self, text: str, fields: list[dict]) -> dict:
        field_list = "\n".join(f"- {f['key']}: {f.get('hint') or f['label']} (scope: {f['scope']})"
                               for f in fields)
        return {"model": self.model, "system": self.prompt, "schema": SCHEMA,
                "user": f"Field list:\n{field_list}\n\n"
                        f"Allowed study models (use exactly one of these, or null):\n"
                        f"{', '.join(MODEL_NAMES)}\n\nPage text:\n<page>\n{text}\n</page>"}

    @staticmethod
    def _parse(answer) -> list[dict]:
        if not isinstance(answer, dict):
            raise ValueError("model gave no structured answer")
        facts = answer.get("facts")
        if not isinstance(facts, list):
            raise ValueError("'facts' is not a list")
        for item in facts:
            if not isinstance(item, dict) or any(k not in item for k in REQUIRED):
                raise ValueError(f"fact misses keys: {item!r}")
        return facts

    def extract(self, source_id: str, text: str, fields: list[dict]) -> list[dict]:
        cache = self.cache_dir / f"{source_id}__{self._key(text, fields)}.json"
        if cache.exists():
            facts = json.loads(cache.read_text(encoding="utf-8"))
        else:
            request, error = self._request(text, fields), None
            for _attempt in range(2):                 # one retry on invalid output
                try:
                    facts = self._parse(self.runner(**request))
                    break
                except ValueError as e:          # wrong format: ask again
                    error = e
                except ClaudeRetryable as e:     # overloaded / limit / timeout: wait, ask again
                    error = e
                    time.sleep(self.pause_s)
            else:
                raise ValueError(f"extractor failed twice for {source_id}: {error}")
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")
        return [{**f, "source_id": source_id} for f in facts]
