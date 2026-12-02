# PLANTS: a source quote pasted into the page text (in typographic quotes) with "Quelle:".
# Must fail no_proof_on_page.

def tamper(html):
    return html.replace("</main>", '<p>Quelle: „Zugang mit Abitur oder Fachabitur.“ (iu.de)</p></main>')
