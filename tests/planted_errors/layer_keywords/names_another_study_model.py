# PLANTS: a Fernstudium page whose map asks for 3 keywords that name the sibling study model "Duales Studium" ("... duales studium", "... im Dualen Studium"). Must be listed skipped with reason "names another study model" and must not count (today: 6 of 9 = 66.7 % < 75 %).
from tests.planted_errors.build import fixtures as fx

MODEL = "Fernstudium"
FAQ = False
EXPECT = "skipped"
REASON = "names another study model"
ENTRIES = [fx.keyword_entry("testprogramm duales studium", "head"),
           fx.keyword_entry("kosten duales studium", "cost"),
           fx.keyword_entry("zugang im dualen studium", "admission")]
