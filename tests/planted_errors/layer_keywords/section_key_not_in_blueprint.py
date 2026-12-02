# PLANTS: a study_model page whose map has 3 heading keywords for section "content", a section that is not in this page's blueprint. Must be listed skipped with reason "section not on this page type" and must not count (today: 6 of 9 = 66.7 % < 75 %, no release).
from tests.planted_errors.build import fixtures as fx

MODEL = "Fernstudium"
FAQ = False
EXPECT = "skipped"
REASON = "section not on this page type"
ENTRIES = [fx.keyword_entry(k, "heading", section="content") for k in (
    "Studieninhalte Module", "Lehrplan Semester", "Inhalte Schwerpunkte")]
