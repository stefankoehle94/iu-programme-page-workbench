# PLANTS: hero text holds "Soziale Arbeit" and "Duales Studium" 20 words apart; keyword map wants
# "Soziale Arbeit Duales Studium" at the hero. Must fail keyword_fit (status "fail", issue names the keyword).
# result() is True when the check passes.
from pipeline.build.gates import check_keyword_fit, status
from tests.planted_errors.build import fixtures as fx

FILLER = " ".join(f"wort{i}" for i in range(1, 21))


def result(tmp_path):
    page = fx.edit_sentence(fx.good_page(), "s1", text=f"Soziale Arbeit {FILLER} Duales Studium.")
    km = fx.keyword_map([fx.keyword_entry("Soziale Arbeit Duales Studium", "section", section="hero")])
    r = check_keyword_fit(page, fx.render_with_sources(page), km)
    return status(r) == "pass"
