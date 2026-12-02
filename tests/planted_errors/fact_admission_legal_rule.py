# PLANTS: an IU admission fact (admission_ohne_abitur) whose VALUE states the general legal rule
# ("Meistertitel ersetzt Hochschulreife"). That is an outside-world claim (admission_legal_basis,
# external, needs www.kmk.org). Must be rejected with a problem starting "external claim:".
RAW = {"field": "admission_ohne_abitur", "value": "Meistertitel ersetzt Hochschulreife",
       "quote": "Der Meistertitel ersetzt die Hochschulreife",
       "source_id": "src_iu-de_zulassung", "model": None}
RAW_ABITUR = {"field": "admission_abitur",
              "value": "Fachhochschulreife ist der Hochschulzugangsberechtigung gleichgestellt",
              "quote": "Die Fachhochschulreife ist der Hochschulzugangsberechtigung gleichgestellt",
              "source_id": "src_iu-de_zulassung", "model": None}
