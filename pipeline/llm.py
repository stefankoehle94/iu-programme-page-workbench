"""Model runner that uses the local Claude Code login (subscription), not an API key.

One headless call: `claude -p` with a fixed answer format (JSON schema) and no tools, so
the model can only read the text we send. Decided with Stefan on 2026-12-02.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile

TIMEOUT_S = 300
MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/\[\]-]{0,99}")   # audit 2026-12-05
# Variables that would send the call to another account or provider instead of the login.
ACCOUNT_VARS = {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"}
FATAL = re.compile(r"(?i)log ?in|/login|auth|credential|unauthori[sz]ed|forbidden")
RETRYABLE = re.compile(r"(?i)overload|rate.?limit|usage limit|timeout|timed out|5\d\d|529")


class ClaudeUnavailable(RuntimeError):
    """Fatal: Claude Code missing, not logged in or not allowed. Stop the whole run."""


class ClaudeRetryable(RuntimeError):
    """Temporary: overloaded, rate or usage limit, timeout. Worth one retry after a pause."""


def claude_code_runner(*, system: str, user: str, schema: dict, model: str,
                       timeout: int = TIMEOUT_S) -> dict | None:
    """Structured answer as a dict, or None if the model answered without the format.

    Raises RuntimeError when Claude Code is missing, not logged in, times out or errors.
    """
    if not isinstance(model, str) or not MODEL_NAME.fullmatch(model):   # never read as a flag
        raise ClaudeUnavailable(f"Not a valid model name in config/models.yaml: {model!r}")
    cmd = ["claude", "-p", "--output-format", "json",
           "--json-schema", json.dumps(schema, ensure_ascii=False),
           "--model", model, "--system-prompt", system,
           "--tools", "", "--no-session-persistence",
           "--strict-mcp-config", "--setting-sources", ""]
    env = {k: v for k, v in os.environ.items() if k not in ACCOUNT_VARS}
    with tempfile.TemporaryDirectory() as empty:          # no project files or CLAUDE.md
        try:
            proc = subprocess.run(cmd, input=user, capture_output=True, text=True,
                                  timeout=timeout, env=env, cwd=empty)
        except FileNotFoundError as e:
            raise ClaudeUnavailable("Claude Code is not installed (command 'claude' not found)") from e
        except subprocess.TimeoutExpired as e:
            raise ClaudeRetryable(f"Claude Code timed out after {timeout} s") from e
    try:
        out = json.loads(proc.stdout)
    except (json.JSONDecodeError, TypeError):
        out = None
    if not isinstance(out, dict):
        msg = (proc.stdout or proc.stderr or "").strip()[:300]
        if FATAL.search(msg):                # e.g. "Invalid API key · Please run /login"
            raise ClaudeUnavailable(f"Claude Code is not logged in or not allowed: {msg}")
        if RETRYABLE.search(msg):
            raise ClaudeRetryable(f"Claude Code: {msg}")
        raise RuntimeError(f"Claude Code gave no JSON object (exit {proc.returncode}): {msg}")
    if out.get("is_error"):
        reason = f"{out.get('api_error_status') or ''} {out.get('result') or out.get('subtype') or 'unknown error'}".strip()
        if FATAL.search(reason):
            raise ClaudeUnavailable(f"Claude Code: {reason}")
        if RETRYABLE.search(reason):
            raise ClaudeRetryable(f"Claude Code: {reason}")
        raise RuntimeError(f"Claude Code error: {reason}")
    return out.get("structured_output")


# ---------- Phase 10: one cache for every model call (approved 2026-12-02) ----------
# Same request (model, system, user, schema) -> the stored answer, no model call. That makes a
# second run reproduce the first, and a fresh clone rebuild the pages without a login. The
# cache is committed to git (Stefan's choice). Errors and format-less answers are never stored.

from pathlib import Path  # noqa: E402
import hashlib  # noqa: E402
import time  # noqa: E402

LLM_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache" / "llm"


def request_key(*, system: str, user: str, schema: dict, model: str) -> str:
    blob = json.dumps([model, system, user, schema], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _fits(answer, schema: dict) -> bool:
    """A dict that fits the schema: only such an answer is stored or served from the cache."""
    import jsonschema
    if not isinstance(answer, dict):
        return False
    try:
        jsonschema.validate(answer, schema)
    except jsonschema.ValidationError:
        return False
    return True


def cached_runner(runner, cache_dir: Path = LLM_CACHE_DIR):
    """Wrap a runner (same call signature as claude_code_runner) with the answer cache."""
    cache_dir = Path(cache_dir)

    def run(*, system: str, user: str, schema: dict, model: str, **kw):
        key = request_key(system=system, user=user, schema=schema, model=model)
        path = cache_dir / key[:2] / f"{key}.json"
        try:
            hit = json.loads(path.read_text(encoding="utf-8"))["answer"]
            if _fits(hit, schema):
                return hit
        except (OSError, ValueError, KeyError, TypeError):
            pass                                    # missing or broken: ask the model
        answer = runner(system=system, user=user, schema=schema, model=model, **kw)
        if _fits(answer, schema):                   # a bad answer is never stored (audit 2026-12-05)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{key}.{os.getpid()}.{time.monotonic_ns()}.tmp")
            tmp.write_text(json.dumps({"model": model, "answer": answer}, ensure_ascii=False,
                                      sort_keys=True, indent=1) + "\n", encoding="utf-8")
            tmp.replace(path)
        return answer

    return run
