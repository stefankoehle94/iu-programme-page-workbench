"""Personalisation Part C1b: the ad keyword picks the interest (spec decision 12).
Tmp root only; the raw keyword is never echoed, logged or stored."""
import copy
import http.client
import io
import json
import shutil
import threading
from contextlib import redirect_stderr
from pathlib import Path

import pytest
import yaml

from pipeline.build.inputs import load_build_config
from pipeline.personalise.place import keyword_interest, place
from pipeline.personalise.spec import load_fact_fields, load_spec, validate_spec
from pipeline.serve import server
from pipeline.util import read_yaml
from tests.evals.check_cases import good_page
from tests.test_personalise_view_checks import with_variants

REPO = Path(__file__).resolve().parents[1]
SPEC = load_spec()
TABLE = SPEC["ad_keyword_interest"]
KMAP = [{"keyword": "soziale arbeit studieren ohne abitur", "topic": "admission"},
        {"keyword": "soziale arbeit studium kosten", "topic": "cost"},
        {"keyword": "soziale arbeit studieren", "topic": "basics"},
        {"keyword": "soziale arbeit master voraussetzungen", "topic": "admission"}]


def _page(*offered):
    alts = {i: {"hook": f"Hook {i}"} for i in ("default", *offered)}
    return {"variants": {"slots": {"hero_hook": {"alternatives": alts}}}}


def test_ohne_abitur_keyword_gives_no_abitur():
    assert keyword_interest("Soziale Arbeit  studieren OHNE Abitur ", KMAP, TABLE) == "no_abitur"
    assert keyword_interest("soziale arbeit master voraussetzungen", KMAP, TABLE) == "first_degree"


def test_cost_keyword_gives_cost():
    assert keyword_interest("soziale arbeit studium kosten", KMAP, TABLE) == "cost"


def test_unknown_keyword_default():
    secret = "SECRETKEYWORD"
    assert keyword_interest(secret, KMAP, TABLE) is None
    assert keyword_interest("soziale arbeit studieren", KMAP, TABLE) is None   # topic not mapped
    assert keyword_interest("x", None, TABLE) is None and keyword_interest(None, KMAP, TABLE) is None
    placed = place({"keyword": secret, "keyword_map": KMAP}, SPEC, _page("cost"))
    assert placed["interest"] == "default" and secret not in json.dumps(placed)


def test_keyword_reason_names_topic_not_keyword():
    placed = place({"keyword": "soziale arbeit studium kosten", "keyword_map": KMAP}, SPEC, _page("cost"))
    assert placed["interest"] == "cost" and "interest from ad keyword (topic cost)" in placed["reasons"]
    assert "kosten" not in json.dumps(placed["reasons"])


def test_intent_beats_keyword():
    s = {"intent": "no_abitur", "keyword": "soziale arbeit studium kosten", "keyword_map": KMAP}
    assert place(s, SPEC, _page("cost", "no_abitur"))["interest"] == "no_abitur"
    s["profile"] = {"interest": "cost"}
    s["intent"] = "no_abitur"
    assert place(s, SPEC, _page("cost", "no_abitur"))["interest"] == "cost"     # profile first


def test_keyword_interest_not_offered_falls_through():
    s = {"keyword": "soziale arbeit studium kosten", "keyword_map": KMAP}
    placed = place(s, SPEC, _page("no_abitur"))
    assert placed["interest"] == "default"
    assert any("ad keyword interest not offered" in r for r in placed["reasons"])


def test_spec_rejects_unknown_topic():
    spec = copy.deepcopy(SPEC)
    spec["ad_keyword_interest"].append({"topic": "no_such_topic", "interest": "cost"})
    errors = validate_spec(spec, load_build_config(), load_fact_fields(),
                           read_yaml(REPO / "config/page_types.yaml"))
    assert any("no_such_topic" in e for e in errors)
    spec = copy.deepcopy(SPEC)
    spec["ad_keyword_interest"].append({"topic": "cost", "interest": "no_such_interest"})
    assert any("no_such_interest" in e for e in validate_spec(
        spec, load_build_config(), load_fact_fields(), read_yaml(REPO / "config/page_types.yaml")))
    assert validate_spec(SPEC, load_build_config(), load_fact_fields(),
                         read_yaml(REPO / "config/page_types.yaml")) == []


# ---- server ----------------------------------------------------------------------

@pytest.fixture
def site(tmp_path):
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config/settings.yaml", tmp_path / "config/settings.yaml")
    (tmp_path / "config/programmes.yaml").write_text(
        yaml.safe_dump({"programmes": [{"slug": "zz-test", "name": "Test"}]}), encoding="utf-8")
    d = tmp_path / "data/pages/zz-test"
    d.mkdir(parents=True)
    (d / "default.html").write_text("<html><head></head><body>STATIC</body></html>", "utf-8")
    (d / "page.json").write_text(json.dumps(
        with_variants(good_page(), stages={"default": "keep", "deciding": "none"})), "utf-8")
    (d / "live_variants.json").write_text(json.dumps({"interests": ["cost"]}), "utf-8")
    (tmp_path / "data/keywords").mkdir(parents=True)
    (tmp_path / "data/keywords/zz-test.json").write_text(json.dumps({"keywords": KMAP}), "utf-8")
    srv = server.make_server(root=tmp_path, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield tmp_path, srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def get(port, path):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path)
    r = c.getresponse()
    return r.status, r.read().decode("utf-8")


def test_canonical_on_utm_url(site):
    _, port = site
    for qs in ("?utm_term=soziale+arbeit+studium+kosten", "?keyword=soziale+arbeit+studium+kosten&utm_source=g"):
        status, body = get(port, "/p/zz-test/" + qs)
        assert status == 200 and "Hook cost" in body
        assert body.count('<link rel="canonical" href="/p/zz-test/">') == 1


def test_missing_or_broken_keyword_map_is_ignored_with_reason(site):
    root, port = site
    f = root / "data/keywords/zz-test.json"
    for content in (None, "{not json", json.dumps({"keywords": "oops"})):
        if content is None:
            f.unlink()
        else:
            f.write_text(content, "utf-8")
        err = io.StringIO()
        with redirect_stderr(err):
            status, body = get(port, "/p/zz-test/?utm_term=SECRETKEYWORD")
        assert status == 200 and "Hook cost" not in body and "Hook default" in body
        assert "SECRETKEYWORD" not in body and "SECRETKEYWORD" not in err.getvalue()
        assert "keyword map" in err.getvalue()


def test_log_names_topic_not_keyword(site):
    _, port = site
    err = io.StringIO()
    with redirect_stderr(err):
        get(port, "/p/zz-test/?utm_term=soziale%20arbeit%20studium%20kosten")
    log = err.getvalue()
    assert "interest from ad keyword (topic cost)" in log and "kosten" not in log
