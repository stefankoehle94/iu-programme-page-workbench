# PLANTS: formal address "Sie" in the middle of a sentence in the variant html.
# Must fail the du result of run_proposal_gates.
GATE = "du"


def tamper(html):
    return html.replace("</body>", "<p>Hier können Sie mehr erfahren.</p></body>")
