# PLANTS: build_page gets no keyword map (None), as when data/keywords/<slug>.json is absent.
# Must fail (build status "exception", keyword_fit in decision["not_run"], never auto_released).
CHECK = "keyword_fit"
REMOVE_SETTINGS = []
OVERRIDES = {"keyword_map": None}
