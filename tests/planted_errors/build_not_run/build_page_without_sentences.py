# PLANTS: the writer returns a page with no sentences in any section.
# Must fail (build status "exception", claims_cited in decision["not_run"], never auto_released).
from tests.planted_errors.build import fixtures as fx

CHECK = "claims_cited"
REMOVE_SETTINGS = []
OVERRIDES = {}


def writer_output():
    out = fx.good_writer_output()
    for sec in out["sections"]:
        sec["sentences"] = []
    return out
