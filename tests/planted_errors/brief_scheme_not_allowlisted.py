# PLANTS: a sources config WITHOUT brief_sources. tier_for("brief://...") must be "blocked", so a
# brief fact is rejected with an "authority" problem (a brief is trusted only when configured).
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []},
       "independent_fields": {}}
