# PLANTS: the overview (blueprint WITH a faq section, no model) with a FAQ keyword that is not on the page ("Kann ich Testprogramm im Ausland studieren?"). Must still count and be missing (today's result): keyword_fit fails.
from tests.planted_errors.build import fixtures as fx

MODEL = None
FAQ = True
EXPECT = "counted"
REASON = None
ENTRIES = [fx.keyword_entry("Kann ich Testprogramm im Ausland studieren?", "faq", section=None)]
