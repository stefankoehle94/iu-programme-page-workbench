# PLANTS: the user chose a keyword as primary, then its only backing fact becomes needs_review.
# The keyword must NOT stay in the file (a keyword never lives without a usable fact); the
# pipeline must log one exception "unresolved_conflict" for it, not one per run.
KEYWORD = "x-kurs fernstudium"
ACTION = "keep_as_primary"
BROKEN_FACT_ID = "f_models"      # the study_models fact that backs the keyword
BROKEN_STATUS = "needs_review"
