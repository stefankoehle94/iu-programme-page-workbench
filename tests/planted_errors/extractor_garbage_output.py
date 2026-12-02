# PLANTS: structured answers that break the extractor contract. Each must lead to one retry,
# then ValueError. Not a test.

NO_TOOL_USE = None                                   # no structured answer at all
FACTS_NOT_LIST = {"facts": "price is 359"}
ITEM_MISSING_KEYS = {"facts": [{"field": "price", "value": "359 €"}]}
