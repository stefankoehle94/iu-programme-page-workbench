# PLANTS: the user dropped a keyword, then the service is run again and ignores the drop,
# so the dropped keyword is back in data/keywords/x.json. Limits are tight (1 secondary) so
# the drop must also hand its slot to the next candidate.
KEYWORD = "x-kurs studieren ohne abitur"
ACTION = "drop"
LIMITS = {"max_secondary": 1, "max_long_tail": 10}
