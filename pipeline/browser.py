"""Browser renderer for script-built official pages (BERUFENET…), Stefan 2026-12-02.

Used by fetch_all for independent pages marked `render: true`, AFTER the same allowlist and
robots.txt checks as every other page. Playwright is optional: without it those pages fail
with "needs a browser renderer" and their fields stay gaps.
"""
from __future__ import annotations


def playwright_renderer(timeout_ms: int = 30000, settle_ms: int = 3000):
    """A renderer(url, user_agent) -> (final_url, html), or None if Playwright is missing."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None

    def render(url: str, user_agent: str) -> tuple[str, str]:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                page = browser.new_page(user_agent=user_agent)
                page.goto(url, wait_until="networkidle", timeout=timeout_ms)
                page.wait_for_timeout(settle_ms)          # late script content
                return page.url, page.content()
            finally:
                browser.close()

    return render
