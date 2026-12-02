# PLANTS: a sentence in formal address ("Sie") in the middle of a sentence. Must make the Du check inside plain_german fail (detail.du == "fail").
from tests.planted_errors.build import fixtures_compare as fc

PROXY, FIELD, DIRECTION = "plain_german", "detail.du", "fail"


def make(base):
    base["html"] = base["html"].replace(
        "Du kannst mit Abitur oder Fachabitur starten.",
        "Wenn Sie mit Abitur oder Fachabitur starten wollen, melden Sie sich an.")
    assert "Wenn Sie" in base["html"]
    return base
