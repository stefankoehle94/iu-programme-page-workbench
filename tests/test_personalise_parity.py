"""The Workbench preview and the local server must agree: the preview of the view a link gets equals
the served HTML (one source: server.effective_view), and the served page never carries the
Workbench's change highlight."""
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
def test_preview_and_server_agree(site, name, url, ref):
    root, page = site
    html, _ = server.personalised_html(root, "zz", query_params(url), ref, None)
    v = _served(html)
    assert VV.preview_html(page, v["interest"], v["stage"], SPEC) == html
    assert VV.HIGHLIGHT_ID not in html                    # the highlight exists in the Workbench preview only


def test_a_stage_the_page_lacks_keeps_the_interest(site):
    root, page = site
    page["variants"]["slots"]["second_cta"]["alternatives"].pop("deciding")
    (root / "data/pages/zz/page.json").write_text(json.dumps(page), "utf-8")
    html, _ = server.personalised_html(root, "zz", query_params("/p/zz/?intent=cost&stage=deciding"), None, None)
    assert (_served(html)["interest"], _served(html)["stage"]) == ("cost", STAGES[0])
    assert _served(html)["interest"] != DEFAULT
