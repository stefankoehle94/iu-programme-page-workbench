/* Page script (personalisation spec 6.1, 6.2, 6.5, 7a.5). Inlined by programme.html.j2 only on a
   resolved view. No network call, no cookie. Nothing is written to the browser before "Ja":
   the profile (key iu_profile) exists only after "Ja", and only for 30 days.
   Changes during a visit: the stage only moves up, and a move only swaps the secondary button.
   The hook, the sections and nothing else change after load. Nothing changes before the first
   user input, except that a saved profile may send you once to the matching view (see below). */
(function () {
  "use strict";
  var KEY = "iu_profile", MAX_AGE_MS = 30 * 24 * 3600 * 1000;
  var view = null;
  try { view = JSON.parse(document.getElementById("iu-view").textContent); } catch (e) { return; }
  if (!view || !view.stages) return;

  var consent = false, profile = null, stage = view.stage, finder = {}, model = "";

  function store() { try { return window.localStorage; } catch (e) { return null; } }
  function read() {
    var s = store(), p = null;
    if (!s) return null;
    try { p = JSON.parse(s.getItem(KEY)); } catch (e) { p = null; }
    var t = p && typeof p === "object" ? Date.parse(p.saved_at) : NaN;
    if (!p || isNaN(t) || Date.now() - t > MAX_AGE_MS || typeof p.visitor_id !== "string") {
      try { s.removeItem(KEY); } catch (e) { /* nothing to do */ }
      return null;
    }
    return p;
  }
  function randomId() {
    var a = new Uint8Array(16), out = "";
    (window.crypto || window.msCrypto).getRandomValues(a);
    for (var i = 0; i < a.length; i++) out += (a[i] < 16 ? "0" : "") + a[i].toString(16);
    return out;
  }
  function save() {
    var s = store();
    if (!consent || !s) return;
    profile = profile || { visitor_id: randomId(), visits: 1 };
    profile.interest = view.interest;
    profile.stage = stage;
    profile.finder = finder;
    profile.model = model;
    profile.saved_at = new Date().toISOString();
    try { s.setItem(KEY, JSON.stringify(profile)); } catch (e) { /* storage full or blocked */ }
  }
  function forget() {
    var s = store();
    profile = null;
    if (s) { try { s.removeItem(KEY); } catch (e) { /* nothing to do */ } }
  }
  function rank(st) { return view.stages.indexOf(st); }

  /* A saved profile (earlier visit, "Ja") sends this visit once to the view it earned: the server
     renders that view, so nothing jumps on the page. The check on the address stops a loop. */
  var saved = read();
  if (saved) {
    consent = true;
    var target = { intent: saved.interest, stage: saved.stage };
    var url = new URL(window.location.href), differs = false;
    if (typeof target.intent === "string" && target.intent && target.intent !== "default"
        && target.intent !== view.interest && url.searchParams.get("intent") !== target.intent) differs = true;
    if (rank(target.stage) > rank(view.stage) && url.searchParams.get("stage") !== target.stage) differs = true;
    if (differs) {
      if (target.intent && target.intent !== "default") url.searchParams.set("intent", target.intent);
      if (rank(target.stage) > rank(view.stage)) url.searchParams.set("stage", target.stage);
      try { window.location.replace(url.toString()); return; } catch (e) { /* stay on this view */ }
    }
  }

  function applyStage(next) {
    document.body.setAttribute("data-stage", next);
    var buttons = document.querySelectorAll('[data-cta="secondary"]');
    var all = view.stage_secondary || {};
    if (!Object.prototype.hasOwnProperty.call(all, next)) return;   // no entry: leave the buttons alone
    var step = all[next];                                           // null = remove them
    for (var i = 0; i < buttons.length; i++) {
      var b = buttons[i];
      if (b.closest(".site-header")) continue;       // the header button repeats the primary
      if (!step) { b.parentNode.removeChild(b); continue; }
      b.textContent = step.label;
      b.setAttribute("href", step.href);
    }
  }
  /* An in-visit event moves the stage to the one the spec names for it (view.moves, from
     config/personalisation.yaml). An event the spec does not list moves nothing. */
  function onEvent(name) {
    var moves = view.moves;
    if (!moves || !Object.prototype.hasOwnProperty.call(moves, name)) return;
    if (typeof moves[name] === "string") moveTo(moves[name]);
  }
  function moveTo(next) {
    if (rank(next) <= rank(stage) || rank(next) < 0) return;      // only up
    stage = next;
    applyStage(next);
    save();
  }

  function ready() {
    var bar = document.getElementById("consent");
    function show() { if (bar) bar.hidden = false; }
    function hide() { if (bar) bar.hidden = true; }

    if (saved) { profile = saved; profile.visits = (Number(profile.visits) || 0) + 1; model = profile.model || ""; finder = profile.finder || {}; save(); }
    else show();

    if (bar) bar.addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest("button[data-consent]") : null;
      if (!b) return;
      if (b.getAttribute("data-consent") === "ja") { consent = true; save(); }
      else { consent = false; forget(); }
      hide();
    });
    var reopen = document.querySelector("[data-consent-reopen]");
    if (reopen) reopen.addEventListener("click", function (e) { e.preventDefault(); show(); });

    document.addEventListener("click", function (e) {
      var t = e.target;
      if (!t || !t.closest) return;
      if (t.closest("a[data-model-link]")) { onEvent("model_link_opened"); return; }
      if (t.closest('[data-cost-time], [data-section="cost_time"], [data-section="cost"]')) onEvent("cost_table_opened");
    });
    window.addEventListener("hashchange", function () {
      if (/^#(cost_time|cost)$/.test(window.location.hash)) onEvent("cost_table_opened");
    });

    var form = document.querySelector('[data-interactive="finder"]');
    if (form) form.addEventListener("change", function () {
      var sets = form.querySelectorAll("fieldset[data-question]"), picked = {}, all = sets.length > 0;
      for (var i = 0; i < sets.length; i++) {
        var on = sets[i].querySelector("input:checked");
        if (on) picked[on.name] = on.getAttribute("data-label"); else all = false;
      }
      finder = picked;
      var match = document.querySelector("[data-model-cards] .match");
      model = match ? (match.getAttribute("data-model") || "") : "";
      if (all) onEvent("finder_finished"); else save();
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ready); else ready();
})();
