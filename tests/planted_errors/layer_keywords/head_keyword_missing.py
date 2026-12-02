# PLANTS: a study_model page with a head keyword that is missing from title/H1/meta ("quantenphysik"). Must still count and be missing (head targets are on every page type).
from tests.planted_errors.build import fixtures as fx

MODEL = "Fernstudium"
FAQ = False
EXPECT = "counted"
REASON = None
ENTRIES = [fx.keyword_entry("quantenphysik", "head")]
