# Vulture allowlist (code audit 2026-12-05). tests/test_hygiene.py runs
#     vulture app pipeline tests/vulture_allowlist.py --min-confidence 60
# and fails on any finding not listed here. A new entry needs a reason; an orphan is removed,
# or marked "# kept for <doc §>" where it is defined, never only listed here.
# Vulture matches by name: an entry also hides the same name elsewhere, so keep this short.
# ruff: noqa
# flake8: noqa
_ = None

# ---- framework hooks: called by name by the standard library, never by our code ----
_.do_GET            # http.server handlers (pipeline/serve/server.py, pipeline/lighthouse.py)
_.do_POST
_.log_message
_.handle_error      # socketserver error hook (pipeline/serve/server.py)
fmt                 # log_message's signature
client_address      # handle_error's signature
server_version      # BaseHTTPRequestHandler class attributes
sys_version
daemon_threads      # ThreadingHTTPServer class attribute

# ---- outside this audit's area (app, create, step_gates, serve, run): each owner decides ----
# Build (pipeline/build)
check_eval          # pipeline/build/evals.py: kept for tests/evals (eval API)
next_step           # pipeline/build/request.py: kept for HANDOVER_UPDATE_01 §2.1
blueprint           # pipeline/build/request.py: kept for HANDOVER_UPDATE_01 §2.1
load_request        # pipeline/build/request.py: kept for HANDOVER_UPDATE_01 §2.1
# Facts / checks
explain             # pipeline/checks/text.py (its last app caller, app/annotate.py, was removed 2026-12-05)
value_warnings      # pipeline/fact_decide.py (app/review.py's unused re-export removed 2026-12-05)
raw_id              # pipeline/facts.py
variant_ids         # pipeline/facts.py: unused parameters
audit_every         # pipeline/facts.py: unused parameters
# Keywords
NoVolumeProvider    # pipeline/keywords/volume.py: kept for docs/keyword_loop.md (free provider)
# Registry
RegistryBroken      # pipeline/registry.py
only_on             # pipeline/registry.py
buildable           # pipeline/registry.py
sync                # pipeline/registry.py

# ---- personalisation spec (docs/superpowers/specs/2026-12-06-personalisation-design.md §6.3) ----
load_spec           # pipeline/personalise/spec.py: used by the next personalisation tasks (build, resolve)
validate_spec       # pipeline/personalise/spec.py: same
secondary_step      # pipeline/build/request.py: same (secondary button by stage)
load_fact_fields    # pipeline/personalise/spec.py: same (loader for validate_spec)
build_variants      # pipeline/personalise/variants.py: called from build/loop.py; resolve (next task) reads the block
model_order         # pipeline/personalise/variants.py: same
referrer_category   # pipeline/personalise/place.py: called by place(); Part B/C (server) call place and resolve
place               # pipeline/personalise/place.py: same
resolve             # pipeline/personalise/resolve.py: Part B (checks per view) and Part C (render, server) call it
reachable_views     # pipeline/personalise/resolve.py: same (Part B checks every reachable view)
ViewKey             # pipeline/personalise/resolve.py: same
