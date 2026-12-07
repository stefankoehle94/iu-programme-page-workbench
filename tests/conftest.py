"""Suite-wide safety (code review 2026-12-03): no test may reach a paid or keyed image API.
The fallback keys are removed from the environment for every test; tests that need them pass
their own env and a fake HTTP client (tests/test_image_fallbacks.py)."""
import shutil

import pytest

IMAGE_KEYS = ("PEXELS_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN")


def _isolate_local_state():
    """The checkout's own local Workbench state is neither read nor written by the run:
    data/registry/programmes.yaml (git-ignored) and data/images (untracked programme pictures;
    its shared logo and fonts come from the frozen copy tests/fixtures/site_assets). With them
    present, tests failed in the main checkout only (2026-12-06). Once, at import, so
    module-scoped fixtures see it too; tmp roots keep their own files."""
    import atexit
    import tempfile
    from pathlib import Path

    from pipeline import registry
    from pipeline.images import reuse
    folder = Path(tempfile.mkdtemp(prefix="no_live_state_"))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)

    def redirect(module, name, away):
        real = getattr(module, name)
        setattr(module, name, lambda root=module.ROOT:
                away if Path(root).resolve() == module.ROOT else real(root))

    redirect(registry, "user_path", folder / "programmes.yaml")
    redirect(reuse, "images_dir", folder / "images")
    shutil.copytree(Path(__file__).resolve().parent / "fixtures" / "site_assets",
                    folder / "images" / reuse.SITE)
    return folder / "programmes.yaml"


_REDIRECTED_REGISTRY = _isolate_local_state()


@pytest.fixture(autouse=True)
def _empty_redirected_state():
    """A test that writes at the repo root leaves nothing for the next one."""
    yield
    _REDIRECTED_REGISTRY.unlink(missing_ok=True)
    for made in (_REDIRECTED_REGISTRY.parent / "images").iterdir():
        if made.name != "_site":
            shutil.rmtree(made) if made.is_dir() else made.unlink()


@pytest.fixture(autouse=True)
def _no_image_api_keys(monkeypatch):
    for key in IMAGE_KEYS:
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def _no_repo_source_approvals(monkeypatch, tmp_path_factory):
    """Source evals (2026-12-04): tests never read data/source_approvals.json."""
    from pipeline import source_evals
    monkeypatch.setattr(source_evals, "APPROVALS_PATH",
                        tmp_path_factory.getbasetemp() / "no_source_approvals.json")
    monkeypatch.setattr(source_evals, "EVAL_DIR", tmp_path_factory.getbasetemp() / "source_evals")


# modules that run against the config as shipped (Lighthouse switched off, the user 2026-12-07)
_REAL_LIGHTHOUSE_CONFIG = {"tests.test_golden", "test_golden", "tests.test_lighthouse_off",
                           "test_lighthouse_off"}


@pytest.fixture(autouse=True)
def _lighthouse_on_for_its_own_tests(request, monkeypatch, tmp_path_factory):
    """config/lighthouse.yaml ships with `enabled: false`. The existing Lighthouse tests check the
    code that stays in the repo, so they run against a copy of the config with the switch on; the
    golden files and tests/test_lighthouse_off.py read the shipped file."""
    if request.module.__name__ in _REAL_LIGHTHOUSE_CONFIG:
        return
    from pipeline import lighthouse
    copy = tmp_path_factory.getbasetemp() / "lighthouse_on.yaml"
    if not copy.exists():
        text = lighthouse.CONFIG.read_text(encoding="utf-8")
        assert "\nenabled: false\n" in text
        copy.write_text(text.replace("\nenabled: false\n", "\nenabled: true\n"), encoding="utf-8")
    monkeypatch.setattr(lighthouse, "CONFIG", copy)


@pytest.fixture(autouse=True)
def _no_agent_retry_pause(monkeypatch):
    """The agents' one retry after a bad answer waits 20 s in real runs; tests don't wait."""
    from pipeline.build import agents
    monkeypatch.setattr(agents, "RETRY_PAUSE_S", 0)


# ---------- tests never read live data (audit 2026-12-05, the user's live checkout broke 5 tests) ----------
# Every file a test opens under the repo's own data/ is recorded by an audit hook; a test that
# does so fails, unless tests/live_data_allowlist.txt lists it (owner + reason). Tests use a
# tmp root or tests/fixtures instead. Subprocesses are not seen (they get their own root).
import os as _os
import sys as _sys
from pathlib import Path as _Path

_LIVE = _Path(__file__).resolve().parent.parent / "data"
_LIVE_STR = str(_LIVE) + _os.sep
_HITS: list = []
_STATE = {"on": False}


def _audit(event, args):
    if event == "open" and _STATE["on"] and args and isinstance(args[0], (str, bytes, _os.PathLike)):
        try:
            p = _os.fsdecode(_os.fspath(args[0]))
        except (TypeError, ValueError):
            return
        if p.startswith(_LIVE_STR) or _os.path.abspath(p).startswith(_LIVE_STR) \
                or _os.path.realpath(p).startswith(_os.path.realpath(_LIVE) + _os.sep):
            _HITS.append(p)


_sys.addaudithook(_audit)


def _allowed_live() -> set:
    f = _Path(__file__).resolve().parent / "live_data_allowlist.txt"
    if not f.exists():
        return set()
    return {ln.split("#", 1)[0].strip() for ln in f.read_text(encoding="utf-8").splitlines()
            if ln.split("#", 1)[0].strip()}


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    """On before any fixture of the test runs (module-scoped ones included)."""
    _HITS.clear()
    _STATE["on"] = True


def _rel(h: str) -> str:
    for p in (h, _os.path.realpath(h)):
        try:
            return str(_Path(p).resolve().relative_to(_LIVE.parent))
        except ValueError:
            continue
    return h


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item):
    _STATE["on"] = False


@pytest.fixture(autouse=True)
def _no_live_data(request):
    yield
    hits = sorted({_rel(h) for h in _HITS})
    report = _os.environ.get("LIVE_DATA_REPORT")
    if hits and report:
        with open(report, "a", encoding="utf-8") as fh:
            fh.write(f"{request.node.nodeid}\t{' '.join(hits)}\n")
        return
    if hits and request.node.nodeid.split("::")[0] not in _allowed_live() \
            and "reads_live_data_on_purpose" not in request.keywords:
        pytest.fail(f"this test read live data (use a tmp root or tests/fixtures): {hits[:5]}",
                    pytrace=False)


@pytest.fixture
def live_hits():
    """The live-data opens recorded so far in this test (for the rule's planted test)."""
    return _HITS


@pytest.fixture
def live_allowlist():
    return _allowed_live()
