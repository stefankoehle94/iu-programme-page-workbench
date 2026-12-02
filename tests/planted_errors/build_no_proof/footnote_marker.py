# PLANTS: a footnote marker after a sentence.
# Must fail no_proof_on_page.

def tamper(html):
    return html.replace("starten.</span>", 'starten.<sup class="ref"><a href="#q-1">1</a></sup></span>', 1)
