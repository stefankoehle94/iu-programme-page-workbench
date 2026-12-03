"""Phase B part 5: gaps the spec check found against docs/workbench_design_system.md.
R1 overview primary, R2 page-view card cap, R3 preview before supporting detail, R7 only
30/24/16/14/12 px, R8 8 px cards with a 1 px border, R9 red only in tags and notices,
part 10 run progress as one plain line + Show log."""
import re

from app import theme
from tests.test_sixth_programme import SLUG, _run, root  # noqa: F401


def test_r7_only_the_four_sizes_plus_meta():
    css = theme.RULES
    sizes = {int(x) for x in re.findall(r"font-size:(\d+)px", css)}
    sizes |= {int(x) for x in re.findall(r"font:\s*(?:\d+\s+)?(\d+)px", css)}
    assert sizes <= {30, 24, 16, 14, 12}, sizes


def test_r8_cards_are_8px_with_1px_border_no_tint():
    rule = re.search(r"\[class\*=st-key-wb-card\],\[class\*=st-key-wb-exc\],\[class\*=st-key-wb-why\]\{([^}]*)\}",
                     theme.RULES).group(1)
    assert "border-radius:8px" in rule and "1px solid var(--wb-gray-200)" in rule
    assert not re.search(r"\[class\*=st-key-wb-exc\]\{background:var\(--wb-error-light\)", theme.RULES)
    assert not re.search(r"\[class\*=st-key-wb-why\]\{background:var\(--wb-accent-light\)", theme.RULES)


def test_r9_open_item_count_is_not_red_text():
    from app.overview import programme_table_html
    h = programme_table_html([{"programme": "p", "name": "X", "status": "held back", "score": None,
                               "open_items": [{"r": 1}], "log_broken": False, "built_at": None}], 80)
    assert "wb-st-waits" not in h


def test_part10_run_line_is_plain_words():
    from app.run_text import run_line
    assert run_line("create-musterfach", True) == "Running: Create page"
    assert run_line("rebuild-x__overview", True) == "Running: Rebuild this page"
    assert run_line("recheck-x__overview", False, 0) == "Done: Re-run checks on this page"
    assert run_line("recheck-x__overview", False, 2) == "Failed: Re-run checks on this page (exit 2)"
    assert run_line("weird", True) == "Running: weird"


def test_r3_preview_comes_before_inputs(root):  # noqa: F811
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    order = [s.proto.body for s in at.subheader]
    labels = [e.proto.label for e in at.expander]
    assert "The page" in order and "Inputs" in labels
    # the preview's subheader is rendered before the Inputs expander in the main block
    blocks = [type(el).__name__ + ":" + (getattr(el.proto, "body", "") or getattr(el.proto, "label", ""))
              for el in at.main]
    i_page = next(i for i, b in enumerate(blocks) if b.endswith(":The page"))
    i_inputs = next(i for i, b in enumerate(blocks) if b.endswith(":Inputs"))
    assert i_page < i_inputs


def test_r2_page_view_shows_three_open_items_then_more(root):  # noqa: F811
    from pipeline.decisions import append_decision
    for i in range(4):
        append_decision(root / "data/decisions", SLUG, step="write", subject=f"page:{SLUG}__overview",
                        action="exception", exception_kind="step_failed", reason=f"Item {i}",
                        evidence={"request_id": f"{SLUG}__overview"})
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert any(e.proto.label == "Show 2 more" for e in at.expander)


def test_r1_overview_top_card_leads(root):  # noqa: F811
    at = _run(screen="pages")
    prim = [b for b in at.button if b.proto.type == "primary"]
    assert len(prim) == 1 and prim[0].key.startswith("ov-")


def test_r1_ready_chat_confirmation_leads_over_the_top_card(root):  # noqa: F811
    """PLANT: with a ready chat draft and an open card, only the chat's button is primary."""
    from streamlit.testing.v1 import AppTest
    from app.request_agent import Chat
    from tests.test_sixth_programme import MAIN
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.query_params["screen"] = "pages"
    chat = Chat([], ["www.iu.de"], runner=lambda **k: {}, model="m")
    chat.draft = {"kind": "new", "name": "Neufach", "degree": "B.A.",
                  "source_url": "https://www.iu.de/bachelor/neufach/"}
    at.session_state["chat"] = chat
    at.run()
    assert not at.exception, at.exception
    prim = [b.key for b in at.button if b.proto.type == "primary"]
    assert prim == ["ask-create"], prim
