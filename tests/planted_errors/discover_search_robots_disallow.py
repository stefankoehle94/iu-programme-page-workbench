# PLANTS: robots.txt of the search host disallows everything. The search page must not be
# fetched (renderer never called) and the decision must say robots.
ROBOTS = "User-agent: *\nDisallow: /\n"
