# PLANTS: the pressure phrase "nur heute" in a framing sentence.
# Must fail no_pressure.
from tests.planted_errors.build import fixtures as fx

GATE = "no_pressure"
PAGE = fx.edit_sentence(fx.good_page(), "s8", text="Melde Dich nur heute an.")
