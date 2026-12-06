"""Workbench views for the overview basics (plan W2): the mock leads under System, the 7 new
checks in the page view's groups."""
import json

import pytest

from app import leads_view, page_checks

NEW = ["fact_once", "hook_framing", "layer_cards", "faq_answer_first", "mock_honest",
       "no_risk_stats", "images_logged"]


def _write(root, lines):
    d = root / "data/leads"
    d.mkdir(parents=True)
    (d / "zz-test.jsonl").write_text("\n".join(lines) + "\n", "utf-8")


def test_leads_list_shows_mock_label(tmp_path):
    _write(tmp_path, [json.dumps({"at": "2026-12-04T10:00:00Z", "programme": "zz-test",
                                  "interest": "Fernstudium", "first_name": "Test",
                                  "last_name": "Eintrag", "email": "t@example.test",
                                  "phone": "", "finder_answers": {}, "mock": True})])
    rows = leads_view.load(tmp_path)
    assert len(rows) == 1 and rows[0]["email"] == "t@example.test"
    html = leads_view.leads_html(rows, {"zz-test": "Test"})
    assert "mock" in html.lower() and "Nothing leaves this computer" in html
    assert "t@example.test" in html and "Test" in html


def test_plant_bad_lead_lines_are_skipped(tmp_path):
    _write(tmp_path, ["{not json", json.dumps(["a"]),
                      json.dumps({"programme": "zz-test", "email": "real@x.test"}),   # no mock
                      json.dumps({"programme": "zz-test", "email": "<b>x</b>@x.test", "mock": True})])
    rows = leads_view.load(tmp_path)
    assert [r["email"] for r in rows] == ["<b>x</b>@x.test"]
    assert "<b>x</b>" not in leads_view.leads_html(rows, {})


def test_no_leads_says_so(tmp_path):
    assert "No test entries yet" in leads_view.leads_html(leads_view.load(tmp_path), {})


@pytest.mark.parametrize("name", NEW)
def test_new_checks_in_groups(name):
    rows = [{"name": name, "status": "fail", "label": page_checks.NAMES[name]}]
    (g,) = page_checks.grouped(rows)
    assert g["group"] in page_checks.GROUP_ORDER, name
    assert page_checks.NAMES[name] and "_" not in page_checks.NAMES[name]


def test_system_screen_shows_the_mock_leads(root):  # noqa: F811
    _write(root, [json.dumps({"at": "2026-12-04T10:00:00Z", "programme": SLUG, "interest": "x",
                              "email": "t@example.test", "mock": True})])
    at = _run(screen="system")
    t = _text(at)
    assert "Leads (mock)" in t and "t@example.test" in t and NAME in t


from tests.test_sixth_programme import SLUG, NAME, _run, _text, root  # noqa: E402,F401


# ---------- local page server: link + start button (the user 2026-12-04: "Yes, add both") ----------

import socket  # noqa: E402
import threading  # noqa: E402

import yaml  # noqa: E402
from pipeline.util import read_yaml  # noqa: E402


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _set_port(root, port):
    f = root / "config/settings.yaml"
    s = read_yaml(f)
    s["leads"]["port"] = port
    f.write_text(yaml.safe_dump(s), "utf-8")


def test_server_up_only_when_something_answers():
    port = _free_port()
    assert leads_view.server_up(port) is False
    from pipeline.serve.server import make_server
    srv = make_server(port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert leads_view.server_up(srv.server_address[1]) is True
    finally:
        srv.shutdown()
        srv.server_close()


def _links(at):
    return [b for b in at.get("link_button") if "Open the page locally" in b.proto.label]


def test_plant_page_view_has_no_local_link_while_server_is_down(root):  # noqa: F811
    _set_port(root, _free_port())
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert _links(at) == []


def test_page_view_links_the_local_page_while_server_answers(root):  # noqa: F811
    from pipeline.serve.server import make_server
    srv = make_server(root=root, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        _set_port(root, srv.server_address[1])
        at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
        (link,) = _links(at)
        assert link.proto.label == "Open the page locally (test form)"
        assert link.proto.url == f"http://127.0.0.1:{srv.server_address[1]}/p/{SLUG}/"
    finally:
        srv.shutdown()
        srv.server_close()


def test_system_has_the_start_button_while_server_is_down(root):  # noqa: F811
    _set_port(root, _free_port())
    at = _run(screen="system")
    assert [b for b in at.button if b.label == "Start local page server"]
    assert "Local page server: not running" in _text(at).replace("**", "")
