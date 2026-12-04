"""Pages the local test server writes itself: the thank-you page after the mock lead form, and the
error page when an entry is refused. Principle 5: nothing leaves this computer; test entries only.
"""
from __future__ import annotations

from html import escape

THANKS_PATH = "/danke"
STYLE = ("body{font:17px/1.5 system-ui,sans-serif;max-width:40rem;margin:3rem auto;padding:0 1rem;"
         "color:#1d1d1f}.note{background:#fff3c4;border:2px solid #1d1d1f;border-radius:12px;"
         "padding:.75rem 1rem}")


def _page(title: str, body: str) -> str:
    return ("<!doctype html><html lang='de'><head><meta charset='utf-8'>"
            "<meta name='robots' content='noindex'>"
            f"<title>{escape(title)}</title><style>{STYLE}</style></head><body>{body}</body></html>")


def thanks_page() -> str:
    return _page("Danke", "<h1>Danke für Deine Anfrage!</h1>"
                 "<p class='note'><b>Testversion:</b> Nichts verlässt diesen Computer. "
                 "Gespeichert werden nur Testeinträge auf diesem Rechner; es ist kein CMS "
                 "angeschlossen und niemand meldet sich bei Dir.</p>"
                 "<p>Mit der Zurück-Taste Deines Browsers kommst Du zur Seite zurück.</p>")


def refused_page(reason: str) -> str:
    return _page("Bitte prüfe Deine Angaben", "<h1>Bitte prüfe Deine Angaben</h1>"
                 f"<p>{escape(reason)}</p><p class='note'>Nichts wurde gespeichert.</p>"
                 "<p>Mit der Zurück-Taste Deines Browsers kommst Du zum Formular zurück.</p>")
