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


@pytest.fixture(autouse=True)
def _no_agent_retry_pause(monkeypatch):
    """The agents' one retry after a bad answer waits 20 s in real runs; tests don't wait."""
    from pipeline.build import agents
    monkeypatch.setattr(agents, "RETRY_PAUSE_S", 0)
