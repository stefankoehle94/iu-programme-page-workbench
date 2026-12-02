# PLANTS: short_name is only whitespace, so it must be ignored and the H1 stays "Testwissenschaft (B.A.) studieren". Must fail keyword_placement.
def programme():
    return {"slug": "testprogramm", "name": "Testwissenschaft", "degree": "B.A.", "short_name": "  "}
