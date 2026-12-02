# PLANTS: two sibling variants with identical written text and NO own facts, but the iu.de snapshots (data/sources/<source>/text.txt) of their layer urls differ.
# Must be flagged near_duplicate: the source says they differ, the page does not.
SENTENCE = "Lies in Ruhe nach, was zu Dir passt."
SNAPSHOTS = {"fernstudium/180-ects-de": "Das Fernstudium mit 180 ECTS dauert 36 Monate und kostet 399 Euro.",
             "fernstudium/120-ects-de": "Das Fernstudium mit 120 ECTS dauert 24 Monate und kostet 299 Euro."}
FLAGGED = ["fernstudium/180-ects-de", "fernstudium/120-ects-de"]
