# PLANTS: a hover title on a sentence that shows the source quote and URL.
# Must fail no_proof_on_page.

def tamper(html):
    return html.replace('data-sentence-id="s2"',
                        'data-sentence-id="s2" title="„Zugang mit Abitur oder Fachabitur.“ — https://www.iu.de/"', 1)
