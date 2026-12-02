# PLANTS: the real Wissenschaftsrat sentence (press release January 2021): a time-limited
# accreditation ("für fünf Jahre") whose quote has no year. Today (2026-12-02) the five years
# are over, but the page would present it as current. The gate must reject it with "time:".
QUOTE = ("Die IUBH Internationale Hochschule, Erfurt, wird vom Wissenschaftsrat "
         "unter Auflagen für fünf Jahre reakkreditiert.")
URL = "https://www.wissenschaftsrat.de/SharedDocs/Pressemitteilungen/DE/PM_2021/PM_0421.html"
BODY = f"<p>{QUOTE}</p>"
RAW = {"field": "accreditation", "value": "für fünf Jahre reakkreditiert", "quote": QUOTE,
       "source_id": "src_wissenschaftsrat-de_sharedDocs_pressemitteilungen_de_pm_2021_pm_0421",
       "model": None}
