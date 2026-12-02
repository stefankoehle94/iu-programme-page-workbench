# PLANTS: the variant html contains the pressure phrase "nur heute".
# Must fail the no_pressure result of run_proposal_gates.
GATE = "no_pressure"


def tamper(html):
    return html.replace("</body>", "<p>Melde Dich nur heute an.</p></body>")
