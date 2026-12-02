# PLANTS: build_page gets a glossary with no forbidden terms.
# Must fail (build status "exception", glossary in decision["not_run"], never auto_released).
CHECK = "glossary"
REMOVE_SETTINGS = []
OVERRIDES = {"glossary": {"preferred": [], "forbidden": []}}
