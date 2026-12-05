"""The hygiene suite (code audit, the user 2026-12-05: "make sure findings aren't carried over
or repeated"). It stops audit findings coming back. Each rule has a checker, a planted error it
must catch, and a run over the real code (app/ and pipeline/) that must find nothing.

  1 yaml.load without a safe loader            4 markup built from unescaped values (f-string, +, %, .format), st.html from a raw value
  2 shell=True, os.system, os.popen            5 vulture findings outside tests/vulture_allowlist.py
  3 hashlib md5/sha1 without usedforsecurity   6 bandit medium/high outside tests/bandit_allowlist.yaml
  7 coverage: Build's tests/coverage_floor.py + config/coverage.yaml (planted cases here)
  8 golden files regenerated without a logged, reasoned update (tests/golden/GOLDEN_UPDATE.md)
  9 a test reading the repo's live data/ (tests/conftest.py audit hook; tests/live_data_allowlist.txt)
 10 a reader of the programme files other than pipeline/registry.py (registry split 2026-12-05)
A programme name in code is tests/test_programme_agnostic.py (not repeated here).
"""
import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
CODE = [REPO / "app", REPO / "pipeline"]
BIN = Path(sys.executable).parent


def _files():
    return sorted(f for d in CODE for f in d.rglob("*.py"))


def _name(func) -> str:
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def _owner(func) -> str:
    return getattr(func.value, "id", "") if isinstance(func, ast.Attribute) else ""


def _kw(call, arg):
    return next((k.value for k in call.keywords if k.arg == arg), None)


# ---------- the rules: source text -> list of findings ----------
# Each rule resolves import aliases (import yaml as y; from hashlib import sha1) and treats a
# flag that isn't a literal (shell=flag, unsafe_allow_html=x) as unsafe.

MARK = "# html-safe:"          # a line that builds HTML from values escaped elsewhere says why


def _aliases(tree, module: str) -> tuple[set, dict]:
    """(names bound to the module, {local name: function name} imported from it)."""
    mods, funcs = {module}, {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.asname or a.name for a in n.names if a.name == module}
        elif isinstance(n, ast.ImportFrom) and n.module == module:
            funcs.update({a.asname or a.name: a.name for a in n.names})
    return mods, funcs


def _called(n, mods, funcs) -> str | None:
    """The module function this call reaches (yaml.load, y.load or a bare imported load)."""
    if isinstance(n.func, ast.Attribute) and _owner(n.func) in mods:
        return n.func.attr
    if isinstance(n.func, ast.Name) and n.func.id in funcs:
        return funcs[n.func.id]
    return None


def _literal(v, value) -> bool:
    return isinstance(v, ast.Constant) and v.value is value


def unsafe_yaml(src: str) -> list[str]:
    tree = ast.parse(src)
    mods, funcs = _aliases(tree, "yaml")
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and _called(n, mods, funcs) in ("load", "load_all", "full_load",
                                                                     "unsafe_load", "full_load_all"):
            loader = _kw(n, "Loader") or (n.args[1] if len(n.args) > 1 else None)
            if loader is None or _name(loader) not in ("SafeLoader", "CSafeLoader"):
                out.append(f"line {n.lineno}: yaml.{_called(n, mods, funcs)} without SafeLoader")
    return out


def shell_calls(src: str) -> list[str]:
    tree = ast.parse(src)
    mods, funcs = _aliases(tree, "os")
    out = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        sh = _kw(n, "shell")
        if sh is not None and not _literal(sh, False):
            out.append(f"line {n.lineno}: shell={ast.unparse(sh)}")
        if _called(n, mods, funcs) in ("system", "popen"):
            out.append(f"line {n.lineno}: os.{_called(n, mods, funcs)}")
    return out


def weak_hashes(src: str) -> list[str]:
    tree = ast.parse(src)
    mods, funcs = _aliases(tree, "hashlib")
    out = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        name = _called(n, mods, funcs)
        if name == "new":
            arg = n.args[0] if n.args else _kw(n, "name")
            name = str(arg.value).lower() if isinstance(arg, ast.Constant) else "new(<not a literal>)"
        if name in ("md5", "sha1", "new(<not a literal>)") and \
                not _literal(_kw(n, "usedforsecurity"), False):
            out.append(f"line {n.lineno}: hashlib.{name} without usedforsecurity=False")
    return out


SAFE_CALLS = {"escape", "_e", "esc", "quote", "len", "int", "round", "float"}
TAG = __import__("re").compile(r"<(?:[a-zA-Z][a-zA-Z0-9]*[\s>/]|/[a-zA-Z])")


def _safe(e) -> bool:
    """A value that cannot carry markup: a constant, escape()/quote(), a number, or a *_html
    builder (each escapes its own data and is itself checked by this rule)."""
    if isinstance(e, ast.Constant):
        return True
    if isinstance(e, ast.Call):
        n = _name(e.func)
        return n in SAFE_CALLS or n.endswith("_html")
    if isinstance(e, ast.IfExp):
        return _safe(e.body) and _safe(e.orelse)
    if isinstance(e, ast.BinOp):
        return _safe(e.left) and _safe(e.right)
    if isinstance(e, ast.JoinedStr):
        return all(_safe(v.value) for v in e.values if isinstance(v, ast.FormattedValue))
    return False


def _marked(lines, node) -> bool:
    return any(MARK in lines[i - 1] for i in range(node.lineno, (node.end_lineno or node.lineno) + 1))


def _literal_text(n) -> str:
    return "".join(v.value for v in n.values if isinstance(v, ast.Constant) and isinstance(v.value, str))


def unescaped_html(src: str) -> list[str]:
    tree, lines = ast.parse(src), src.splitlines()
    out = []
    for n in ast.walk(tree):
        # every f-string that builds markup escapes its values
        if isinstance(n, ast.JoinedStr) and TAG.search(_literal_text(n)) and not _marked(lines, n):
            out += [f"line {n.lineno}: {ast.unparse(v.value)}" for v in n.values
                    if isinstance(v, ast.FormattedValue) and not _safe(v.value)]
        # "<p>%s</p>" % x and "<p>{}</p>".format(x) never carry a raw value
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod) and isinstance(n.left, ast.Constant) \
                and isinstance(n.left.value, str) and TAG.search(n.left.value) and not _marked(lines, n):
            out.append(f"line {n.lineno}: % formatting of markup")
        if isinstance(n, ast.Call) and _name(n.func) == "format" and isinstance(n.func, ast.Attribute) \
                and isinstance(n.func.value, ast.Constant) and isinstance(n.func.value.value, str) \
                and TAG.search(n.func.value.value) and not _safe_args(n) and not _marked(lines, n):
            out.append(f"line {n.lineno}: .format() of markup")
        # "<p>" + x: a raw value glued to markup
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add) and not _marked(lines, n):
            for side, other in ((n.left, n.right), (n.right, n.left)):
                if isinstance(side, ast.Constant) and isinstance(side.value, str) \
                        and TAG.search(side.value) and isinstance(other, (ast.Name, ast.Subscript,
                                                                          ast.Attribute)) \
                        and not _name(other).endswith("html"):
                    out.append(f"line {n.lineno}: markup + {ast.unparse(other)}")
        # what reaches the browser as HTML: st.html(...) and unsafe_allow_html
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Attribute) and n.value.attr == "html" \
                and _owner(n.value) == "st":
            out.append(f"line {n.lineno}: st.html bound to another name")
        if not isinstance(n, ast.Call):
            continue
        allow = _kw(n, "unsafe_allow_html")
        if allow is not None and not _literal(allow, False) and not _literal(allow, True):
            out.append(f"line {n.lineno}: unsafe_allow_html={ast.unparse(allow)}")
        if _name(n.func) == "html" or _literal(allow, True):
            for a in [*n.args, *(k.value for k in n.keywords if k.arg == "body")]:
                if isinstance(a, (ast.Name, ast.Attribute, ast.Subscript)) and \
                        not _name(a).endswith("html") and not _marked(lines, n):
                    out.append(f"line {n.lineno}: html from {ast.unparse(a)} (build it with a "
                               "*_html function, or escape it in the f-string)")
    return out


def _safe_args(call) -> bool:
    return all(_safe(a) for a in [*call.args, *(k.value for k in call.keywords)])


RULES = {"yaml": unsafe_yaml, "shell": shell_calls, "hash": weak_hashes, "html": unescaped_html}

PLANTED = {
    "yaml": ["import yaml\nyaml.load(open('x'))\n", "import yaml\nyaml.full_load('a: 1')\n",
             "import yaml\nyaml.load('a', Loader=yaml.Loader)\n", "import yaml as y\ny.load('a')\n",
             "from yaml import load\nload('a')\n", "from yaml import unsafe_load as u\nu('a')\n"],
    "shell": ["import subprocess\nsubprocess.run('ls', shell=True)\n", "import os\nos.system('ls')\n",
              "import subprocess\nflag = True\nsubprocess.run('ls', shell=flag)\n",
              "from os import system\nsystem('ls')\n"],
    "hash": ["import hashlib\nhashlib.md5(b'x')\n", "import hashlib\nhashlib.sha1(b'x').hexdigest()\n",
             "import hashlib\nhashlib.new('md5', b'x')\n", "from hashlib import sha1\nsha1(b'x')\n",
             "import hashlib as h\nh.md5(b'x')\n", "import hashlib\nn = 'md5'\nhashlib.new(n, b'x')\n"],
    "html": ["import streamlit as st\nx = '<b>'\nst.html(f'<p>{x}</p>')\n",
             "import streamlit as st\nx = 1\nst.markdown(f'<i>{x}</i>', unsafe_allow_html=True)\n",
             "x = '<b>'\nbody = f'<p>{x}</p>'\n",                          # built first, shown later
             "import streamlit as st\nx = '<b>'\nst.html(x)\n",
             "import streamlit as st\nx = '<b>'\nst.html(body=x)\n",
             "x = '<b>'\ny = '<p>' + x + '</p>'\n",
             "x = '<b>'\ny = '<p>%s</p>' % x\n", "x = '<b>'\ny = '<p>{}</p>'.format(x)\n",
             "import streamlit as st\nh = st.html\n",
             "from streamlit import html\nx = '<b>'\nhtml(x)\n",
             "import streamlit as st\nflag = True\nst.markdown('x', unsafe_allow_html=flag)\n"],
}
CLEAN = {
    "yaml": "import yaml\nyaml.safe_load('a: 1')\nyaml.load('a', Loader=yaml.SafeLoader)\n",
    "shell": "import subprocess\nsubprocess.run(['ls'])\nsubprocess.run(['ls'], shell=False)\n",
    "hash": "import hashlib\nhashlib.sha1(b'x', usedforsecurity=False)\nhashlib.sha256(b'x')\n",
    "html": "import streamlit as st\nfrom html import escape\nx = '<b>'\n"
            "st.html(f'<p>{escape(x)}</p>' + f'{len(x)}' + card_html({'a': x}))\n"
            "rows_html = f'<li>{escape(x)}</li>'\nst.html(rows_html)\n"
            "body = f'<p>{x}</p>'  # html-safe: x is escaped by the caller\n"
            "st.markdown('plain', unsafe_allow_html=False)\n",
}


@pytest.mark.parametrize("rule", RULES)
def test_plant_each_rule_catches_its_error(rule):
    for src in PLANTED[rule]:
        assert RULES[rule](src), f"{rule} missed: {src!r}"
    assert RULES[rule](CLEAN[rule]) == [], f"{rule} flags clean code"


SCOPE = {"html": [REPO / "app"]}          # markup reaches the browser only from the Workbench


@pytest.mark.parametrize("rule", RULES)
def test_real_code_follows_each_rule(rule):
    files = sorted(f for d in SCOPE.get(rule, CODE) for f in d.rglob("*.py"))
    found = [f"{f.relative_to(REPO)} {x}" for f in files
             for x in RULES[rule](f.read_text(encoding="utf-8"))]
    assert found == [], "\n".join(found)


# ---------- 5 vulture: no new orphan code ----------

def _vulture(*paths) -> str:
    r = subprocess.run([str(BIN / "vulture"), *map(str, paths), "--min-confidence", "60"],
                       capture_output=True, text=True, cwd=REPO, timeout=300)
    assert r.returncode in (0, 3), r.stderr          # 3 = findings
    return r.stdout.strip()


def test_no_new_orphan_code():
    out = _vulture(*CODE, REPO / "tests" / "vulture_allowlist.py")
    assert out == "", ("Orphan code: remove it, or mark it '# kept for <doc §>' and list it in "
                       "tests/vulture_allowlist.py with a reason.\n" + out)


def test_plant_orphan_function_is_found(tmp_path):
    (tmp_path / "mod.py").write_text("def used():\n    return 1\n\n\ndef forgotten_helper():\n"
                                     "    return 2\n\n\nprint(used())\n")
    assert "forgotten_helper" in _vulture(tmp_path, REPO / "tests" / "vulture_allowlist.py")


# ---------- 6 bandit: no medium/high issue outside the allowlist ----------

ALLOW_BANDIT = REPO / "tests" / "bandit_allowlist.yaml"


def _bandit(*paths) -> list[dict]:
    r = subprocess.run([str(BIN / "bandit"), "-q", "-r", *map(str, paths), "-ll", "-f", "json"],
                       capture_output=True, text=True, cwd=REPO, timeout=300)
    return json.loads(r.stdout or "{}").get("results", [])


def _allowed() -> set:
    data = yaml.safe_load(ALLOW_BANDIT.read_text(encoding="utf-8")) or {}
    for e in data.get("allow") or []:
        assert e.get("reason"), f"bandit allowlist entry without a reason: {e}"
    return {(e["test_id"], e["file"]) for e in data.get("allow") or []}


def test_no_bandit_medium_or_high():
    allowed = _allowed()
    found = [f"{r['test_id']} {r['issue_severity']} {Path(r['filename']).as_posix()}:{r['line_number']} "
             f"{r['issue_text']}" for r in _bandit(*CODE)
             if (r["test_id"], Path(r["filename"]).as_posix()) not in allowed]
    assert found == [], "\n".join(found)


def test_plant_bandit_finds_a_shell_call(tmp_path):
    (tmp_path / "bad.py").write_text("import subprocess\nsubprocess.call('ls ' + input(), shell=True)\n")
    assert any(r["test_id"].startswith("B60") for r in _bandit(tmp_path))


# ---------- 8 the golden baseline changes only on purpose ----------

def golden_problem(folder: Path, log: Path) -> str | None:
    """Why the golden files aren't a logged, reasoned update, or None."""
    from tests.golden import snapshot as S
    last = S.last_entry(log)
    if last is None:
        return "no update logged in GOLDEN_UPDATE.md"
    if len(last["reason"]) < 10:
        return "the last golden update has no reason"
    if S.golden_hash(folder) != last["hash"]:
        return ("tests/golden/ changed without a logged update: run python -m tests.golden.snapshot "
                '--reason "<what changed; diff reviewed>" (never edit or regenerate it silently)')
    return None


def test_golden_files_match_their_last_logged_update():
    from tests.golden import snapshot as S
    assert golden_problem(S.HERE, S.LOG) is None, golden_problem(S.HERE, S.LOG)


def test_plant_silent_golden_regeneration_is_caught(tmp_path):
    import shutil
    from tests.golden import snapshot as S
    for name in S.FILES.values():
        shutil.copy(S.HERE / name, tmp_path / name)
    shutil.copy(S.LOG, tmp_path / "log.md")
    assert golden_problem(tmp_path, tmp_path / "log.md") is None
    (tmp_path / "page.json").write_text((tmp_path / "page.json").read_text() + " ")
    assert "without a logged update" in golden_problem(tmp_path, tmp_path / "log.md")
    (tmp_path / "log.md").write_text("- 2026-12-05 · sha256 " + S.golden_hash(tmp_path) + " · ok\n")
    assert "no reason" in golden_problem(tmp_path, tmp_path / "log.md")
    (tmp_path / "log.md").write_text("# nothing logged\n")
    assert "no update logged" in golden_problem(tmp_path, tmp_path / "log.md")


def test_plant_snapshot_without_a_reason_writes_nothing(monkeypatch):
    from tests.golden import snapshot as S
    monkeypatch.setattr(S, "build", lambda: (_ for _ in ()).throw(AssertionError("must not build")))
    assert S.main([]) == 2 and S.main(["--reason", "x"]) == 2


# ---------- 7 coverage floors: Build's checker (tests/coverage_floor.py, config/coverage.yaml) ----------
# The run itself is slow and on request:
#     pytest -q --cov=app --cov=pipeline --cov-report=json:coverage.json
#     python -m tests.coverage_floor coverage.json

def _report(**pct):
    return {"files": {f: {"summary": {"percent_covered": v, "num_statements": 100,
                                      "covered_lines": int(v)}} for f, v in pct.items()}}


def test_plant_coverage_floors_catch_each_miss():
    from tests.coverage_floor import below
    cfg = {"module_min": 70, "total_min": 90, "max_drop": 2, "areas": ["app", "pipeline/run.py"],
           "allow_below": {"pipeline/run.py": "pure CLI entry point"},
           "baseline": {"app/a.py": 95.0, "app/gone.py": 80.0}}
    got = below(_report(**{"app/a.py": 92.0, "app/b.py": 60.0, "pipeline/run.py": 50.0}), cfg)
    assert "app/b.py: 60% < 70%" in got                          # under the module floor
    assert not [g for g in got if g.startswith("pipeline/run.py")]  # allowed, with a reason
    assert any(g.startswith("app/a.py: 92.0% fell more than 2") for g in got)
    assert "app/gone.py: not measured (baseline 80.0%)" in got
    assert any(g.startswith("total:") for g in got)
    assert below(_report(**{"x/y.py": 99.0}), cfg) == [
        "no measured file in the configured areas: coverage not run (never a pass)"]
    cfg["allow_below"] = {"pipeline/run.py": ""}
    assert "pipeline/run.py: allowed below the floor without a reason" in below(
        _report(**{"pipeline/run.py": 95.0}), cfg)


def test_every_baseline_module_is_in_an_area():
    cfg = yaml.safe_load((REPO / "config/coverage.yaml").read_text(encoding="utf-8"))
    areas = tuple(cfg["areas"])
    assert [f for f in cfg.get("baseline") or {} if not f.startswith(areas)] == []
    assert [f for f in cfg.get("allow_below") or {} if not f.startswith(areas)] == []


# ---------- 9 tests never read live data ----------

@pytest.mark.reads_live_data_on_purpose
def test_plant_a_live_data_read_is_seen(live_hits):
    """The audit hook records an open under the repo's data/; any other test doing this fails."""
    live = REPO / "data" / "planted_live_read.json"
    try:
        open(live, encoding="utf-8")
    except OSError:
        pass                                   # the attempt is what counts, the file needn't exist
    assert any("planted_live_read.json" in h for h in live_hits)


def test_live_data_allowlist_entries_exist_and_say_why(live_allowlist):
    lines = [ln for ln in (REPO / "tests/live_data_allowlist.txt").read_text().splitlines()
             if ln.strip() and not ln.startswith("#")]
    for ln in lines:
        path, _, why = ln.partition("#")
        assert (REPO / path.strip()).exists(), f"allowlisted file is gone: {path.strip()}"
        assert ":" in why and len(why.split(":", 1)[1].strip()) > 10, f"no owner/reason: {ln}"
    assert {ln.partition("#")[0].strip() for ln in lines} == live_allowlist


# ---------- 10 one reader for the programmes ----------

PROGRAMME_FILES = ("programmes.yaml", "config/programmes.yaml", "data/registry/programmes.yaml")


def programme_file_paths(src: str) -> list[str]:
    """A path to a programme file anywhere but pipeline/registry.py: a string that IS the file
    name (or ends in /programmes.yaml), as used in a path join or an open. Sentences that only
    mention the file (docstrings, messages, help texts) are not paths."""
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and \
                (n.value in PROGRAMME_FILES or n.value.endswith("/programmes.yaml")
                 and " " not in n.value):
            out.append(f"line {n.lineno}: {n.value!r}: use pipeline.registry.programme_list")
    return out


def test_plant_a_second_programme_reader_is_caught():
    for src in ("from pathlib import Path\nPath('config/programmes.yaml').read_text()\n",
                "ROOT = 1\nx = ROOT / 'config' / 'programmes.yaml'\n",
                "load('programmes.yaml')\n", "p = root / 'data/registry/programmes.yaml'\n"):
        assert programme_file_paths(src), src
    assert programme_file_paths('"""Reads config/programmes.yaml."""\nerr = "not in config/programmes.yaml"\n') == []


def test_only_the_registry_opens_the_programme_files():
    found = [f"{f.relative_to(REPO)} {x}" for f in _files()
             if f != REPO / "pipeline" / "registry.py"
             for x in programme_file_paths(f.read_text(encoding="utf-8"))]
    assert found == [], "\n".join(found)
