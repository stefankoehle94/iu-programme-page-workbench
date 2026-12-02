# PLANTS: the rendered html has two primary CTAs (tampered after render).
# Must fail one_primary_cta.
from tests.planted_errors.build import fixtures as fx

GATE = "one_primary_cta"
# page_design (2026-12-02) checks header buttons against the one primary CTA, so it fails too.
ALSO = ("page_design",)
PAGE = fx.good_page()


def tamper(html):
    return fx.duplicate_cta(html)
