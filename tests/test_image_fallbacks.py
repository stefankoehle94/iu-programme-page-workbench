"""Phase B part 3 (the user via Control, 2026-12-03: "Yes, this order"): empty picture slots are
filled IU's own → Pexels → Cloudflare FLUX.1 [schnell]. Pexels and FLUX need keys the user
creates; without a key the step is "not run: no key", never a pass and never a network call.
All HTTP here is fake."""
import base64
import json

import pytest

from pipeline.images import stock
from pipeline.images.select import load_rules

RULES = load_rules()
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def photo(pid, alt):
    return {"id": pid, "alt": alt, "url": f"https://www.pexels.com/photo/x-{pid}/",
            "photographer": "A. Person", "photographer_url": "https://www.pexels.com/@a",
            "src": {"large2x": f"https://images.pexels.com/photos/{pid}/p.jpeg?w=1880"}}


class FakeHttp:
    def __init__(self, photos=None, image=PNG, fail=False):
        self.photos, self.image, self.fail, self.calls = photos or [], image, fail, []

    def get(self, url, headers=None, params=None):
        self.calls.append(("GET", url, headers, params))
        return {"photos": self.photos}

    def post(self, url, headers=None, json=None):
        self.calls.append(("POST", url, headers, json))
        if self.fail:
            raise RuntimeError("HTTP 429")
        return {"success": True, "result": {"image": base64.b64encode(self.image).decode()}}


def empty(slots=("content", "career")):
    manifest = {"programme": "p", "mode": "snapshots", "images": []}
    log = {"programme": "p", "candidates": [], "empty_slots": list(slots)}
    return manifest, log


def run(tmp_path, http, env, slots=("content", "career"), facts=None):
    manifest, log = empty(slots)
    stock.fill(manifest, log, "p", "Soziale Arbeit", tmp_path, RULES, facts or [],
               env=env, http=http, today="2026-12-03")
    return manifest, log


KEYS = {"PEXELS_API_KEY": "k", "CLOUDFLARE_ACCOUNT_ID": "a", "CLOUDFLARE_API_TOKEN": "t"}


def test_order_in_config():
    assert [p["name"] for p in RULES["fallbacks"]] == ["pexels", "flux"]


def test_without_keys_not_run_and_no_call(tmp_path):
    http = FakeHttp([photo(1, "Eine Frau lernt am Laptop")])
    m, log = run(tmp_path, http, env={})
    assert m["images"] == [] and http.calls == []
    steps = {s["provider"]: s for s in log["fallbacks"]}
    assert steps["pexels"]["status"] == "not_run" and "PEXELS_API_KEY" in steps["pexels"]["reason"]
    assert steps["flux"]["status"] == "not_run" and "CLOUDFLARE_API_TOKEN" in steps["flux"]["reason"]
    assert log["empty_slots"] == ["content", "career"]


def test_pexels_fills_empty_slots_with_its_alt_and_licence(tmp_path):
    http = FakeHttp([photo(1, "Eine Frau lernt am Laptop"), photo(2, "Zwei Menschen im Gespräch")])
    m, log = run(tmp_path, http, env={"PEXELS_API_KEY": "k"})
    assert [e["slot"] for e in m["images"]] == ["content", "career"]
    e = m["images"][0]
    assert e["origin"] == "pexels" and e["source_url"].startswith("https://images.pexels.com/")
    assert e["alt"] == "Eine Frau lernt am Laptop" and e["alt_source"] == "pexels"
    assert "Pexels" in e["rights"] and e["ai_generated"] is False and e["photographer"]
    assert http.calls[0][2] == {"Authorization": "k"} and http.calls[0][3]["query"]
    assert log["empty_slots"] == []


def test_pexels_query_comes_from_config_not_by_hand(tmp_path):
    http = FakeHttp([photo(1, "Eine Frau lernt am Laptop")])
    run(tmp_path, http, env={"PEXELS_API_KEY": "k"}, slots=("content",))
    want = RULES["fallbacks"][0]["queries"]["content"].format(topic="Soziale Arbeit")
    assert http.calls[0][3]["query"] == want


@pytest.mark.parametrize("alt,rule", [
    ("", "no_alt_text"),
    ("Studierende im Hörsaal auf dem Campus", "pool_study_model_or_place"),
    ("Eine Psychologin im Gespräch", "implies_licensed_profession"),
    ("Das beste Team mit Award", "claim_in_alt"),
])
def test_plant_pexels_photo_breaking_a_rule_is_dropped(tmp_path, alt, rule):
    http = FakeHttp([photo(9, alt)])
    m, log = run(tmp_path, http, env={"PEXELS_API_KEY": "k"}, slots=("content",))
    assert m["images"] == []
    assert any(c["rule"] == rule for c in log["candidates"] if c.get("provider") == "pexels")


def test_same_photo_never_fills_two_slots(tmp_path):
    http = FakeHttp([photo(1, "Eine Frau lernt am Laptop")])
    m, _ = run(tmp_path, http, env={"PEXELS_API_KEY": "k"})
    assert [e["slot"] for e in m["images"]] == ["content"]


def test_flux_fills_what_pexels_left_with_ai_label(tmp_path):
    http = FakeHttp([])
    m, log = run(tmp_path, http, env=KEYS, slots=("career",))
    e = m["images"][0]
    assert e["origin"] == "generated" and e["ai_generated"] is True
    assert e["alt"] == RULES["fallbacks"][1]["alts"]["career"]
    assert (tmp_path / "data/images/p" / e["file"]).read_bytes() == PNG
    assert "flux-1-schnell" in http.calls[-1][1] and http.calls[-1][2]["Authorization"] == "Bearer t"
    assert "Apache" in e["rights"]


def test_flux_daily_cap_is_kept(tmp_path):
    cap = RULES["fallbacks"][1]["max_per_day"]
    ledger = tmp_path / "data/images/_generated_ledger.json"
    ledger.parent.mkdir(parents=True)
    ledger.write_text(json.dumps({"2026-12-03": cap}))
    http = FakeHttp([])
    m, log = run(tmp_path, http, env=KEYS, slots=("career",))
    assert m["images"] == [] and not [c for c in http.calls if c[0] == "POST"]
    flux = next(s for s in log["fallbacks"] if s["provider"] == "flux")
    assert flux["status"] == "not_run" and "cap" in flux["reason"]


def test_flux_error_is_logged_not_raised(tmp_path):
    m, log = run(tmp_path, FakeHttp([], fail=True), env=KEYS, slots=("career",))
    flux = next(s for s in log["fallbacks"] if s["provider"] == "flux")
    assert m["images"] == [] and flux["status"] == "fail" and "429" in flux["reason"]


def test_manifest_checks_accept_pexels_and_generated_entries(tmp_path):
    from pipeline.images import reuse
    folder = tmp_path / "data/images/p"
    folder.mkdir(parents=True)
    (folder / "a.jpg").write_bytes(PNG)
    base = {"file": "a.jpg", "sha256": reuse.sha256(PNG), "alt": "Eine Frau lernt",
            "fetched_at": "x"}
    pex = {**base, "slot": "content", "origin": "pexels", "source_id": "pexels:1",
           "source_url": "https://images.pexels.com/photos/1/p.jpeg", "rights": "Pexels License"}
    gen = {**base, "slot": "career", "origin": "generated", "source": "cloudflare flux",
           "rights": "Apache 2.0", "ai_generated": True}
    assert reuse.image_problems({"programme": "p", "images": [pex, gen]}, tmp_path) == []


def test_plant_pexels_entry_from_another_host_fails(tmp_path):
    from pipeline.images import reuse
    e = {"slot": "content", "origin": "pexels", "file": "a.jpg", "source_id": "pexels:1",
         "source_url": "https://evil.example/p.jpeg", "fetched_at": "x", "sha256": "x",
         "alt": "x", "rights": "x"}
    assert any("not allowed" in p for p in reuse.image_problems({"programme": "p", "images": [e]}, tmp_path))


# ---------- code review fixes (2026-12-03) ----------

def test_suite_never_sees_image_keys():
    import os
    assert not any(os.environ.get(k) for k in KEYS)


@pytest.mark.parametrize("alt", ["A psychologist talking to a patient", "Woman with laptop at home"])
def test_plant_english_alt_text_is_dropped(tmp_path, alt):
    """The alt-text rules are German; an English alt would slip past them and is wrong on a
    lang=de page."""
    m, log = run(tmp_path, FakeHttp([photo(5, alt)]), env={"PEXELS_API_KEY": "k"}, slots=("content",))
    assert m["images"] == []
    assert any(c["rule"] == "alt_not_german" for c in log["candidates"] if c.get("provider") == "pexels")


class FailSecond(FakeHttp):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.n = 0

    def get(self, url, headers=None, params=None):
        self.n += 1
        if self.n == 2:
            raise RuntimeError("HTTP 500")
        return super().get(url, headers, params)

    def post(self, url, headers=None, json=None):
        self.n += 1
        if self.n == 2:
            raise RuntimeError("HTTP 500 for https://api.cloudflare.com/client/v4/accounts/a/ai/run/x")
        return super().post(url, headers, json)


def test_pexels_error_keeps_what_was_already_chosen(tmp_path):
    http = FailSecond([photo(1, "Eine Frau lernt am Laptop")])
    m, log = run(tmp_path, http, env={"PEXELS_API_KEY": "k"})
    assert [e["slot"] for e in m["images"]] == ["content"] and log["empty_slots"] == ["career"]
    step = log["fallbacks"][0]
    assert step["status"] == "partial" and step["filled"] == ["content"] and "500" in step["reason"]


def test_flux_error_keeps_the_first_picture_and_counts_both_calls(tmp_path):
    m, log = run(tmp_path, FailSecond([]), env={"CLOUDFLARE_ACCOUNT_ID": "a", "CLOUDFLARE_API_TOKEN": "t"})
    assert [e["slot"] for e in m["images"]] == ["content"]
    ledger = json.loads((tmp_path / "data/images/_generated_ledger.json").read_text())
    assert ledger["2026-12-03"] == 2          # a failed call may still cost; it counts
    flux = log["fallbacks"][1]
    assert "accounts/a/" not in flux["reason"]  # the account id never reaches the log


def test_partial_fill_names_the_slots_left(tmp_path):
    m, log = run(tmp_path, FakeHttp([photo(1, "Eine Frau lernt am Laptop")]), env={"PEXELS_API_KEY": "k"})
    step = log["fallbacks"][0]
    assert step["status"] == "partial" and "career" in step["reason"]


def test_slot_without_prompt_is_not_run_not_fail(tmp_path):
    import copy
    rules = copy.deepcopy(RULES)
    rules["fallbacks"][0]["queries"] = {}
    manifest, log = empty(("content",))
    stock.fill(manifest, log, "p", "X", tmp_path, rules, [], env={"PEXELS_API_KEY": "k"},
               http=FakeHttp(), today="2026-12-03")
    assert log["fallbacks"][0]["status"] == "not_run"
