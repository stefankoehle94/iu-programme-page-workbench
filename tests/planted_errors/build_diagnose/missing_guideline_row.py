# PLANTS: a config whose readability guideline points at a row that is not in docs/style_guide.md, and one that points at a doc that does not exist. Must give the diagnosis item the text "not run: rule '<contains>' not found in <doc>" as its only rule, never an empty or invented rule.
from tests.planted_errors.build import fixtures_diagnose as fd

CHECK = "guideline_row_missing"
MISSING_ROW = "No such style rule xyz"
MISSING_DOC = "docs/no_such_doc.md"


def result(tmp_path):
    """{label: (page, round entry, broken config, doc named in it)} for a missing row and a missing doc."""
    out = {}
    for label, ref in (("row", {"doc": fd.STYLE_DOC, "contains": MISSING_ROW}),
                       ("doc", {"doc": MISSING_DOC, "contains": MISSING_ROW})):
        cfg = fd.faulty_cfg(readability=[ref])
        page, rnd, _ = fd.one_round(fd.long_writer_output(), tmp_path / label, cfg=cfg)
        out[label] = (page, rnd, cfg, ref["doc"])
    return out
