# PLANTS: an allowed tier-2 page redirects to another tier-2 host whose robots.txt says
# "Disallow: /". The redirect target page must never be requested.
START = "https://www.kmk.org/x"
TARGET = "https://www.wissenschaftsrat.de/y"
ROBOTS = "User-agent: *\nDisallow: /\n"
