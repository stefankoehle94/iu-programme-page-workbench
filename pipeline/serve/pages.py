"""Turn stored pages into served pages: noindex, case-study banner, tracker (Handover §6.1).

- inject():       our pages (data/pages/<slug>/default.html)
- control_page(): today's iu.de hub snapshot, cleaned, as the A/B control
- thanks_page():  where every CTA leads; no form, nothing collected (principle 5)
"""
from __future__ import annotations

import html as html_lib
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from app.data import preview_html  # read-only reuse of the workbench's script cleaner

THANKS_PATH = "/danke"
TRACKER_PATH = "/tracker.js"
BANNER_STYLE = ("background:#fff3c4;color:#1d1d1f;border-bottom:2px solid #1d1d1f;"
                "padding:0.5rem 1rem;font:600 0.95rem/1.4 system-ui,sans-serif;"
                "text-align:center;position:relative;z-index:2147483647")
LOADING_ATTRS = ("src", "srcset", "data-src", "data-srcset", "poster", "imagesrcset")
SRCSET_ATTRS = ("srcset", "data-srcset", "imagesrcset")


def _srcset(value: str) -> list[tuple[str, list[str]]]:
    """Split a srcset into (url, descriptors). URLs may contain commas (image services
    such as Cloudinary use them), so a comma only ends a candidate at the end of a word."""
    out, url, desc = [], None, []
    for word in value.split():
        end = word.endswith(",")
        word = word.rstrip(",")
        if url is None:
            url = word
        elif word:
            desc.append(word)
        if end and url:
            out.append((url, desc))
            url, desc = None, []
    if url:
        out.append((url, desc))
    return out


def _soup(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    if soup.html is None:
        wrapper = BeautifulSoup("<!doctype html><html><head></head><body></body></html>",
                                "html.parser")
        wrapper.body.extend(list(soup.contents))
        soup = wrapper
    if soup.head is None:
        soup.html.insert(0, soup.new_tag("head"))
    if soup.body is None:
        body = soup.new_tag("body")
        for node in [n for n in soup.html.contents if n is not soup.head]:
            body.append(node.extract())
        soup.html.append(body)
    return soup


def _inject_soup(soup: BeautifulSoup, *, cfg: dict, slug: str, variant: str) -> None:
    for meta in soup.find_all("meta"):
        if (meta.get("name") or "").lower() == "robots":
            meta.decompose()
    soup.head.insert(0, soup.new_tag("meta", attrs={"name": "robots", "content": "noindex"}))

    for old in soup.find_all(attrs={"data-case-banner": True}):
        old.decompose()
    banner = soup.new_tag("div", attrs={"data-case-banner": "", "role": "note",
                                        "style": BANNER_STYLE})
    banner.string = cfg["banner"]
    soup.body.insert(0, banner)

    for old in soup.find_all("script", src=TRACKER_PATH):
        old.decompose()
    soup.body.append(soup.new_tag("script", attrs={
        "src": TRACKER_PATH, "data-page": slug, "data-variant": variant, "defer": ""}))

    for cta in soup.find_all(attrs={"data-cta": True}):
        cta["href"] = THANKS_PATH


def inject(html: str, *, cfg: dict, slug: str, variant: str) -> str:
    """Our page + noindex + banner + tracker; every CTA leads to the thank-you page."""
    soup = _soup(html)
    _inject_soup(soup, cfg=cfg, slug=slug, variant=variant)
    return str(soup)


def _label(tag) -> str:
    return " ".join(tag.get_text(" ").split())


def control_page(snapshot_html: str, url: str, cfg: dict, slug: str) -> str:
    """Today's page as the control: no scripts or forms, nothing loaded from other hosts,
    CTAs from cfg["control_cta_labels"] lead to the thank-you page."""
    soup = _soup(clean_snapshot(snapshot_html, url, cfg))
    _inject_soup(soup, cfg=cfg, slug=slug, variant="control")
    return str(soup)


def clean_snapshot(snapshot_html: str, url: str, cfg: dict) -> str:
    """The saved page cleaned (no scripts, forms or other-host loads), with no banner,
    tracker or noindex: used by control_page and by the Lighthouse "Before" audit."""
    soup = BeautifulSoup(preview_html(snapshot_html, url, []), "html.parser")
    for base in soup.find_all("base"):
        base.decompose()
    for tag in soup.find_all(["noscript", "input", "textarea", "select"]):
        tag.decompose()
    own_host = urlparse(url).netloc
    allowed_hosts = {own_host, *cfg.get("control_extra_hosts", [])}

    # Make every URL absolute (the <base> is gone, so relative URLs would hit our server).
    for tag in soup.find_all(True):
        for attr in ("href", "src", "poster", "data-src"):
            value = tag.get(attr)
            if isinstance(value, str) and value and not value.startswith("#"):
                tag[attr] = urljoin(url, value.strip())
        for attr in SRCSET_ATTRS:
            if tag.get(attr):
                tag[attr] = ", ".join(
                    " ".join([urljoin(url, u), *d]) for u, d in _srcset(str(tag[attr])))

    # Nothing may load from a host other than the page's own (no tracking pixels, fonts…).
    # The browser enforces the same rule through the Content-Security-Policy header
    # (content_security_policy); removing the tags here keeps the HTML itself clean too.
    for tag in soup.find_all(True):
        for attr in ("ping", "formaction"):  # click pings, form targets
            if attr in tag.attrs:
                del tag[attr]
        if tag.get("style") and _foreign_css(str(tag["style"]), url, allowed_hosts):
            del tag["style"]
        if tag.name == "link" and "modulepreload" in (tag.get("rel") or []):
            tag.decompose()  # scripts never run on the control page
            continue
        if tag.name == "style":
            if _foreign_css(tag.get_text(), url, allowed_hosts):
                tag.decompose()
            continue
        if tag.name == "a":
            continue
        targets = [str(tag[a]) for a in LOADING_ATTRS + ("href", "xlink:href")
                   if tag.get(a) and a not in SRCSET_ATTRS]
        targets += [u for a in SRCSET_ATTRS if tag.get(a) for u, _ in _srcset(str(tag[a]))]
        hosts = {urlparse(urljoin(url, t.strip())).netloc for t in targets if t.strip()}
        if hosts - allowed_hosts:
            tag.decompose()

    labels = set(cfg["control_cta_labels"])
    for a in soup.find_all("a"):
        text = _label(a)
        if text in labels:
            a["href"] = THANKS_PATH
            a["data-cta"] = "control"
            a["data-cta-label"] = text

    return str(_soup(str(soup)))


CSS_URL = re.compile(r"""url\(\s*['"]?([^'")\s]+)|@import\s+['"]([^'"]+)""", re.IGNORECASE)


def _foreign_css(css: str, url: str, allowed: set[str]) -> bool:
    """True if a style block loads anything (url(), @import) from another host."""
    for match in CSS_URL.finditer(css):
        target = match.group(1) or match.group(2)
        if target.startswith("data:"):
            continue
        if urlparse(urljoin(url, target)).netloc not in allowed:
            return True
    return False


def content_security_policy(*extra_hosts: str) -> str:
    """Browser-enforced allowlist: our own server, plus the control page's own host (and
    cfg control_extra_hosts) for images, styles and fonts. Nothing else can load, and no
    form can be sent."""
    other = "".join(f" https://{h}" for h in extra_hosts if h)
    return ("default-src 'none'; script-src 'self'; connect-src 'self'; "
            f"img-src 'self' data:{other}; style-src 'self' 'unsafe-inline'{other}; "
            f"font-src 'self' data:{other}; form-action 'none'; frame-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'")


def _plain(title: str, body_html: str, cfg: dict) -> str:
    page = (f'<!doctype html><html lang="de"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{html_lib.escape(title)}</title>"
            f"<style>body{{margin:0;font:1rem/1.5 system-ui,sans-serif;color:#1d1d1f;background:#fff}}"
            f"main{{max-width:40rem;margin:0 auto;padding:2rem 1rem}}</style></head>"
            f"<body><main>{body_html}</main></body></html>")
    soup = _soup(page)
    for old in soup.find_all("meta"):
        if (old.get("name") or "").lower() == "robots":
            old.decompose()
    soup.head.insert(0, soup.new_tag("meta", attrs={"name": "robots", "content": "noindex"}))
    banner = soup.new_tag("div", attrs={"data-case-banner": "", "role": "note",
                                        "style": BANNER_STYLE})
    banner.string = cfg["banner"]
    soup.body.insert(0, banner)
    return str(soup)


def thanks_page(cfg: dict) -> str:
    """No form, no tracker: a CTA click was already counted on the page before."""
    body = (f"<h1>{html_lib.escape(cfg['thanks_title'])}</h1>"
            f"<p>{html_lib.escape(cfg['thanks_text'])}</p>"
            f'<p><a href="/">Zur Übersicht der Testseiten</a></p>')
    return _plain(cfg["thanks_title"], body, cfg)


def index_page(cfg: dict, slugs: list[str]) -> str:
    """Plain list of served pages, for the local demo."""
    items = "".join(
        f'<li>{html_lib.escape(s)}: <a href="/p/{s}/">neue Seite</a> · '
        f'<a href="/p/{s}/control">Kontrolle (heutige Seite)</a></li>' for s in slugs)
    return _plain("Lokale Testseiten", f"<h1>Lokale Testseiten</h1><ul>{items}</ul>", cfg)


def tracker_js(cfg: dict | None = None) -> str:
    """The tracker, with the scroll depths taken from config/tracking.yaml."""
    if cfg is None:
        from pipeline.tracking.events import load_tracking_config
        cfg = load_tracking_config()
    depths = ", ".join(str(int(d)) for d in cfg["scroll_depths"])
    return TRACKER_JS.replace("__DEPTHS__", depths)


# No cookies, no browser storage, no device details. view_id is random per page view,
# letters only, kept in memory and gone when the page closes.
TRACKER_JS = r"""(function () {
  "use strict";
  var me = document.currentScript;
  if (!me) { return; }
  var page = me.getAttribute("data-page");
  var variant = me.getAttribute("data-variant");
  var intent = new URLSearchParams(window.location.search).get("intent") || "";
  var letters = "abcdefghijklmnopqrstuvwxyz";
  var bytes = new Uint8Array(16);
  window.crypto.getRandomValues(bytes);
  var viewId = "";
  for (var i = 0; i < bytes.length; i++) { viewId += letters[bytes[i] % 26]; }

  function send(event, extra) {
    var body = { event: event, page: page, variant: variant, intent: intent, view_id: viewId };
    for (var k in extra) { body[k] = extra[k]; }
    var data = JSON.stringify(body);
    if (navigator.sendBeacon) {
      navigator.sendBeacon("/track", new Blob([data], { type: "application/json" }));
    } else {
      fetch("/track", { method: "POST", body: data, keepalive: true,
                        headers: { "Content-Type": "application/json" } });
    }
  }

  send("page_view", {});

  var depths = [__DEPTHS__];
  var sent = {};
  function onScroll() {
    var doc = document.documentElement;
    var seen = (window.scrollY + window.innerHeight) / Math.max(doc.scrollHeight, 1) * 100;
    for (var j = 0; j < depths.length; j++) {
      var d = depths[j];
      if (seen >= d - 0.5 && !sent[d]) { sent[d] = true; send("scroll_depth", { depth: d }); }
    }
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("load", onScroll);

  if ("IntersectionObserver" in window) {
    var reached = {};
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        var key = entry.target.getAttribute("data-section");
        if (entry.isIntersecting && key && !reached[key]) {
          reached[key] = true;
          send("section_reached", { section: key });
          observer.unobserve(entry.target);
        }
      });
    });
    document.querySelectorAll("[data-section]").forEach(function (el) { observer.observe(el); });
  }

  document.addEventListener("click", function (e) {
    var cta = e.target.closest ? e.target.closest("[data-cta]") : null;
    if (!cta) { return; }
    var label = cta.getAttribute("data-cta-label") || cta.textContent.replace(/\s+/g, " ").trim();
    send("cta_click", { cta_label: label.slice(0, 80) });  // server keeps known labels only
  });
})();
"""
