# PLANTS: x's model page links to a variant-looking page of ANOTHER programme (y), and to
# another host. Neither may be requested or saved as a variant of x.
HUB = "https://www.iu.de/bachelor/x/"
MODEL = "https://www.iu.de/bachelor/x/fernstudium/"
OWN = "https://www.iu.de/bachelor/x/fernstudium/180-ects-de/"
OTHER = "https://www.iu.de/bachelor/y/fernstudium/180-ects-de/"
FOREIGN = "https://www.example.org/bachelor/x/fernstudium/180-ects-de/"
def page(*links):
    return "<html><body><p>Seite</p>" + "".join(f'<a href="{u}">l</a>' for u in links) + "</body></html>"
PAGES = {HUB: page(MODEL), MODEL: page(OWN, OTHER, FOREIGN, HUB, MODEL), OWN: page(),
         OTHER: page(), FOREIGN: page()}
