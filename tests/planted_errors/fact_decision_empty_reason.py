# PLANTS: decisions that would tempt the log writer into an empty reason: one gap decision
# with an empty reason, one with only spaces, and one good decision next to them.
# The decision log refuses empty reasons, so log_new_decisions must never leave a line with an
# empty reason on disk (it may refuse the bad ones or raise, but the file stays clean).
DECISIONS = [
    {"step": "facts", "subject": "field:price", "action": "gap", "reason": "",
     "evidence": {"field": "price"}},
    {"step": "facts", "subject": "field:ects", "action": "gap", "reason": "   ",
     "evidence": {"field": "ects"}},
    {"step": "facts", "subject": "field:nc", "action": "gap",
     "reason": "No accepted fact for NC; shown as a gap.", "evidence": {"field": "nc"}},
]
