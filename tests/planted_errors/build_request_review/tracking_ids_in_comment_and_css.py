# PLANTS: html where "<main" and data-section= occur in an html comment and in a CSS rule inside <style>, before the real <main>/<section>. _tracking_ids must leave comment and rule unchanged and put the attributes on the real tags only.
COMMENT = '<!-- old: <main class="x"><section data-section="ghost"> -->'
CSS = '<style>[data-section="x"]{color:red}</style>'
HTML = ('<html><head>' + CSS + '</head><body>' + COMMENT +
        '<main class="page"><section data-section="hero"><h1>T</h1></section>'
        '<section data-section="faq"></section></main></body></html>')
HTML_NO_MAIN = ('<html><head>' + CSS + '</head><body class="b">' + COMMENT +
                '<section data-section="hero"></section></body></html>')
