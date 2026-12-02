# PLANTS: the variant html has two primary CTAs.
# Must fail the one_primary_cta result of run_proposal_gates.
GATE = "one_primary_cta"


def tamper(html):
    return html.replace("</body>", '<a data-cta="primary" href="#">Noch ein Button</a></body>')
