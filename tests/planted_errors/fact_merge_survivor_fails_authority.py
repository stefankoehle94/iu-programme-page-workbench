# PLANTS: the user approved two facts under the OLD rules. Under the new rules one is an
# external claim backed only by an IU page (public_funding from www.iu.de), the other carries a
# marketing phrase in its quote. A rerun's merge must NOT keep either, even though they are
# human-decided. The third (plain price from www.iu.de) is fine and must survive.
OLD_DOC = {"programme": "x", "facts": [
    {"id": "f_ext", "field": "public_funding", "value": "BAföG möglich",
     "quote": "BAföG ist möglich", "status": "approved", "decided_by": "Stefan",
     "source_id": "src_iu-de_bachelor_x", "url": "https://www.iu.de/bachelor/x/",
     "tier": 1, "authority": "external", "page_kind": "programme", "model": None},
    {"id": "f_mkt", "field": "study_models", "value": "Vollzeit",
     "quote": "Vollzeit, 100 % flexibel", "status": "approved", "decided_by": "Stefan",
     "source_id": "src_iu-de_bachelor_x", "url": "https://www.iu.de/bachelor/x/",
     "tier": 1, "authority": "iu", "page_kind": "programme", "model": None},
    {"id": "f_ok", "field": "price", "value": "359 €", "quote": "monatlich 359 €",
     "status": "approved", "decided_by": "Stefan",
     "source_id": "src_iu-de_bachelor_x", "url": "https://www.iu.de/bachelor/x/",
     "tier": 1, "authority": "iu", "page_kind": "programme", "model": "Fernstudium Vollzeit"},
]}
NEW_DOC = {"programme": "x", "facts": [], "conflicts": [], "gaps": [], "rejected": []}
