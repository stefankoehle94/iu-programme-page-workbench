# PLANTS: two different prices on two variants of the SAME study model (180-ects-de 249 EUR,
# 240-ects-de 299 EUR). That is NOT a conflict: variants differ by target. SAME_VARIANT plants
# the real conflict: two different prices on the same variant, which must be reported.
def _f(i, value, variant):
    return {"id": i, "field": "price", "value": value, "model": "Fernstudium Vollzeit",
            "variant": variant}

DIFFERENT_VARIANTS = [_f("f_a", "249 € im Monat", "180-ects-de"),
                      _f("f_b", "299 € im Monat", "240-ects-de")]
SAME_VARIANT = [_f("f_a", "249 € im Monat", "180-ects-de"),
                _f("f_c", "299 € im Monat", "180-ects-de")]
# a model-page fact (no variant) joins every variant group of its model: it conflicts with the
# variant whose price differs, not with the other
MODEL_PAGE_FACT = {"id": "f_m", "field": "price", "value": "249 € im Monat",
                   "model": "Fernstudium Vollzeit", "variant": None}
