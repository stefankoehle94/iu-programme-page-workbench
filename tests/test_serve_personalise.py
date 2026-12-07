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
    token = _lead(root)["token"]
    _, _, with_token = get(port, f"/p/zz-test/?lt={token}")
    _, _, without = get(port, "/p/zz-test/")
    assert with_token.count(BODY_SECONDARY) == without.count(BODY_SECONDARY) - 1


def test_random_lead_token_is_not_deciding(site):
    root, port = site
    _lead(root)
    _, _, base = get(port, "/p/zz-test/")
    for lt in ("0123456789abcdef" * 2, "x", "a" * 400, "../../etc/passwd"):
        _, _, body = get(port, f"/p/zz-test/?lt={lt}")
        assert body.count(BODY_SECONDARY) == base.count(BODY_SECONDARY)


def test_known_lead_without_lead_file_is_false(tmp_path):
    assert leads.known_lead(tmp_path, "zz-test", "0123456789abcdef" * 2) is False
    assert leads.known_lead(tmp_path, "../x", "0123456789abcdef" * 2) is False


def test_token_is_random_per_lead_and_not_derived_from_the_email(tmp_path):
    import hashlib
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config/settings.yaml", tmp_path / "config/settings.yaml")
    (tmp_path / "config/programmes.yaml").write_text(
        yaml.safe_dump({"programmes": [{"slug": "zz-test", "name": "Test"}]}), encoding="utf-8")
    one = leads.save_lead("zz-test", {"email": "a@example.test", "phone": "1"}, root=tmp_path)
    two = leads.save_lead("zz-test", {"email": "a@example.test", "phone": "2"}, root=tmp_path)
    assert one["token"] != two["token"] and len(one["token"]) == 32
    assert leads.known_lead(tmp_path, "zz-test", one["token"])
    same = leads.save_lead("zz-test", {"email": "a@example.test", "phone": "1"}, root=tmp_path)
    assert same["token"] == one["token"]                       # dedup unchanged
    for algo in ("sha256", "sha1", "md5"):
        for text in ("a@example.test", "zz-test\na@example.test", "zz-testa@example.test"):
            full = hashlib.new(algo, text.encode()).hexdigest()
            assert one["token"] not in full and two["token"] not in full


def test_lead_saved_before_tokens_is_not_a_known_lead(tmp_path):
    f = tmp_path / "data/leads"
    f.mkdir(parents=True)
    (f / "zz-test.jsonl").write_text('{"programme": "zz-test", "email": "a@example.test"}\n', "utf-8")
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config/settings.yaml", tmp_path / "config/settings.yaml")
    assert leads.known_lead(tmp_path, "zz-test", "0" * 32) is False


# ---- crash fallback and no leak ----------------------------------------------------

def test_invalid_page_json_serves_static_default(site):
    root, port = site
    (root / "data/pages/zz-test/page.json").write_text("{not json", "utf-8")
    status, _, body = get(port, "/p/zz-test/?intent=cost")
    assert status == 200 and "STATIC DEFAULT" in body
    assert "Traceback" not in body and "JSONDecodeError" not in body


@pytest.mark.parametrize("target", ["resolve", "render"])
def test_crash_in_resolve_or_render_serves_static_default(site, monkeypatch, target):
    root, port = site
    if target == "resolve":
        monkeypatch.setattr(server, "resolve", lambda *a, **k: (_ for _ in ()).throw(KeyError("SECRETKEY")))
    else:
        import pipeline.build.render as r
        monkeypatch.setattr(r, "render", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("SECRETKEY")))
    err = io.StringIO()
    with redirect_stderr(err):
        status, _, body = get(port, "/p/zz-test/?intent=cost")
    assert status == 200 and "STATIC DEFAULT" in body and "SECRETKEY" not in body
    assert ("KeyError" if target == "resolve" else "RuntimeError") in err.getvalue()
    assert "SECRETKEY" not in err.getvalue()


def test_no_leak_of_other_alternatives(site):
    root, port = site
    page = with_variants(good_page(), interests=("default", "cost", "no_abitur"), stages=STAGES)
    page["variants"]["slots"]["hero_hook"]["alternatives"]["no_abitur"]["text"] = "OTHERHOOK"
    page["variants"]["slots"]["slot_tool"]["arm_blocks"]["calculator"]["questions"] = ["ARMBLOCKMARK"]
    (root / "data/pages/zz-test/page.json").write_text(json.dumps(page), "utf-8")
    _write_live = root / "data/pages/zz-test/live_variants.json"
    _write_live.write_text(json.dumps({"interests": ["cost", "no_abitur"]}), "utf-8")
    _, _, body = get(port, "/p/zz-test/?intent=cost")
    assert "Hook cost" in body
    for raw in ("OTHERHOOK", '"variants"', "ARMBLOCKMARK", "arm_blocks"):
        assert raw not in body


def test_static_page_logs_a_line(site):
    root, port = site
    _write(root, plain=True)
    err = io.StringIO()
    with redirect_stderr(err):
        get(port, "/p/zz-test/?intent=HOSTILEMARK")
    assert "no variants: static page" in err.getvalue() and "HOSTILEMARK" not in err.getvalue()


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


def test_view_data_carries_the_in_visit_moves_from_config(site):
    import re
    _, port = site
    _, _, body = get(port, "/p/zz-test/?intent=cost")
    view = json.loads(re.search(r'id="iu-view"[^>]*>(.*?)</script>', body, re.S).group(1))
    assert view["moves"] == {"cost_table_opened": "comparing", "model_link_opened": "comparing",
                             "finder_finished": "deciding"}


def test_personalised_html_refuses_a_hostile_slug(tmp_path):
    for bad in ("../x", "a/b", "..", ""):
        with pytest.raises(ValueError):
            server.personalised_html(tmp_path, bad, {}, None, None)


def test_mark_live_then_unmark_changes_what_the_server_serves(site):
    root, port = site
    _write(root, interests=[], plain=False)
    page = json.loads((root / "data/pages/zz-test/page.json").read_text("utf-8"))
    page["variants"]["slots"]["hero_hook"]["alternatives"]["no_abitur"] = {"text": "Hook no_abitur"}
    (root / "data/pages/zz-test/page.json").write_text(json.dumps(page), "utf-8")
    assert "Hook no_abitur" not in get(port, "/p/zz-test/?intent=no_abitur")[2]
    live.set_live(root, "zz-test", "no_abitur", True)
    assert "Hook no_abitur" in get(port, "/p/zz-test/?intent=no_abitur")[2]
    live.set_live(root, "zz-test", "no_abitur", False)
    assert "Hook no_abitur" not in get(port, "/p/zz-test/?intent=no_abitur")[2]
