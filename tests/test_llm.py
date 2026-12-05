"""Offline checks for pipeline/llm.py: the `claude -p` runner (uses the Claude Code login).

subprocess is faked. No real call, no login needed.
"""
import json
import runpy
import subprocess
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from pipeline import llm

PLANTED = runpy.run_path(str(Path(__file__).parent / "planted_errors" / "claude_cli_outputs.py"))
SCHEMA = {"type": "object", "properties": {"facts": {"type": "array"}}, "required": ["facts"]}
GOOD = json.dumps({"type": "result", "is_error": False, "structured_output": {"facts": []}})


@pytest.fixture
def fake_run(monkeypatch):
    calls = []

    def install(stdout="", returncode=0, exc=None):
        def run(cmd, **kw):
            calls.append((cmd, kw))
            if exc:
                raise exc
            return NS(stdout=stdout, stderr="", returncode=returncode)
        monkeypatch.setattr(llm.subprocess, "run", run)
        return calls
    return install


def call():
    return llm.claude_code_runner(system="SYS", user="USER-TEXT", schema=SCHEMA, model="m-9")


def test_good_answer_returns_structured_output(fake_run):
    fake_run(GOOD)
    assert call() == {"facts": []}


def test_command_is_headless_without_tools(fake_run):
    calls = fake_run(GOOD)
    call()
    cmd, kw = calls[0]
    assert cmd[0] == "claude" and "-p" in cmd
    assert cmd[cmd.index("--model") + 1] == "m-9"
    assert cmd[cmd.index("--tools") + 1] == ""            # no tools: it only reads the text
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == SCHEMA
    assert cmd[cmd.index("--system-prompt") + 1] == "SYS"
    assert "--no-session-persistence" in cmd
    assert kw["input"] == "USER-TEXT"                      # page text goes via stdin
    assert kw.get("timeout")


def test_api_key_is_not_passed_so_subscription_is_used(fake_run, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-be-used")
    calls = fake_run(GOOD)
    call()
    assert "ANTHROPIC_API_KEY" not in calls[0][1]["env"]


@pytest.mark.parametrize("name", ["LOGIN_ERROR", "MAX_TURNS"])
def test_is_error_raises_runtime_error_with_reason(fake_run, name):
    """PLANT: Claude Code reports an error (not logged in, limits) -> RuntimeError."""
    fake_run(PLANTED[name])
    with pytest.raises(RuntimeError):
        call()


def test_login_error_message_is_readable(fake_run):
    fake_run(PLANTED["LOGIN_ERROR"])
    with pytest.raises(RuntimeError, match="(?i)log"):
        call()


def test_not_json_raises_runtime_error(fake_run):
    """PLANT: garbage on stdout -> RuntimeError."""
    fake_run(PLANTED["NOT_JSON"], returncode=1)
    with pytest.raises(RuntimeError):
        call()


def test_no_structured_output_returns_none(fake_run):
    """PLANT: prose instead of the schema -> None, the extractor then retries."""
    fake_run(PLANTED["NO_STRUCTURED"])
    assert call() is None


def test_timeout_raises_runtime_error(fake_run):
    """PLANT: the command hangs -> RuntimeError, not a crash."""
    fake_run(exc=subprocess.TimeoutExpired(cmd="claude", timeout=1))
    with pytest.raises(RuntimeError, match="(?i)time"):
        call()


def test_missing_cli_raises_runtime_error(fake_run):
    """PLANT: Claude Code not installed -> RuntimeError that says so."""
    fake_run(exc=FileNotFoundError("claude"))
    with pytest.raises(RuntimeError, match="(?i)claude code"):
        call()


# ---- review fixes 2026-12-02: fatal vs retryable, isolation ----

def test_login_error_is_fatal_type(fake_run):
    """PLANT: not logged in -> ClaudeUnavailable, so the run stops instead of repeating."""
    fake_run(PLANTED["LOGIN_ERROR"])
    with pytest.raises(llm.ClaudeUnavailable):
        call()


def test_missing_cli_is_fatal_type(fake_run):
    fake_run(exc=FileNotFoundError("claude"))
    with pytest.raises(llm.ClaudeUnavailable):
        call()


@pytest.mark.parametrize("name", ["OVERLOADED", "RATE_LIMIT"])
def test_overload_and_rate_limit_are_retryable(fake_run, name):
    fake_run(PLANTED[name])
    with pytest.raises(llm.ClaudeRetryable):
        call()


def test_timeout_is_retryable(fake_run):
    fake_run(exc=subprocess.TimeoutExpired(cmd="claude", timeout=1))
    with pytest.raises(llm.ClaudeRetryable):
        call()


def test_json_list_raises_runtime_error(fake_run):
    fake_run("[1, 2]")
    with pytest.raises(RuntimeError):
        call()


def test_runs_in_empty_folder_not_project(fake_run):
    """No project CLAUDE.md or files around the call."""
    calls = fake_run(GOOD)
    call()
    cwd = Path(calls[0][1]["cwd"]).resolve()
    project = Path(__file__).resolve().parent.parent
    assert cwd != Path.cwd().resolve() and project not in [cwd, *cwd.parents]


@pytest.mark.parametrize("var", ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                                 "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"])
def test_other_account_variables_are_stripped(fake_run, monkeypatch, var):
    monkeypatch.setenv(var, "x")
    calls = fake_run(GOOD)
    call()
    assert var not in calls[0][1]["env"]


# ---------- audit 2026-12-05, security: the model name is never read as a flag ----------

@pytest.mark.parametrize("bad", ["--dangerously-skip-permissions", "-p", "", "m 9", "m;rm", None])
def test_plant_a_model_name_that_could_act_as_a_flag_is_refused_before_any_call(fake_run, bad):
    calls = fake_run(GOOD)
    with pytest.raises(llm.ClaudeUnavailable, match="model name"):
        llm.claude_code_runner(system="SYS", user="U", schema=SCHEMA, model=bad)
    assert calls == []


@pytest.mark.parametrize("good", ["claude-opus-5-5", "claude-sonnet-5-5[1m]", "us.anthropic.claude-x:0", "m-9"])
def test_known_good_model_names_still_run(fake_run, good):
    fake_run(GOOD)
    assert llm.claude_code_runner(system="SYS", user="U", schema=SCHEMA, model=good) == {"facts": []}
