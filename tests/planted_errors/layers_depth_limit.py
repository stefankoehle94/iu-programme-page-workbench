# PLANTS: a 4th-layer link (/bachelor/x/fernstudium/180-ects-de/deep/) on a variant page.
# With layers.max_depth 3 it must never be requested.
HUB = "https://www.iu.de/bachelor/x/"
MODEL = "https://www.iu.de/bachelor/x/fernstudium/"
VARIANT = "https://www.iu.de/bachelor/x/fernstudium/180-ects-de/"
DEEP = "https://www.iu.de/bachelor/x/fernstudium/180-ects-de/deep/"
def page(*links):
    return "<html><body><p>Seite</p>" + "".join(f'<a href="{u}">l</a>' for u in links) + "</body></html>"
PAGES = {HUB: page(MODEL), MODEL: page(VARIANT), VARIANT: page(DEEP), DEEP: page()}
