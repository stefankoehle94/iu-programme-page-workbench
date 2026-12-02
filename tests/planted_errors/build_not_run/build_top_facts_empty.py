# PLANTS: top_facts is an empty list. The top-fact check cannot run.
# Must fail (build status "exception", top_facts in decision["not_run"], never auto_released).
CHECK = "top_facts"
REMOVE_SETTINGS = []
OVERRIDES = {"settings": {"top_facts": []}}
