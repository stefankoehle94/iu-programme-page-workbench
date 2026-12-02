# PLANTS: the new page gets a second H1 and a noindex robots meta. Must score lower seo_health than the known-good page.
from tests.planted_errors.build import fixtures_compare as fc

PROXY, FIELD, DIRECTION = "seo_health", "value", "lower"


def make(base):
    base["html"] = base["html"].replace("</head>", '<meta name="robots" content="noindex"></head>', 1)
    base["html"] = base["html"].replace("</body>", "<h1>Noch eine Hauptüberschrift</h1></body>", 1)
    return base
