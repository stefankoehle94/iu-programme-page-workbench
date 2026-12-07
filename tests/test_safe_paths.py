"""Audit 2026-12-05, security: a file path built from a slug, page id or source id never
leaves its folder. A planted "../" (or a slash, a backslash, an empty name) is refused with a
ValueError, which the Workbench already shows as a card with the reason. No network."""
import pytest

from pipeline.build import faq, feedback
from pipeline.build.command import source_hash
from pipeline.build.safe_path import segment

PLANTED = ["../etc", "..", "a/b", "a\\b", "", " ", "x/../../y", "/abs", ".hidden", None]


@pytest.mark.parametrize("bad", PLANTED)
def test_plant_a_traversing_name_is_refused(bad):
    with pytest.raises(ValueError):
        segment(bad)


REAL_LONG_ID = ("src_kmk-org_bildungsministerkonferenz_themen_hochschulen-und-wissenschaft_"
                "hochschulzugang-hochschulreife-ueber-berufliche-bildungsgaenge-html")   # as long as real kmk.org ids (136+ chars)


@pytest.mark.parametrize("good", ["soziale-arbeit", "t", "testprogramm", "src_hub", "Q1", "a_b-c", REAL_LONG_ID])
def test_known_good_names_pass_unchanged(good):
    assert segment(good) == good


def test_plant_faq_paths_refuse_traversal(tmp_path):
    with pytest.raises(ValueError):
        faq.path_for("../../outside", tmp_path)
    with pytest.raises(ValueError):
        faq.log_changes("../x", [{"a": 1}], tmp_path)
    assert not (tmp_path.parent / "x.changes.jsonl").exists()


def test_plant_feedback_paths_refuse_traversal(tmp_path):
    with pytest.raises(ValueError):
        feedback.read_log(tmp_path, "../x")
    with pytest.raises(ValueError):
        feedback.wishes(tmp_path, "../../x")


def test_plant_a_source_id_cannot_read_outside_sources(tmp_path):
    (tmp_path / "data" / "secret").mkdir(parents=True)
    (tmp_path / "data" / "secret" / "text.txt").write_text("x")
    with pytest.raises(ValueError):
        source_hash(tmp_path, "../secret")



def test_a_glossary_term_fact_has_no_saved_source_and_no_hash(tmp_path):
    """F3 2026-12-07: a page that cites a glossary term (source_id "term:ects") crashed every
    rebuild at Write. A term is not a saved source folder: it gets no hash, and nothing crashes."""
    from pipeline.build.terms import fact_id
    tid = fact_id({"id": "ects"})
    assert tid.startswith("term:")
    assert source_hash(tmp_path, tid) is None


def test_plant_a_traversal_hidden_behind_a_term_prefix_still_builds_no_path(tmp_path):
    (tmp_path / "data" / "secret").mkdir(parents=True)
    (tmp_path / "data" / "secret" / "text.txt").write_text("x")
    assert source_hash(tmp_path, "term:../../secret") is None       # no path is ever built
    with pytest.raises(ValueError):
        source_hash(tmp_path, "../secret")                             # the path check stays

# ---------- no secret in a log (audit 2026-12-05) ----------

def test_plant_a_key_inside_an_image_provider_error_is_masked():
    from pipeline.images.stock import _safe_error
    env = {"PEXELS_API_KEY": "pk-SECRET-1", "CLOUDFLARE_API_TOKEN": "cf-SECRET-2",
           "CLOUDFLARE_ACCOUNT_ID": "acct9"}
    e = RuntimeError("GET https://api.cloudflare.com/client/v4/accounts/acct9/ai/run "
                     "Authorization: Bearer cf-SECRET-2 key=pk-SECRET-1")
    text = _safe_error(e, env)
    assert "SECRET" not in text and "acct9" not in text and "RuntimeError" in text


def test_a_plain_error_without_keys_is_kept_as_is():
    from pipeline.images.stock import _safe_error
    assert _safe_error(ValueError("HTTP 500"), {}) == "ValueError: HTTP 500"
