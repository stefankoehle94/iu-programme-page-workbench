# PLANTS: build_page gets a glossary with no forbidden terms.
# Must fail (build status "exception", tone_voice in decision["not_run"], never auto_released).
CHECK = "tone_voice"
REMOVE_SETTINGS = []
OVERRIDES = {"glossary": {"preferred": [], "forbidden": []}}
