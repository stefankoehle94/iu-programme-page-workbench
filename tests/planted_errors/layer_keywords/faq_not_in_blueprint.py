# PLANTS: a study_model page (blueprint without a faq section) whose keyword map holds 3 FAQ questions (target faq). Must be listed skipped with reason "section not on this page type" and must not count, so keyword_minimum can pass: today they count as missing (6 of 9 = 66.7 % < 75 %).
from tests.planted_errors.build import fixtures as fx

MODEL = "Fernstudium"
FAQ = False
EXPECT = "skipped"
REASON = "section not on this page type"
ENTRIES = [fx.keyword_entry(q, "faq", section=None) for q in (
    "Kann ich Testprogramm ohne Abitur studieren?",
    "Was kostet das Studium Testprogramm?",
    "Wie lange dauert das Studium Testprogramm?")]
