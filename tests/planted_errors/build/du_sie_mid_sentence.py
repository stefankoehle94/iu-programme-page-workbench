# PLANTS: formal "Sie" in the middle of a sentence on the rendered page.
# Must fail tone_voice (rule du).
from tests.planted_errors.build import fixtures as fx

GATE = "tone_voice"
PAGE = fx.edit_sentence(fx.good_page(), "s2", text="Du kannst starten, wenn Sie Abitur oder Fachabitur haben.")
