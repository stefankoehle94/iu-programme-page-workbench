"""Suite-wide safety (code review 2026-12-03): no test may reach a paid or keyed image API.
The fallback keys are removed from the environment for every test; tests that need them pass
their own env and a fake HTTP client (tests/test_image_fallbacks.py)."""
import pytest

IMAGE_KEYS = ("PEXELS_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN")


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


def pytest_addoption(parser):
    parser.addoption("--coverage-floors", action="store_true", default=False,
                     help="run the slow coverage gate (tests/test_hygiene.py, audit 2026-12-05)")


def pytest_collection_modifyitems(config, items):
    """The coverage gate runs the whole suite again: only on request, so the suite stays fast."""
    if config.getoption("--coverage-floors"):
        return
    skip = pytest.mark.skip(reason="not run: opt-in, use pytest --coverage-floors -m coverage_floor")
    for item in items:
        if "coverage_floor" in item.keywords:
            item.add_marker(skip)
