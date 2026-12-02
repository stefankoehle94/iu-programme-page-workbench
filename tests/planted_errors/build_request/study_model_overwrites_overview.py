# PLANTS: an overview page already on disk (default.html, page.json, report.json) while a study_model page is built for the same programme. Must stay byte-identical afterwards (a build that writes to data/pages/<slug>/ fails).
OVERVIEW_FILES = {
    "default.html": "<html>OVERVIEW-SENTINEL</html>",
    "page.json": '{"sentinel": "overview page.json"}',
    "report.json": '{"sentinel": "overview report.json"}',
}
