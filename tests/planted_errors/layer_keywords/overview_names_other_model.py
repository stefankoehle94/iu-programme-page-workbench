# PLANTS: the overview (no model) with a keyword that names a study model ("testprogramm duales studium") that is missing from the page. Must still count and be missing: the other-model rule is for layer pages only.
from tests.planted_errors.build import fixtures as fx

MODEL = None
FAQ = False
EXPECT = "counted"
REASON = None
ENTRIES = [fx.keyword_entry("testprogramm duales studium", "head")]
