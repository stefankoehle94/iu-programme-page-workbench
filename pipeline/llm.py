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
        raise RuntimeError(f"Claude Code gave no JSON object (exit {proc.returncode}): {msg}")
    if out.get("is_error"):
        reason = f"{out.get('api_error_status') or ''} {out.get('result') or out.get('subtype') or 'unknown error'}".strip()
        if FATAL.search(reason):
            raise ClaudeUnavailable(f"Claude Code: {reason}")
        if RETRYABLE.search(reason):
            raise ClaudeRetryable(f"Claude Code: {reason}")
        raise RuntimeError(f"Claude Code error: {reason}")
    return out.get("structured_output")
