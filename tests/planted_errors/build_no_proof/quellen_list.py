# PLANTS: a "Quellen" section with a quote and a source link at the end of the page.
# Must fail no_proof_on_page (Stefan 2026-12-02: proof stays off the page).

def tamper(html):
    return html.replace("</main>", '<section data-section="sources"><h2>Quellen</h2><ol><li>'
                        '„Zugang mit Abitur oder Fachabitur.“ — <a href="https://www.iu.de/">'
                        'www.iu.de</a></li></ol></section></main>')
