"""Personalisation Part C2: the page script, consent bar and in-visit stage changes (spec §6.1,
§6.2, §6.5, §7a.5). Real headless Chromium (Playwright) against the local server on a tmp root;
skipped with a reason when no browser is installed. No live data."""
import copy
import json
import shutil
import threading
from pathlib import Path

import pytest
import yaml

from pipeline.build.render import render
from pipeline.personalise.resolve import resolve
from pipeline.serve import server
from tests.evals.check_cases import good_page
from tests.test_personalise_view_checks import with_variants

REPO = Path(__file__).resolve().parents[1]
STAGES = {"default": "keep", "exploring": "brochure", "comparing": "advisor", "deciding": "none"}
URL = "/p/zz-test/"


def _browser_ok():
    try:
        from pipeline.browser import playwright_renderer
        return playwright_renderer() is not None
    except Exception:  # noqa: BLE001
        return False


needs_browser = pytest.mark.skipif(not _browser_ok(), reason="Playwright/Chromium not installed")


def _page():
    p = with_variants(good_page(), stages=STAGES)
    p["variants"]["steps"]["advisor"] = {"label": "Studienberatung vereinbaren", "href": "#advisor"}
    for s in p["sections"]:
        if s["key"] == "cost":
            s["key"] = "cost_time"
    p["cost_time"] = {"rows": [{"model": "Fernstudium", "fact_ids": ["f_price_fern"],
                                "price": {"value": "359 €", "fact_id": "f_price_fern"}}]}
    p["variants"]["slots"]["slot_tool"]["alternatives"]["default"]["block"] = \
        copy.deepcopy(good_page()["interactive"])
    return p


def _serve(tmp_path, page, interests=None):
    (tmp_path / "config").mkdir(exist_ok=True)
    shutil.copy(REPO / "config/settings.yaml", tmp_path / "config/settings.yaml")
    (tmp_path / "config/programmes.yaml").write_text(
        yaml.safe_dump({"programmes": [{"slug": "zz-test", "name": "Test"}]}), encoding="utf-8")
    d = tmp_path / "data/pages/zz-test"
    d.mkdir(parents=True)
    (d / "default.html").write_text("<html><head></head><body>STATIC</body></html>", "utf-8")
    (d / "page.json").write_text(json.dumps(page), "utf-8")
    if interests is not None:
        (d / "live_variants.json").write_text(json.dumps({"interests": interests}), "utf-8")
    srv = server.make_server(root=tmp_path, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def port(tmp_path):
    (tmp_path / "config").mkdir()
    shutil.copy(REPO / "config/settings.yaml", tmp_path / "config/settings.yaml")
    (tmp_path / "config/programmes.yaml").write_text(
        yaml.safe_dump({"programmes": [{"slug": "zz-test", "name": "Test"}]}), encoding="utf-8")
    d = tmp_path / "data/pages/zz-test"
    d.mkdir(parents=True)
    (d / "default.html").write_text("<html><head></head><body>STATIC</body></html>", "utf-8")
    (d / "page.json").write_text(json.dumps(_page()), "utf-8")
    srv = server.make_server(root=tmp_path, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


@pytest.fixture(scope="module")
def chromium():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def ctx(chromium):
    c = chromium.new_context()
    yield c
    c.close()


def open_page(ctx, port, path=URL):
    page = ctx.new_page()
    page.route("**/*", lambda r: r.continue_() if "127.0.0.1" in r.request.url else r.abort())
    page.goto(f"http://127.0.0.1:{port}{path}")
    page.wait_for_load_state("networkidle")
    return page


def storage(page):
    return page.evaluate("localStorage.length + sessionStorage.length")


def secondaries(page):
    return page.evaluate("""[...document.querySelectorAll('[data-cta="secondary"]')]
        .filter(b => !b.closest('.site-header')).map(b => b.textContent.trim())""")


def stage(page):
    return page.evaluate("document.body.dataset.stage")


def open_cost(page):
    page.click('[data-cost-time] td')


def click_model_link(page):
    page.evaluate("""() => { const a = document.querySelector('a[data-model-link]');
        a.addEventListener('click', e => e.preventDefault()); a.click(); }""")


# --- nothing before "Ja", "Nein" = same page ---------------------------------------------------
@needs_browser
def test_no_storage_before_ja(ctx, port):
    page = open_page(ctx, port)
    assert storage(page) == 0 and page.evaluate("document.cookie") == ""
    assert page.is_visible("#consent")
    open_cost(page)
    assert storage(page) == 0 and ctx.cookies() == []


@needs_browser
def test_nein_writes_nothing(ctx, port):
    page = open_page(ctx, port)
    before = secondaries(page)
    page.click('button[data-consent="nein"]')
    assert not page.is_visible("#consent") and storage(page) == 0
    open_cost(page)
    page.check("input[type=radio]")
    assert storage(page) == 0 and ctx.cookies() == []
    assert before == ["Studienbroschüre anfordern"]   # the same page as without the bar


@needs_browser
def test_buttons_equal(ctx, port):
    page = open_page(ctx, port)
    ja, nein = (page.evaluate("""s => { const e = document.querySelector(s), c = getComputedStyle(e),
        r = e.getBoundingClientRect();
        return [c.width, c.height, c.backgroundColor, c.color, c.fontSize, c.fontWeight, c.boxShadow,
                Math.round(r.top)]; }""", f'button[data-consent="{k}"]') for k in ("ja", "nein"))
    assert ja == nein


@needs_browser
def test_consent_bar_links_the_iu_privacy_page(ctx, port):
    page = open_page(ctx, port)
    link = page.evaluate("""() => { const a = document.querySelector('#consent a');
        return a && [a.href, a.rel, a.closest('p') !== null]; }""")
    assert link and link[0] == "https://www.iu.de/datenschutz/" and "noopener" in link[1] and link[2]


@needs_browser
def test_page_does_not_change_before_first_input(ctx, port):
    page = open_page(ctx, port)
    same = page.evaluate("""async () => {
        const html = await (await fetch(location.href)).text();
        const doc = new DOMParser().parseFromString(html, 'text/html');
        // the lead form's own script (multi-step) is not ours: leave it out
        const strip = r => { r.querySelectorAll('[data-lead]').forEach(e => e.remove()); return r.innerHTML; };
        return strip(doc.querySelector('main')) === strip(document.querySelector('main'))
            && doc.body.dataset.stage === document.body.dataset.stage; }""")
    assert same


# --- in-visit changes -------------------------------------------------------------------------
@needs_browser
def test_section_open_reorders_without_reload(ctx, port):
    page = open_page(ctx, port)
    page.evaluate("window.__same_page = 1")
    hook = page.inner_text("[data-hook]")
    assert stage(page) == "exploring" and secondaries(page) == ["Studienbroschüre anfordern"]
    open_cost(page)
    assert stage(page) == "comparing"
    assert secondaries(page) == ["Studienberatung vereinbaren"]
    assert page.inner_text("[data-hook]") == hook
    assert page.evaluate("window.__same_page") == 1                  # no reload


@needs_browser
def test_stage_only_moves_up(ctx, port):
    page = open_page(ctx, port, URL + "?stage=deciding")
    assert stage(page) == "deciding" and secondaries(page) == []
    open_cost(page)
    click_model_link(page)
    assert stage(page) == "deciding" and secondaries(page) == []
    page2 = open_page(ctx, port, URL + "?stage=comparing")
    page2.check("input[type=radio]")
    assert stage(page2) == "deciding"
    open_cost(page2)                                              # a lower move changes nothing
    assert stage(page2) == "deciding" and secondaries(page2) == []


@needs_browser
def test_cost_table_opened_moves_to_comparing(ctx, port):
    page = open_page(ctx, port)
    open_cost(page)
    assert stage(page) == "comparing"


@needs_browser
def test_model_link_opened_moves_to_comparing(ctx, port):
    page = open_page(ctx, port)
    click_model_link(page)
    assert stage(page) == "comparing"


@needs_browser
def test_finder_done_moves_to_deciding(ctx, port):
    page = open_page(ctx, port)
    page.check("input[type=radio]")
    assert stage(page) == "deciding" and secondaries(page) == []


# --- consent: reopen, save, return ------------------------------------------------------------
@needs_browser
def test_footer_link_reopens_consent(ctx, port):
    page = open_page(ctx, port)
    page.click('button[data-consent="ja"]')
    assert page.evaluate("localStorage.getItem('iu_profile')")
    page.click("[data-consent-reopen]")
    assert page.is_visible("#consent")
    page.click('button[data-consent="nein"]')
    assert page.evaluate("localStorage.getItem('iu_profile')") is None
    open_cost(page)                                              # no saving after Nein
    assert storage(page) == 0


@needs_browser
def test_ja_saves_profile_and_return_visit_uses_it(ctx, port):
    page = open_page(ctx, port)
    page.click('button[data-consent="ja"]')
    open_cost(page)
    p = json.loads(page.evaluate("localStorage.getItem('iu_profile')"))
    assert set(p) == {"visitor_id", "interest", "stage", "finder", "model", "visits", "saved_at"}
    assert p["stage"] == "comparing" and p["visits"] == 1 and len(p["visitor_id"]) >= 16
    page.close()
    back = open_page(ctx, port)                                  # plain URL, same browser
    assert "stage=comparing" in back.url
    assert stage(back) == "comparing" and secondaries(back) == ["Studienberatung vereinbaren"]
    assert not back.is_visible("#consent")
    again = json.loads(back.evaluate("localStorage.getItem('iu_profile')"))
    assert again["visits"] == 2 and again["visitor_id"] == p["visitor_id"]
    assert ctx.cookies() == []


@needs_browser
def test_old_or_broken_profile_is_dropped(ctx, port):
    old = {"visitor_id": "a" * 32, "interest": "cost", "stage": "deciding", "finder": {},
           "model": "", "visits": 3, "saved_at": "2020-01-01T00:00:00.000Z"}
    for raw in (json.dumps(old), "{not json"):
        page = ctx.new_page()
        page.goto(f"http://127.0.0.1:{port}{URL}")               # same origin, then plant
        page.evaluate("raw => localStorage.setItem('iu_profile', raw)", raw)
        page.goto(f"http://127.0.0.1:{port}{URL}")
        page.wait_for_load_state("networkidle")
        assert page.evaluate("localStorage.getItem('iu_profile')") is None
        assert page.is_visible("#consent") and "stage=" not in page.url
        page.close()


# --- no browser needed -----------------------------------------------------------------------
def test_hostile_label_stays_inside_the_data_block():
    p = _page()
    p["variants"]["steps"]["advisor"]["label"] = "</script><img src=x onerror=HOSTILE>"
    html = render(resolve(p, "default", "exploring"))
    assert "</script><img" not in html and "<img src=x onerror=HOSTILE>" not in html
    assert "HOSTILE" in html.split('id="iu-view">')[1].split("</script>")[0]


def test_static_page_without_a_view_gets_no_script_or_bar():
    html = render(good_page())
    assert "iu-view" not in html and 'id="consent"' not in html and "iu_profile" not in html


def test_script_has_no_external_address_cookie_or_network_call():
    js = (REPO / "templates/personalise.js").read_text("utf-8")
    for bad in ("http:", "https:", "document.cookie", "fetch(", "XMLHttpRequest", "sendBeacon"):
        assert bad not in js


# --- fix round 1 -----------------------------------------------------------------------------
@needs_browser
def test_swapped_arm_keeps_its_primary_after_a_stage_move(ctx, tmp_path):
    from pipeline.personalise.resolve import resolve as real_resolve
    page_json = _page()
    page_json["variants"]["slots"]["cta_swap"] = {"group": "test", "alternatives": {
        "default": {"value": "standard"}, "swapped": {"value": "swapped"}}}
    srv = _serve(tmp_path, page_json)
    try:
        orig = server.resolve
        server.resolve = lambda page, interest, stage, arms=None: real_resolve(
            page, interest, stage, {"cta_swap": "swapped"})
        try:
            page = open_page(ctx, srv.server_address[1])
            before = page.text_content('[data-cta="primary"]')
            assert before == "Studienbroschüre anfordern"          # the brochure is the primary
            open_cost(page)
            assert stage(page) == "comparing"
            assert page.text_content('[data-cta="primary"]') == before
            assert "Studienplatz sichern" in secondaries(page)     # the swapped secondary stays
        finally:
            server.resolve = orig
    finally:
        srv.shutdown()
        srv.server_close()


@needs_browser
def test_moves_come_from_the_spec_not_the_script(ctx, tmp_path):
    """Planted: the cost table moves to deciding in a tmp spec; the page follows the spec."""
    spec = yaml.safe_load((REPO / "config/personalisation.yaml").read_text("utf-8"))
    spec["signals"]["stage_rules"]["moves_up"]["cost_table_opened"] = "deciding"
    (tmp_path / "config").mkdir()
    (tmp_path / "config/personalisation.yaml").write_text(yaml.safe_dump(spec), "utf-8")
    srv = _serve(tmp_path, _page())
    try:
        page = open_page(ctx, srv.server_address[1])
        open_cost(page)
        assert stage(page) == "deciding" and secondaries(page) == []
    finally:
        srv.shutdown()
        srv.server_close()


@needs_browser
def test_event_missing_from_the_spec_moves_nothing(ctx, tmp_path):
    spec = yaml.safe_load((REPO / "config/personalisation.yaml").read_text("utf-8"))
    del spec["signals"]["stage_rules"]["moves_up"]["model_link_opened"]
    (tmp_path / "config").mkdir()
    (tmp_path / "config/personalisation.yaml").write_text(yaml.safe_dump(spec), "utf-8")
    srv = _serve(tmp_path, _page())
    try:
        page = open_page(ctx, srv.server_address[1])
        click_model_link(page)
        assert stage(page) == "exploring"
    finally:
        srv.shutdown()
        srv.server_close()


def test_script_names_no_stage():
    js = (REPO / "templates/personalise.js").read_text("utf-8")
    for name in ("exploring", "comparing", "deciding"):
        assert f'"{name}"' not in js


def _count_navigations(page):
    navs = []
    page.on("framenavigated", lambda f: navs.append(f.url) if f == page.main_frame else None)
    return navs


def _plant_profile(ctx, port, **over):
    p = {"visitor_id": "b" * 32, "interest": "cost", "stage": "comparing", "finder": {},
         "model": "", "visits": 1, "saved_at": "2099-01-01T00:00:00.000Z"}
    p.update(over)
    from datetime import datetime, timezone
    p["saved_at"] = datetime.now(timezone.utc).isoformat()
    page = ctx.new_page()
    page.goto(f"http://127.0.0.1:{port}{URL}")
    page.evaluate("raw => localStorage.setItem('iu_profile', raw)", json.dumps(p))
    page.close()
    return p


@pytest.fixture
def port_cost_not_live(tmp_path):
    srv = _serve(tmp_path, _page(), interests=[])
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


@needs_browser
def test_return_visit_with_interest_not_live_reloads_exactly_once(ctx, port_cost_not_live):
    port = port_cost_not_live
    _plant_profile(ctx, port)
    page = ctx.new_page()
    navs = _count_navigations(page)
    page.route("**/*", lambda r: r.continue_() if "127.0.0.1" in r.request.url else r.abort())
    page.goto(f"http://127.0.0.1:{port}{URL}")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    assert len(navs) == 2                       # the plain load, then one replace; no loop
    assert "intent=cost" in page.url and stage(page) == "comparing"
    assert not page.is_visible("#consent")


@needs_browser
def test_stage_already_in_the_url_means_no_reload(ctx, port):
    _plant_profile(ctx, port, interest="default")
    page = ctx.new_page()
    navs = _count_navigations(page)
    page.goto(f"http://127.0.0.1:{port}{URL}?stage=comparing")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    assert len(navs) == 1 and stage(page) == "comparing"


@needs_browser
def test_visitor_id_never_appears_in_the_url(ctx, port):
    p = _plant_profile(ctx, port)
    page = ctx.new_page()
    navs = _count_navigations(page)
    page.goto(f"http://127.0.0.1:{port}{URL}")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(300)
    assert navs and all(p["visitor_id"] not in u and "visitor" not in u for u in navs)


def test_events_the_script_reports_are_exactly_the_spec_events():
    import re as _re
    from pipeline.personalise.spec import IN_VISIT_EVENTS
    js = (REPO / "templates/personalise.js").read_text("utf-8")
    called = set(_re.findall(r'onEvent\("([a-z_]+)"\)', js))
    assert called == set(IN_VISIT_EVENTS)
