# PLANTS: a writer (and reviser) that states the outside-world career fact as an IU outcome ("Nach dem Studium arbeitest Du in Beratung und Betreuung.") in every round.
# Must stop build_page from auto-releasing: external_framing fails in every round, so the status is "exception".
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def writer_output():
    return fx.writer_output_with_career("Nach dem Studium arbeitest Du in Beratung und Betreuung.")
