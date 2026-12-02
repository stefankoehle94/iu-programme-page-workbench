# PLANTS: time limits that ended before 2026-12-02 in wordings the old check missed (month
# names, "31. Dezember", 2-digit year, "einschließlich", "weitere", "Zeitraum von", "befristet")
# plus the boundary 2021 + 5 years = 2026 (fail closed). Each must give a "time:" problem.
EXPIRED = [
    "bis Dezember 2024", "bis zum 31. Dezember 2024", "bis 30.09.24",
    "bis einschließlich 2024", "2019 für weitere fünf Jahre",
    "2019 für einen Zeitraum von fünf Jahren", "2019 auf fünf Jahre befristet",
    "2021 für fünf Jahre akkreditiert",
]
