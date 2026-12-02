"""Browser renderer for script-built official pages (BERUFENET…), Stefan 2026-12-02.

Used by fetch_all for independent pages marked `render: true`, AFTER the same allowlist and
robots.txt checks as every other page. Inside the browser, every request (redirects, scripts,
data calls) goes through allow_host: only the page's own site is loaded, everything else is
aborted. Playwright is optional: without it (or without its browser) those pages fail with
"needs a browser renderer" and their fields stay gaps.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from pipeline.fetch import same_site  # noqa: F401  (re-exported for callers and tests)


def playwright_renderer(timeout_ms: int = 30000, settle_ms: int = 3000):
    """A renderer(url, user_agent, allow_host) -> (final_url, html, status), or None if
    Playwright or its browser is missing."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    try:
        from pathlib import Path
        with sync_playwright() as p:
            if not Path(p.chromium.executable_path).exists():
                return None
    except Exception:  # noqa: BLE001 - no browser installed / cannot start
        return None

    def render(url: str, user_agent: str, allow_host=lambda h: True):
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page(user_agent=user_agent)
                page.route("**/*", lambda route: route.continue_()
                           if allow_host(urlsplit(route.request.url).netloc)
                           else route.abort())
                resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                try:
                    page.wait_for_load_state("networkidle", timeout=timeout_ms // 3)
                except Exception:  # noqa: BLE001 - pages that keep polling: take what is there
                    pass
                page.wait_for_timeout(settle_ms)          # late script content
                return page.url, page.content(), (resp.status if resp else 0)
            finally:
                browser.close()

    return render
