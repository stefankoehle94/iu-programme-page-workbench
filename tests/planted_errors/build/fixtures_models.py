"""Shared inputs for the models_offered plants: a Fernstudium-only programme (like Psychologie)
and a programme whose only dual model is Duales myStudium (like Wirtschaftspsychologie)."""
from __future__ import annotations


def fact(fid, field, value, model=None, owner="model", status="auto_accepted"):
    return {"id": fid, "field": field, "value": value, "quote": value, "model": model,
            "owner": owner, "page_kind": "iu" if owner == "iu_wide" else "programme",
            "status": status}


FERN_ONLY = [
    fact("f_sm_fern", "study_models", "Fernstudium", "Fernstudium"),
    fact("f_dur", "duration", "36 Monate", "Fernstudium Vollzeit"),
    # IU-wide dual-study facts: true for IU, not for a programme without a dual study
    fact("f_iu_dual_start", "study_start", "1. Oktober", "Duales Studium", owner="iu_wide"),
    fact("f_iu_dual_fund", "funding", "Praxispartner zahlt", "Duales Studium", owner="iu_wide"),
    fact("f_iu_fern_adm", "admission_abitur", "Abitur reicht", "Fernstudium", owner="iu_wide"),
]

MYSTUDIUM_ONLY = [
    fact("f_sm_my", "study_models", "Duales myStudium", "Duales myStudium"),
    fact("f_sm_fern", "study_models", "Fernstudium", "Fernstudium"),
    # the programme's own dual page sits under /duales-studium/, so its facts say "Duales Studium"
    fact("f_own_price", "price", "0 €", "Duales Studium"),
    fact("f_iu_campus", "learning_method", "grundsätzlich am IU Campus", "Duales Studium",
         owner="iu_wide"),
    fact("f_iu_dual_adm", "admission_abitur", "Abitur reicht", "Duales Studium", owner="iu_wide"),
]


def by_id(facts):
    return {f["id"]: f for f in facts}


def page(*sentences):
    """sentences: (text, [fact ids])"""
    return {"title": "X studieren", "meta_description": "",
            "sections": [{"key": "models", "sentences": [
                {"id": f"s{i}", "text": t, "fact_ids": ids, "type": "fact"}
                for i, (t, ids) in enumerate(sentences, 1)]}]}
