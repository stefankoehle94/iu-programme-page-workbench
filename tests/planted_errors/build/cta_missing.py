# PLANTS: the rendered html loses its primary CTA (tampered after render).
# Must fail one_primary_cta.
from tests.planted_errors.build import fixtures as fx

GATE = "one_primary_cta"
PAGE = fx.good_page()


def tamper(html):
    return fx.remove_cta(html)
