# PLANTS: a Fernstudium page with a keyword that names its OWN model and is missing from the page ("quantenphysik fernstudium"). Must still count and be missing (not skipped, keyword_fit fails): the fix must not hide real misses.
from tests.planted_errors.build import fixtures as fx

MODEL = "Fernstudium"
FAQ = False
EXPECT = "counted"
REASON = None
ENTRIES = [fx.keyword_entry("quantenphysik fernstudium", "admission")]
