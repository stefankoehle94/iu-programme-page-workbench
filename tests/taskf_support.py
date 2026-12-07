"""Shared fakes for the Task F flow tests: a runner that writes one hook per interest and a
fake Lighthouse (layout shift by view-name substring, optional fixable audit). Offline only."""
import json

from pipeline import lighthouse as L
from tests.test_phase5_offline import EchoRunner

HOOKS = {"default": "Finde heraus, ob Klangökologie zu Dir passt."}


class HookRunner(EchoRunner):
    reviser_mode = "echo"          # echo = all hooks come back; default_only = only `default`

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        role = self.calls[-1]
        data = json.loads(user)
        if role == "writer":
            hooks = dict(HOOKS)
            for r in data.get("interests") or []:
                hooks[r["interest"]] = (f"Schau Dir in Ruhe an, wie das Studium für Dich "
                                        f"aussieht ({r['interest']}).")
            out["hooks"] = hooks
            self.out = json.loads(json.dumps(out))
        if role == "reviser" and self.reviser_mode == "default_only":
            out = {**out, "hooks": dict(HOOKS)}
        return out


class FakeChrome:
    """cls: {url substring: CLS}; fixable: report a fixable audit failing; down: no result."""

    def __init__(self):
        self.cls, self.fixable, self.urls = {}, False, []

    def run(self, args, timeout, chrome):
        url = args[0]
        self.urls.append(url)
        cls = next((v for k, v in self.cls.items() if k in url), 0.01)
        audits = {"largest-contentful-paint": {"numericValue": 1000},
                  "cumulative-layout-shift": {"numericValue": cls},
                  "total-blocking-time": {"numericValue": 10}}
        if self.fixable:
            audits["image-alt"] = {"score": 0, "scoreDisplayMode": "binary", "title": "img alt"}
        cats = {c: {"score": 0.5 if self.fixable and c == "accessibility" else 1.0}
                for c in ["performance", "accessibility", "best-practices", "seo"]}
        return 0, json.dumps({"categories": cats, "audits": audits, "configSettings": {}})

    def audit(self, root, slug, rel, cfg):
        return L.audit_pages(root, cfg, pages=[{"slug": slug, "rel": rel}], base_url="http://fake",
                             run=self.run, chrome=None, now="2026-12-07T00:00:00Z")[0]


class JudgeFailsHookAfterRevise(HookRunner):
    """From the reviser's first call on, the judge says hook:<interest> makes a claim."""
    fail_interest = "cost"

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if self.calls[-1] == "judge" and "reviser" in self.calls:
            for s in out["sentences"]:
                if s["id"] == f"hook:{self.fail_interest}":
                    s["verdict"], s["reason"] = "framing_has_claim", "claims cheapest"
        return out
