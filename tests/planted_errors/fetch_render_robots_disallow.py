# PLANTS: a render page whose robots.txt says "Disallow: /". The browser renderer must never
# be called and the failure must mention robots.
ROBOTS = "User-agent: *\nDisallow: /\n"
URL = "https://akkreditierungsrat.de/js/app/"
