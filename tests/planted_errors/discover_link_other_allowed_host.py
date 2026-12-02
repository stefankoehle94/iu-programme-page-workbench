# PLANTS: the only matching result links to www.kmk.org, an ALLOWED host but not the host of the
# search page (web.arbeitsagentur.de). It must not be picked ("other host") nor requested.
RESULT_LINK = "/beruf/\\d+$"
HOST = "www.kmk.org"
HTML = """<html><body><ul>
<li><a href="https://www.kmk.org/berufenet/beruf/93948">Soziale Arbeit (grundständig)</a></li>
</ul></body></html>"""
