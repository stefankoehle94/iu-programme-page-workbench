# PLANTS: inputs that make a check unable to run (missing keyword map, empty glossary,
# empty rule lists, page without text). Each must give status "not_run", never "pass".
# Not a test (name does not start with "test_").
EMPTY_KEYWORDS = []                                        # plants: empty keyword map
EMPTY_GLOSSARY = {"preferred": [], "forbidden": []}        # plants: empty glossary
EMPTY_FORMAL_ADDRESS = {"formal_address": []}              # plants: Du check without its word list
EMPTY_PRESSURE_LISTS = {"pressure_phrases": [], "banned_phrases": [],
                        "warning_phrases": []}             # plants: pressure check without word lists
EMPTY_PAGE = "<html><body></body></html>"                  # plants: readability without any text
NO_HEAD_NO_BODY_PAGE = "<html></html>"                     # plants: SEO on a page with nothing to inspect
UNEXPLAINED_CHECK_NAME = "made_up_check"                   # plants: a check with no explanation entry
