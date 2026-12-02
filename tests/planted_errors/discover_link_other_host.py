# PLANTS: the single matching result link points to a host that is NOT on the allowlist.
# The rule's result_link is loose on purpose, so the link matches. It must never be requested.
RESULT_LINK = "/beruf/\\d+$"
HOST = "evil.example"
HTML = """<html><body><ul>
<li><a href="https://evil.example/berufenet/beruf/93948">Soziale Arbeit (grundständig)</a></li>
</ul></body></html>"""
