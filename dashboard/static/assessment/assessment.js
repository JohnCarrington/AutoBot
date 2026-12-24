/* The Market assessment tab (owner's brief, 21 December 2026). DISPLAY ONLY: it shows what each producer published
   (the engine's market-assessment snapshot, the planner, STP, the news reader) and never controls trading. Read only:
   it only GETs /api/assessment/overview. Nothing is forecast, classified or recommended here. Built with DOM calls,
   never HTML strings, so nothing from the records is run as HTML. Loaded by index.html when the tab is first opened. */
(function () {
  "use strict";
  const API = "/api/assessment/";
  const S = {root: null, timer: null, ptimer: null, data: null, scale: 10000, cards: {}};

  // ---- helpers -------------------------------------------------------------------------------------------------
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.textContent = text; return e; }
  function add(parent, ...kids) { kids.forEach(k => k && parent.appendChild(k)); return parent; }
  const ukFmt = new Intl.DateTimeFormat("en-GB", {timeZone: "Europe/London", weekday: "short", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit"});
  const when = (iso) => { if (!iso) return "–"; const d = new Date(iso); return isNaN(d) ? String(iso) : ukFmt.format(d) + " UK"; };
  const ukSec = new Intl.DateTimeFormat("en-GB", {timeZone: "Europe/London", hour: "2-digit", minute: "2-digit", second: "2-digit"});
  const whenS = (iso) => { if (!iso) return "–"; const d = new Date(iso); return isNaN(d) ? String(iso) : ukSec.format(d) + " UK"; };
  const nice = (x) => (x === null || x === undefined || x === "") ? "–" : String(x).replace(/_/g, " ");
  // IG points (12776.6) to GBP/USD notation (1.27766): presentation only
  function px(x) {
    if (x === null || x === undefined || x === "") return "–";
    const v = Number(x);
    if (!isFinite(v) || Math.abs(v) < 1000 || Math.abs(v) >= 100000) return String(x);
    return (v / S.scale).toFixed(5);
  }
  const dirClass = (d) => { d = String(d || "").toLowerCase();
    return /down|bear|sell/.test(d) ? "bear" : /up|bull|buy/.test(d) ? "bull" : "neutral"; };
  const arrow = (d) => { const c = dirClass(d); return c === "bear" ? "▼ " : c === "bull" ? "▲ " : "◆ "; };
  function ref(r) {             // a structural reference {price, known, pivot, source}
    if (!r) return "–";
    if (typeof r !== "object") return px(r);
    return px(r.price) + (r.pivot ? " · " + when(r.pivot) : "") + (r.source ? " · " + nice(r.source) : "");
  }
  function card(title, sub) {
    const c = el("section", "ma-card");
    const h = add(el("h3"), el("span", "", title));
    if (sub) h.appendChild(el("span", "ma-src", sub));
    return add(c, h);
  }
  function unavailable(c, sec) { c.appendChild(el("div", "ma-na", (sec && sec.why) || "not available")); return c; }
  function kv(rows) {
    const t = el("div", "ma-kv");
    rows.forEach(([k, v, cls]) => { if (v === undefined) return; t.appendChild(add(el("div", "ma-kvi"), el("div", "k", k), el("div", "v " + (cls || ""), (v === null || v === "") ? "–" : String(v)))); });
    return t;
  }
  function table(head, rows) {
    const wrap = el("div", "ma-tablewrap"), t = el("table", "ma-table"), th = el("tr");
    head.forEach(h => th.appendChild(el("th", "", h)));
    add(t, add(el("thead"), th));
    const tb = el("tbody");
    rows.forEach(r => { const tr = el("tr"); r.forEach(c => { const td = el("td");
      if (c instanceof Node) td.appendChild(c); else if (c && typeof c === "object") { td.textContent = c.text; if (c.cls) td.className = c.cls; } else td.textContent = (c === null || c === undefined || c === "") ? "–" : String(c);
      tr.appendChild(td); }); tb.appendChild(tr); });
    return add(wrap, add(t, tb));
  }
  async function get(path) {
    const r = await fetch(API + path, {credentials: "same-origin", cache: "no-store"});
    if (r.status === 401) { location.hash = ""; location.reload(); throw new Error("logged out"); }
    const data = await r.json().catch(() => ({ok: false, error: "bad answer"}));
    if (!r.ok || !data.ok) throw new Error(data.error || ("HTTP " + r.status));
    return data;
  }

  // ---- sections ------------------------------------------------------------------------------------------------
  function scaleRows(rows, tfs, names) {
    return tfs.map(tf => {
      const r = (rows || {})[tf] || {};
      const rel = r.relative_to_parents ? Object.entries(r.relative_to_parents).map(([p, v]) => names[p] + " " + v).join(", ") : "";
      const rng = r.range ? px((r.range.lower || {}).price) + " – " + px((r.range.upper || {}).price) : "";
      return [names[tf], {text: arrow(r.direction) + nice(r.direction), cls: dirClass(r.direction)},
              nice(r.status) + (r.status_rule ? " — " + r.status_rule : ""), ref(r.origin), ref(r.protected),
              px(r.observed_extreme) + (r.travelled_pips ? " (" + r.travelled_pips + " pips)" : ""),
              rng || "–", rel || "–", nice(r.selected_source) + (r.missing_rule ? " · missing rule: " + r.missing_rule : "")];
    });
  }
  const SCALE_HEAD = ["Scale", "Direction", "Status (rule)", "Origin", "Protected swing", "Observed extreme", "Range", "Against parents", "Source"];

  function structureCards(d) {
    const st = d.structure || {}, names = {"1w": "Weekly", "1d": "Daily", "4h": "H4", "1h": "H1", "5m": "M5"};
    const c1 = card("Shared market structure — H4, H1, M5", (st.shared || {}).source);
    if (!(st.shared || {}).available) unavailable(c1, st.shared);
    else {
      c1.appendChild(table(SCALE_HEAD, scaleRows(st.shared.data, ["4h", "1h", "5m"], names)));
      const h1 = (st.shared.data["1h"] || {}).hourly_layer;
      if (h1) c1.appendChild(kv(Object.entries(h1).filter(([, v]) => v === null || typeof v !== "object").map(([k, v]) => ["H1 layer · " + nice(k), typeof v === "string" && /^\d{4,5}(\.\d+)?$/.test(v) ? px(v) : nice(v)])));
    }
    const c2 = card("Weekly and daily context", (st.context || {}).source);
    c2.appendChild(el("div", "ma-unvalidated", d.unvalidated_label || st.unvalidated_label));
    if (!(st.context || {}).available) unavailable(c2, st.context);
    else c2.appendChild(table(SCALE_HEAD, scaleRows(st.context.data, ["1w", "1d"], names)));
    return [c1, c2];
  }

  function pmaText(p) {
    if (!p) return "no PMA reading";
    if (p.not_representable) return "not representable: " + p.not_representable;
    return nice(p.verdict) + " · " + nice(p.movement_status) + (p.price ? " · price " + px(p.price) + (p.price_known_at ? " at " + whenS(p.price_known_at) : "") : "") + (p.progress_pips ? " · progress " + p.progress_pips + " pips" : "") +
      (p.remaining_pips ? " · remaining " + p.remaining_pips + " pips" : "") + (p.destination_reached ? " · destination reached" : "") +
      (p.observed_beyond_invalidation ? " · beyond invalidation" : "");
  }
  function pmaCard(d) {
    const sec = d.pma || {}, c = card("PMA — current price-behaviour assessment", sec.source);
    const f = (sec.data || {}).freshness || {};
    if (f.published) {
      const age = el("div", "ma-meta" + (f.stale ? " ma-warn" : ""), "Published " + whenS(f.written_utc) +
        (f.age_seconds !== null && f.age_seconds !== undefined ? " · " + f.age_seconds + " s old" : "") +
        (f.stale ? " · STALE (older than " + f.stale_after_seconds + " s: no recent price, or the engine is not publishing)" : "") +
        " · refreshed every " + (S.data.pma_refresh_seconds || 5) + " s, independently of candle completion");
      c.appendChild(age);
    }
    if (!sec.available) return unavailable(c, sec);
    c.appendChild(kv([["Last price given to the PMA", whenS(sec.data.last_price_utc)], ["PMA clock", whenS(sec.data.clock_utc)]]));
    const rows = [];
    Object.entries(sec.data.records || {}).forEach(([id, p]) => rows.push(["anticipated movement", id, {text: nice((p || {}).verdict), cls: "ma-verdict"}, pmaText(p), (p && p.defining) ? nice(p.defining.kind) + " " + nice(p.defining.relation) + " · " + when(p.defining.t) : "–"]));
    Object.entries(sec.data.trades || {}).forEach(([id, p]) => rows.push(["open trade", id, {text: nice((p || {}).verdict), cls: "ma-verdict"}, pmaText(p), (p && p.defining) ? nice(p.defining.kind) + " " + nice(p.defining.relation) + " · " + when(p.defining.t) : "–"]));
    c.appendChild(rows.length ? table(["Scenario", "Identity", "Verdict", "Reading", "Defining evidence"], rows) : el("div", "ma-na", "no scenario under observation"));
    c.appendChild(el("div", "ma-note", "The PMA's verdict is evidence for a strategy's own validation step; it never authorises a trade and never feeds back into the planner."));
    return c;
  }

  function anticipatedCard(d) {
    const sec = d.anticipated || {}, c = card("Anticipated movements and destinations", sec.source);
    if (!sec.available) return unavailable(c, sec);
    c.appendChild(kv([["Planner's last analysis", when(sec.data.last_analysis_utc)], ["Planner data", sec.data.data_fresh === false ? "NOT fresh" : "fresh"]]));
    const rows = [];
    ["up", "down"].forEach(dir => (sec.data[dir] || []).forEach(r => {
      const z = r.entry_zone || [];
      const turns = (r.turning_locations || []).map(t => px(t.price) + (t.rank ? " (" + t.rank + ")" : "")).join(", ");
      const proj = (r.projection_candidates || []).map(t => px(t.price) + " " + nice(t.provenance)).join(", ");
      rows.push([{text: arrow(dir) + dir.toUpperCase(), cls: dirClass(dir)}, r.identity, nice(r.status), nice(r.expected_movement || r.opportunity),
                 px(z[0]) + " – " + px(z[1]) + (z[2] ? " " + z[2] : ""), px(r.destination) + (r.intermediate ? " · int " + px(r.intermediate) : "") + (r.extended ? " · ext " + px(r.extended) : ""),
                 px(r.invalidation_close), nice(r.credibility), nice(r.reward_to_invalidation), turns || "–", proj || "–", pmaText(r.pma)]);
    }));
    c.appendChild(rows.length ? table(["Direction", "Record", "Status", "Expected movement", "Entry zone", "Destination", "Invalidation (close)", "Credibility", "Reward:invalidation", "Turning locations", "Projection candidates", "PMA"], rows)
                              : el("div", "ma-na", "no anticipated movement published by the planner now"));
    c.appendChild(el("div", "ma-note", "The record anticipates; it does not authorise. A strategy signal outside any anticipated movement is recorded as \"no anticipated movement\"."));
    return c;
  }

  function stpCard(d) {
    const sec = d.stp || {}, c = card("STP — active sequential movement and opposing plans", sec.source);
    const data = sec.data || {};
    c.appendChild(kv([["STP_SEQUENTIAL_MOVEMENT", data.switch_on ? "on" : "off"]]));
    const m = data.movement;
    if (!sec.available || !m) c.appendChild(el("div", "ma-na", sec.why || "no active movement"));
    else {
      c.appendChild(kv([["Direction", arrow(m.dir) + m.dir, dirClass(m.dir)], ["State", nice(m.state)], ["Origin", m.origin],
                        ["Origin zone", px((m.zone || [])[0]) + " – " + px((m.zone || [])[1])], ["Primary destination", px(m.primary)],
                        ["Intermediate", px(m.intermediate)], ["Extended", px(m.extended)], ["Zone break (close)", px(m.zone_break)],
                        ["Initiated", when(m.initiated_utc)], ["Cause", nice(m.cause)]]));
      const rows = (data.opposing || []).map(o => [{text: arrow(o.trade) + o.trade, cls: dirClass(o.trade)}, o.id, nice(o.status),
        px((o.entry_zone || [])[0]) + " – " + px((o.entry_zone || [])[1]), px(o.destination), px(o.invalidation), {text: nice(o["class"]), cls: "ma-class"}, when(o.created_utc)]);
      c.appendChild(el("div", "ma-sub", "Prospective opposing plans (STP's own classes: alternative, behind, obstacle, terminal)"));
      c.appendChild(rows.length ? table(["Trade", "Plan", "Status", "Entry zone", "Destination", "Invalidation", "Class", "Created"], rows) : el("div", "ma-na", "no opposing plan published now"));
    }
    const ev = data.events || [];
    if (ev.length) {
      c.appendChild(el("div", "ma-sub", "STP movement events (latest " + ev.length + ")"));
      c.appendChild(table(["Time", "Event", "Detail"], ev.map(e => [when(e.time_utc), nice(e.event),
        [e.cause, e.cls, e.trade, e.opportunity, e.why].filter(Boolean).map(nice).join(" · ") || "–"])));
    }
    return c;
  }

  function leg(l) { return l ? nice(l.direction) + (l.change_pips !== null && l.change_pips !== undefined ? " " + l.change_pips + " pips" : "") + (l.complete ? "" : " (so far)") : "–"; }
  function newsCard(d) {
    const sec = d.news || {}, c = card("News — expectations, actual releases and observed reaction", sec.source);
    if (!sec.available) return unavailable(c, sec);
    const n = sec.data;
    c.appendChild(kv([["Calendar", nice(n.calendar)], ["Day news direction (live rule 9b, read unchanged)", nice(n.day_news_direction_live)],
                      ["Small releases today", n.small_releases], ["PMA reaction", n.pma_reactions_published ? "published" : nice(n.pma_reactions_why)]]));
    const rows = (n.releases || []).map(r => {
      const f = r.forecast || {}, a = r.actual || {}, p = r.price_facts || {};
      return [when(f.release_utc), (f.currency || "") + " " + (f.event || ""), nice(f.tier),
              "fc " + nice(f.forecast) + " · prev " + nice(f.previous), {text: nice(f.direction), cls: dirClass(f.direction)},
              nice(a.status) + (a.actual !== null && a.actual !== undefined ? " · " + a.actual : "") + (a.earliest_knowable_utc ? " · from " + when(a.earliest_knowable_utc) : ""),
              nice(a.surprise), "before " + leg(p.before) + " · first " + leg(p.first) + " · later " + leg(p.later),
              r.pma_reaction ? pmaText(r.pma_reaction) : "–"];
    });
    c.appendChild(rows.length ? table(["Release", "Event", "Tier", "Figures (forecast / previous)", "Expected for GBP/USD", "Actual", "Surprise", "Observed price (raw)", "PMA reaction"], rows)
                              : el("div", "ma-na", "no GBP or USD release today"));
    (n.notes || []).forEach(t => c.appendChild(el("div", "ma-note", t)));
    c.appendChild(el("div", "ma-note", "Forecast, actual and price reaction are kept apart: neither the forecast nor the surprise proves the direction. No-trade windows and the big-news take profit are unchanged."));
    return c;
  }

  function miCard(d) {
    const sec = d.market_intelligence || {}, c = card("Production Market Intelligence (context, not the shared assessment)", sec.source);
    if (!sec.available) return unavailable(c, sec);
    const m = sec.data, h4 = m.h4 || {}, h1 = m.hourly || {}, m5 = m.m5 || {}, dy = m.daily || {};
    c.appendChild(kv([["As of", when(m.as_of_utc)], ["Daily structure", nice(dy.structure), dirClass(dy.structure)],
                      ["H4", nice(h4.direction) + " · " + nice(h4.condition), dirClass(h4.direction)], ["H4 invalidation", px(h4.invalidation)],
                      ["Hourly", nice(h1.state) + " " + nice(h1.direction), dirClass(h1.direction)], ["M5", nice(m5.state) + " " + nice(m5.direction), dirClass(m5.direction)]]));
    return c;
  }

  function portfolioCard(d) {
    const sec = d.portfolio || {}, c = card("Other pairs and the portfolio profile", sec.source);
    if (!sec.available) return unavailable(c, sec);
    const col = sec.data.collection, p = sec.data.profile;
    if (col) {
      c.appendChild(kv([["Collected", Object.keys(col.pairs || {}).length + " pairs, " + (col.subscriptions === null ? "–" : col.subscriptions) + " of " + col.limit + " subscriptions"],
                        ["Written", col.age_minutes + " min ago"]]));
      c.appendChild(table(["Pair", "Last candle", "Ticks for", "Lost", "Not whole"], Object.entries(col.pairs || {}).map(([n, x]) =>
        [n, when(x.last_candle), (x.ticks_for || []).join(", ") || "–", String(x.lost), x.incomplete || "–"])));
    }
    if (p) {
      c.appendChild(kv([["Profile", p.profile + " (" + p.mode + ")"], ["Account", "£" + p.equity + ", highest £" + p.highest],
                        ["New trades", p.halted ? "stopped: " + p.halted : p.day_stopped ? "stopped until tomorrow (daily loss)" : "allowed"], ["Written", p.age_minutes + " min ago"]]));
      c.appendChild(table(["Position", "Opened", "Entry", "Stop", "Protected by", "On (D / H4 / H1)"], (p.positions || []).map(x =>
        [x.pair + " " + nice(x.direction) + " " + x.strategy, when(x.opened), x.entry, x.stop, x.protection.ref, [x.premise.daily, x.premise.h4, x.premise.h1].map(nice).join(" / ")])));
      c.appendChild(table(["Currency", "Risk £", "Exposure £"], Object.entries(p.currencies || {}).map(([n, x]) =>
        [n, x.risk_gbp + " of " + p.limits.currency_risk_gbp, x.exposure_gbp + " of " + p.limits.currency_exposure_gbp])));
      c.appendChild(table(["Refused", "What", "Why"], (p.refused || []).map(x => [when(x.t), x.pair + " " + nice(x.direction) + " " + x.kind, x.reasons.join("; ")])));
    }
    return c;
  }

  // ---- page ----------------------------------------------------------------------------------------------------
  function render() {
    const d = S.data, root = S.root;
    root.textContent = "";
    const wrap = el("div", "ma-wrap");
    const bar = add(el("div", "ma-flagbar"), add(el("div", "ma-title", "Market assessment "), el("span", "", d.pair || "")), el("div", "ma-flag", d.label));
    const sn = d.snapshot || {};
    const meta = el("div", "ma-meta", sn.published ? ("Engine snapshot as of " + when(sn.as_of_utc) + (sn.age_minutes !== null && sn.age_minutes !== undefined ? " · " + sn.age_minutes + " min old" : ""))
                                                    : ("Engine snapshot: " + (sn.why || "not published")));
    if (!sn.published) meta.classList.add("ma-warn");
    add(wrap, bar, meta, el("div", "ma-meta", "Page read " + when(d.as_of_utc) + " · refreshes every minute"));
    const grid = el("div", "ma-grid");
    structureCards(d).forEach(c => grid.appendChild(c));
    S.cards = {pma: pmaCard(d), anticipated: anticipatedCard(d)};
    add(grid, S.cards.pma, S.cards.anticipated, stpCard(d), newsCard(d), miCard(d), portfolioCard(d));
    wrap.appendChild(grid);
    root.appendChild(wrap);
  }
  // The PMA alone, at the status cadence (owner, 21 December 2026): its card and the anticipated movements' PMA column
  // are replaced in place; the structure and everything else keep the one-minute refresh.
  async function refreshPma() {
    if (!S.data || !S.cards.pma) return;
    try {
      const p = await get("pma");
      S.data.pma = p.pma;
      const recs = ((p.pma || {}).data || {}).records || {};
      const a = (S.data.anticipated || {}).data || {};
      ["up", "down"].forEach(dir => (a[dir] || []).forEach(r => { r.pma = recs[r.identity] || recs["P:" + r.identity] || null; }));
      const np = pmaCard(S.data), na = anticipatedCard(S.data);
      S.cards.pma.replaceWith(np); S.cards.anticipated.replaceWith(na);
      S.cards = {pma: np, anticipated: na};
    } catch (e) { /* the next poll tries again; the one-minute refresh is unaffected */ }
  }
  async function refresh() {
    try {
      S.data = await get("overview");
      S.scale = Number(S.data.price_scale) || 10000;
      render();
    } catch (e) {
      if (!S.data) S.root.textContent = "The market assessment could not be read (" + e.message + "). The rest of the dashboard is unaffected.";
    }
  }

  window.MA = {
    mount(root) { S.root = root; refresh().then(() => this.resume()); },
    resume() {
      clearInterval(S.timer); clearInterval(S.ptimer);
      S.timer = setInterval(() => { if (!document.hidden) refresh(); }, 60000);
      const every = Math.max(1, Number((S.data || {}).pma_refresh_seconds) || 5) * 1000;
      S.ptimer = setInterval(() => { if (!document.hidden) refreshPma(); }, every);
    },
    pause() { clearInterval(S.timer); clearInterval(S.ptimer); S.timer = S.ptimer = null; },
    _state: S,
  };
})();
