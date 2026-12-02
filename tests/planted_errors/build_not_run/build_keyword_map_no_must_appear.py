# PLANTS: a keyword map in which no keyword is must_appear.
# Must fail (build status "exception", keyword_fit in decision["not_run"], never auto_released).
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_fit"
REMOVE_SETTINGS = []
OVERRIDES = {"keyword_map": fx.keyword_map([fx.keyword_entry("Testprogramm", "head", must_appear=False)])}
