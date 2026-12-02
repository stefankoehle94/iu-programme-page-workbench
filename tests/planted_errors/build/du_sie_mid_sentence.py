# PLANTS: formal "Sie" in the middle of a sentence on the rendered page.
# Must fail du.
from tests.planted_errors.build import fixtures as fx

GATE = "du"
PAGE = fx.edit_sentence(fx.good_page(), "s2", text="Du kannst starten, wenn Sie Abitur oder Fachabitur haben.")
