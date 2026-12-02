# PLANTS: a writer that states the outside-world career fact without "typisch" ("Sozialarbeiter*innen arbeiten in Beratung und Betreuung.") in every round.
# Must stop build_page from auto-releasing: external_framing fails, status "exception".
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def writer_output():
    return fx.writer_output_with_career("Sozialarbeiter*innen arbeiten in Beratung und Betreuung.")
