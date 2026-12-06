"""Personalisation Part C1: the local server resolves the view per request (spec §6.5, decision 10).
Tmp root only; hostile input is never echoed; no cookie."""
import http.client
import io
import json
import shutil
import threading
from contextlib import redirect_stderr
from pathlib import Path

import pytest
import yaml

from pipeline import lighthouse
from pipeline.personalise import live
from pipeline.serve import leads, server
from tests.evals.check_cases import good_page
from tests.test_personalise_view_checks import with_variants

REPO = Path(__file__).resolve().parents[1]
STAGES = {"default": "keep", "deciding": "none"}
BODY_SECONDARY = 'data-cta="secondary"'


def _write(root, interests=None, plain=False):
    d = root / "data/pages/zz-test"
    d.mkdir(parents=True, exist_ok=True)
    (d / "default.html").write_text("<html><head></head><body>STATIC DEFAULT</body></html>", "utf-8")
    page = good_page() if plain else with_variants(good_page(), stages=STAGES)
    (d / "page.json").write_text(json.dumps(page), "utf-8")
    if interests is not None:
        (d / "live_variants.json").write_text(json.dumps({"interests": interests}), "utf-8")


@pytest.fixture
def site(tmp_path):
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config/settings.yaml", tmp_path / "config/settings.yaml")
    (tmp_path / "config/programmes.yaml").write_text(
        yaml.safe_dump({"programmes": [{"slug": "zz-test", "name": "Test"}]}), encoding="utf-8")
    _write(tmp_path, interests=["cost"])
    srv = server.make_server(root=tmp_path, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield tmp_path, srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def get(port, path, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path, headers=headers or {})
    r = c.getresponse()
    return r.status, r.getheaders(), r.read().decode("utf-8")


def test_no_params_serves_default(site):
    _, port = site
    status, headers, body = get(port, "/p/zz-test/")
    assert status == 200 and "Hook cost" not in body and "Hook default" in body
    assert 'rel="canonical"' not in body            # the plain URL needs none


def test_live_interest_served_personalised(site):
    _, port = site
    status, _, body = get(port, "/p/zz-test/?intent=cost")
    assert status == 200 and "Hook cost" in body


def test_not_live_interest_serves_default(site):
    root, port = site
    _write(root, interests=[])                      # nothing approved yet
    _, _, body = get(port, "/p/zz-test/?intent=cost")
    assert "Hook cost" not in body and "Hook default" in body
    (root / "data/pages/zz-test/live_variants.json").unlink()   # missing file = none live
    _, _, body = get(port, "/p/zz-test/?intent=cost")
    assert "Hook cost" not in body


def test_stage_applies_even_when_interest_not_live(site):
    root, port = site
    _write(root, interests=[])
    _, _, early = get(port, "/p/zz-test/?intent=cost&stage=exploring")
    _, _, late = get(port, "/p/zz-test/?intent=cost&stage=deciding")
    assert "Hook cost" not in late
    assert early.count(BODY_SECONDARY) == late.count(BODY_SECONDARY) + 1   # second button gone


@pytest.mark.parametrize("qs", [
    "intent=%3Cscript%3EHOSTILEMARK&stage=%00&ch=%22%3E%3Cimg%20src=HOSTILEMARK%3E",
    "intent=HOSTILEMARK" + "a" * 5000, "intent=x&intent=cost&utm_term=HOSTILEMARK", "%ZZ=%%",
    "intent[]=cost", "lt=%3Cscript%3EHOSTILEMARK"])
def test_hostile_param_200_default_not_echoed(site, qs):
    _, port = site
    err = io.StringIO()
    with redirect_stderr(err):
        status, _, body = get(port, "/p/zz-test/?" + qs, {"Referer": "http://evil.test/HOSTILEMARK"})
    assert status == 200
    for raw in ("HOSTILEMARK", "evil.test"):
        assert raw not in body and raw not in err.getvalue()
    assert "Hook cost" not in body


def test_canonical_link_present(site):
    _, port = site
    for qs in ("?intent=cost", "?intent=nonsense", "?x=1"):
        _, _, body = get(port, "/p/zz-test/" + qs)
        assert body.count('<link rel="canonical" href="/p/zz-test/">') == 1, qs


def test_canonical_on_page_without_variants_too(site):
    root, port = site
    _write(root, plain=True)
    status, _, body = get(port, "/p/zz-test/?intent=cost")
    assert status == 200 and "STATIC DEFAULT" in body
    assert body.count('<link rel="canonical" href="/p/zz-test/">') == 1


def test_page_without_variants_served_as_built(site):
    root, port = site
    _write(root, plain=True)
    _, _, body = get(port, "/p/zz-test/")
    assert body == (root / "data/pages/zz-test/default.html").read_text("utf-8")


def test_no_set_cookie_header(site):
    _, port = site
    for path in ("/p/zz-test/", "/p/zz-test/?intent=cost&ch=search", "/danke"):
        _, headers, _ = get(port, path)
        assert not [k for k, _ in headers if k.lower() == "set-cookie"]


# ---- lead token (ruling 2) -------------------------------------------------------

def _lead(root):
    return leads.save_lead("zz-test", {"email": "a@example.test", "first_name": "A"}, root=root)


def test_valid_lead_token_is_deciding(site):
    root, port = site
    token = leads.lead_token(_lead(root))
    _, _, with_token = get(port, f"/p/zz-test/?lt={token}")
    _, _, without = get(port, "/p/zz-test/")
    assert with_token.count(BODY_SECONDARY) == without.count(BODY_SECONDARY) - 1


def test_random_lead_token_is_not_deciding(site):
    root, port = site
    _lead(root)
    _, _, base = get(port, "/p/zz-test/")
    for lt in ("0123456789abcdef", "x", "a" * 400, "../../etc/passwd"):
        _, _, body = get(port, f"/p/zz-test/?lt={lt}")
        assert body.count(BODY_SECONDARY) == base.count(BODY_SECONDARY)


def test_known_lead_without_lead_file_is_false(tmp_path):
    assert leads.known_lead(tmp_path, "zz-test", "0123456789abcdef") is False
    assert leads.known_lead(tmp_path, "../x", "0123456789abcdef") is False


def test_token_comes_from_the_lead_not_a_guess(tmp_path):
    a = leads.lead_token({"programme": "zz-test", "email": "a@example.test"})
    b = leads.lead_token({"programme": "zz-test", "email": "A@example.test "})
    c = leads.lead_token({"programme": "zz-test", "email": "b@example.test"})
    assert a == b and a != c and len(a) == 16


# ---- log (ruling 5) --------------------------------------------------------------

def test_log_names_the_winning_signal_without_raw_values(site):
    _, port = site
    err = io.StringIO()
    with redirect_stderr(err):
        get(port, "/p/zz-test/?intent=cost&ch=search&stage=deciding")
        get(port, "/p/zz-test/?intent=SECRETVALUE")
    log = err.getvalue()
    assert "interest from link" in log and "SECRETVALUE" not in log and "127.0.0.1" not in log


# ---- live.py ---------------------------------------------------------------------

def test_live_segments_reads_and_survives_bad_files(tmp_path):
    assert live.live_segments(tmp_path, "zz-test") == set()
    d = tmp_path / "data/pages/zz-test"
    d.mkdir(parents=True)
    f = d / "live_variants.json"
    f.write_text('{"interests": ["cost", "no_abitur", 5]}', "utf-8")
    assert live.live_segments(tmp_path, "zz-test") == {"cost", "no_abitur"}
    for bad in ("{not json", "[]", '{"interests": "cost"}', '{"interests": null}'):
        f.write_text(bad, "utf-8")
        assert live.live_segments(tmp_path, "zz-test") == set()
    assert live.live_segments(tmp_path, "../evil") == set()


# ---- lighthouse (ruling 4) -------------------------------------------------------

def test_lighthouse_views_prefer_live_interests(tmp_path):
    page = with_variants(good_page(), interests=("default", "cost", "no_abitur"), stages=STAGES)
    cfg = lighthouse.load_lighthouse_config()
    assert lighthouse.lighthouse_views(page, 3, cfg)[1][0] == "cost"          # fallback: hero hooks
    got = lighthouse.lighthouse_views(page, 3, cfg, live=["no_abitur"])
    assert {i for i, _ in got if i != "default"} == {"no_abitur"}
    assert lighthouse.lighthouse_views(page, 3, cfg, live=[]) == [
        ("default", s) for _, s in lighthouse.lighthouse_views(page, 3, cfg)]
