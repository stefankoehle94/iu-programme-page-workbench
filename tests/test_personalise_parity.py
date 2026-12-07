"""The Workbench link tester and the local server must agree: same (interest, stage) for the same
link, and the preview HTML equals the served HTML (one source: server.effective_view)."""
import json
import re

import pytest

from app import variants_view as VV
from pipeline.personalise.resolve import DEFAULT, STAGES
from pipeline.serve import server
from pipeline.serve.server import query_params
from tests.test_app_variants_view import SPEC, make_page

LIVE = {"cost", "no_abitur"}
KW = [{"keyword": "studium kosten", "topic": "cost"},
      {"keyword": "studium ohne abitur", "topic": "admission"}]
CASES = [
    ("intent", "/p/zz/?intent=cost", None),
    ("intent not offered", "/p/zz/?intent=first_degree", None),
    ("stage", "/p/zz/?stage=deciding", None),
    ("keyword", "/p/zz/?keyword=Studium%20Kosten", None),
    ("utm_term + model_ad", "/p/zz/?utm_term=studium+ohne+abitur&ch=model_ad", None),
    ("ai referrer", "/p/zz/", "https://chatgpt.com/"),
    ("bogus stage", "/p/zz/?intent=cost&stage=bogus", None),
    ("email", "/p/zz/?ch=email", "https://mail.google.com/x"),
]


@pytest.fixture
def site(tmp_path):
    page = make_page()
    d = tmp_path / "data/pages/zz"
    d.mkdir(parents=True)
    (d / "page.json").write_text(json.dumps(page), "utf-8")
    (d / "live_variants.json").write_text(json.dumps({"interests": sorted(LIVE)}), "utf-8")
    (tmp_path / "data/keywords").mkdir(parents=True)
    (tmp_path / "data/keywords/zz.json").write_text(json.dumps({"keywords": KW}), "utf-8")
    return tmp_path, page


def _served(html):
    return json.loads(re.search(r'id="iu-view"[^>]*>(.*?)</script>', html, re.S).group(1))


@pytest.mark.parametrize("name,url,ref", CASES, ids=[c[0] for c in CASES])
def test_tester_and_server_agree(site, name, url, ref):
    root, page = site
    html, _ = server.personalised_html(root, "zz", query_params(url), ref, None)
    v = _served(html)
    t = VV.try_link(url, ref, page, SPEC, keyword_map=KW, live=LIVE)
    assert (t["interest"], t["stage"]) == (v["interest"], v["stage"])
    assert VV.preview_html(page, t["interest"], t["stage"], {}, SPEC) == html


def test_a_stage_the_page_lacks_keeps_the_interest_in_both(site):
    root, page = site
    page["variants"]["slots"]["second_cta"]["alternatives"].pop("deciding")
    (root / "data/pages/zz/page.json").write_text(json.dumps(page), "utf-8")
    url = "/p/zz/?intent=cost&stage=deciding"
    html, _ = server.personalised_html(root, "zz", query_params(url), None, None)
    t = VV.try_link(url, None, page, SPEC, live=LIVE)
    assert (t["interest"], t["stage"]) == ("cost", STAGES[0]) == (_served(html)["interest"], _served(html)["stage"])
    assert t["interest"] != DEFAULT
