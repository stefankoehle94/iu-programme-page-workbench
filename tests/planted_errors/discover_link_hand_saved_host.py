# PLANTS: the single matching result link points to a hand-saved-only host
# (antrag.akkreditierungsrat.de). The pipeline must never request it.
RESULT_LINK = "/beruf/\\d+$"
HOST = "antrag.akkreditierungsrat.de"
HTML = """<html><body><ul>
<li><a href="https://antrag.akkreditierungsrat.de/x/beruf/93948">Soziale Arbeit (grundständig)</a></li>
</ul></body></html>"""
