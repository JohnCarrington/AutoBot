"""Weekly/daily recognition test v2 (pre-registered: PREREGISTRATION_HTF_VALIDATION_V2.md). FROZEN SCORER.

Research only. Reads the server's candle store read only and the independent research archive's STRUCTURAL
RECOGNITION files only (never opened: any other member). No trade, no P&L, no tuning, no new number.

    python htf_prereg_v2.py verify  ZIP OUT_DIR    # archive inventory + hash/metric verification only; no scoring
    python htf_prereg_v2.py score   ZIP OUT_DIR    # verify, then score (refuses if verification fails)
    python htf_prereg_v2.py selfcheck OUT_DIR      # reader-code check only: no reference, no measure

Readers (side by side, no primary):
  P-found  protected_context.ProtectedSequence unchanged (planner latest-swing protection; swing list as found)
  P-alt    the same provider, the swing list alternated before P-B12 (consecutive same-kind swings: the more extreme
           kept, the earlier on a tie: the v1 reference's existing alternation rule)
  C1       native C1 campaign direction (campaign-origin protection; restoration on failed turn), same candles
References (retrospective, never an input):
  1d  label set A: the independent research's development_reference.csv dominant movements (turn = start_h4_end_utc,
      direction = direction); origin price = the archive H4 bar's low (UP) / high (DOWN) at the turn.
  1w  NOT INDEPENDENT: Williams W2 zigzag (SwingLedger rank >= 2, alternated) on all stored weekly candles.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import statistics as stx
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import adapters as A  # noqa: E402
import c1  # noqa: E402
import htf_context as H  # noqa: E402
import htf_validation as V  # noqa: E402
from swing_ledger import Bar as LBar, SwingLedger  # noqa: E402

UTC = timezone.utc
T = lambda *a: datetime(*a, tzinfo=UTC)  # noqa: E731
EXPECTED = Path("/home/autobot/autobot_reports/movement_delivery_htf_build/validation/historical_recognition.json")
STRUCTURAL = re.compile(r"^(development|later|november_mid)(_h4|_reference|_expected_bars|_expected_events)?\.csv$")

# ---- pre-registered periods (exclusions in the pre-registration, section 4) -------------------------------------
DAILY_END = T(2026, 3, 2)                       # D-A (scored 20 Dec) starts here: excluded from here on
DAILY_DEBUG = (T(2025, 1, 6), T(2025, 4, 1))    # v1 harness debug period: out of PRIMARY, in SECONDARY
WEEKLY_END = T(2026, 3, 1)                      # W-B (scored 20 Dec) starts here
WEEKLY_PRIMARY_START = T(2025, 1, 1)            # 2024 = v1 weekly harness debug period
WEEKLY_SECONDARY_START = T(2024, 1, 1)          # after W-A (2023, scored 20 Dec)


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ---- archive: inventory and verification (structural files only) -----------------------------------------------

def load_archive(zpath):
    z = zipfile.ZipFile(zpath)
    used, skipped = {}, []
    for info in z.infolist():
        if info.is_dir():
            continue
        name = info.filename
        base = name.rsplit("/", 1)[-1]
        if "/input/" in "/" + name and STRUCTURAL.match(base):
            used[base] = z.read(info)            # read into memory only; nothing extracted, nothing executed
        else:
            skipped.append(name)                 # never opened
    return used, skipped


def rows_of(b):
    return list(csv.DictReader(io.StringIO(b.decode("utf-8"))))


def c1_metrics(e, refrows, labelrows):
    """Exact copy of the independent build's validate_history.metrics (C1 only), for verification."""
    labels = [r["reference_direction"] for r in labelrows]
    assert len(labels) == len(e.bar_states)
    matched = []
    u = lambda x: datetime.fromisoformat(x.replace("Z", "+00:00")).astimezone(UTC)  # noqa: E731
    for ref in refrows:
        m = next((s for s in e.states if s["anchor_time"] == ref["start_h4_end_utc"] and s["new_direction"] ==
                  ref["direction"] and u(s["time"]) < u(ref["end_h4_end_utc"])), None)
        if m:
            matched.append((m, (u(m["time"]) - u(ref["start_h4_end_utc"])).total_seconds() / 86400))
    labelled = sum(bool(x) for x in labels)
    correct = sum(bool(x) and s["direction"] == x for x, s in zip(labels, e.bar_states))
    return dict(labelled=labelled, direction_agreement_pct=round(100 * correct / labelled, 2) if labelled else None,
                exact_matches=len(matched), reference_count=len(refrows),
                median_delay_days=round(stx.median(x[1] for x in matched), 2) if matched else None)


def verify(zpath):
    used, skipped = load_archive(zpath)
    exp = json.loads(EXPECTED.read_text())
    rep = dict(archive_sha256=sha(Path(zpath).read_bytes()), used={k: sha(v) for k, v in used.items()},
               skipped_never_opened=skipped, checks={}, ok=True)
    for block in ("development", "later"):
        chk = {}
        h4 = used.get(f"{block}_h4.csv")
        chk["h4_present"] = h4 is not None
        if h4 is not None:
            chk["h4_sha_matches"] = sha(h4) == exp[block]["input_sha256"]
            bars = [c1.Bar.from_csv_row(r) for r in rows_of(h4)]
            chk["h4_bars_match"] = len(bars) == exp[block]["archive_bars"]
            e = c1.Engine()
            for b in bars:
                e.update(b)
            got = [{k: s.get(k) for k in ("time", "new_direction", "reason", "campaign_origin", "origin_value")}
                   for s in e.states]
            want = [{k: s.get(k) for k in ("time", "new_direction", "reason", "campaign_origin", "origin_value")}
                    for s in exp[block]["comparison"]["C1"]["states"]]
            chk["c1_states_match"] = got == want
            if f"{block}_reference.csv" in used and f"{block}_expected_bars.csv" in used:
                m = c1_metrics(e, rows_of(used[f"{block}_reference.csv"]), rows_of(used[f"{block}_expected_bars.csv"]))
                w = {k: exp[block]["reference_metrics"]["C1"][k] for k in m}
                chk["c1_reference_metrics"] = m
                chk["c1_reference_metrics_match"] = m == w
            else:
                chk["c1_reference_metrics_match"] = False
        rep["checks"][block] = chk
        rep["ok"] = rep["ok"] and all(v for k, v in chk.items() if isinstance(v, bool))
    return rep, used


# ---- readers -------------------------------------------------------------------------------------------------------

def alternate_swings(found):
    out = []
    for x in found:
        if out and out[-1].kind == x.kind:
            if (x.kind == "high" and x.price > out[-1].price) or (x.kind == "low" and x.price < out[-1].price):
                out[-1] = x
            continue
        out.append(x)
    return out


class AlternatingPlanner:
    """planner.structure with its swing list alternated first; every other planner function unchanged."""

    def __init__(self, m):
        self._m = m

    def __getattr__(self, k):
        return getattr(self._m, k)

    def structure(self, settings, candles, timeframe, found=None):
        found = self._m.swings(settings, candles, timeframe) if found is None else found
        return self._m.structure(settings, candles, timeframe, found=alternate_swings(list(found)))


def readings(s):
    obs = {"P-found": H.FiveScaleObserver(s, H.open_store(), [], []),
           "P-alt": H.FiveScaleObserver(s, H.open_store(), [], [])}
    for tf in ("1w", "1d"):
        obs["P-alt"].rc.providers[tf].planner = AlternatingPlanner(H.planner_structure)
    st = obs["P-found"].store
    cs = st.read_range("1w", T(2000, 1, 1), V.HISTORY_END) + st.read_range("1d", T(2000, 1, 1), V.HISTORY_END)
    m5 = [c.start for c in st.read_range("5m", T(2026, 10, 1), V.HISTORY_END)]
    pts = sorted(((H.available_at(s, c, m5), 0 if c.timeframe == "1w" else 1, c) for c in cs), key=lambda x: (x[0], x[1]))
    side = s.chart.price
    tl = {(tf, m): V.Timeline() for tf in ("1w", "1d") for m in ("P-found", "P-alt", "C1")}
    observed = {(tf, m): [] for tf in ("1w", "1d") for m in ("P-found", "P-alt")}
    candles = {"1w": [], "1d": []}
    for t, _, c in pts:
        tf = c.timeframe
        candles[tf].append(c)
        close = getattr(c, f"{side}_close")
        for m, ob in obs.items():
            ob._candle(c, t, "v2")
            d = ob.rc.providers[tf].last
            tl[(tf, m)].put(t, d.direction, close)
            observed[(tf, m)].append((t, d.observed))
        camp = obs["P-found"].rc.engines[tf].campaign
        tl[(tf, "C1")].put(t, "unresolved" if camp is None else camp.direction.lower(), close)
    return tl, candles, observed


# ---- references ----------------------------------------------------------------------------------------------------

def u(x):
    return datetime.fromisoformat(x.replace(" ", "T").replace("Z", "+00:00")).astimezone(UTC)


def daily_turns(used):
    h4 = {u(r["end"]): r for r in rows_of(used["development_h4.csv"])}
    out = []
    for r in rows_of(used["development_reference.csv"]):
        t = u(r["start_h4_end_utc"])
        d = r["direction"].lower()
        bar = h4.get(t)
        origin = None if bar is None else Decimal(bar["low"] if d == "up" else bar["high"])
        out.append(dict(turn=t, direction=d, origin=origin, ref_end=u(r["end_h4_end_utc"])))
    return sorted(out, key=lambda x: x["turn"])


def weekly_turns(s, cs):
    side = s.chart.price
    lg = SwingLedger("1w")
    for c in cs:
        lg.update(LBar(c.end, getattr(c, f"{side}_high"), getattr(c, f"{side}_low"), c.end))
    sw = sorted({(p.ref.side, p.ref.price, p.ref.formation) for p in lg.history if p.rank >= 2},
                key=lambda x: (x[2], x[0]))
    z = V.alternate(sw)
    return [dict(turn=t, direction="up" if k == "low" else "down", origin=p, ref_end=None) for k, p, t in z]


def promotions(s, cs, tf, turn, direction):
    """Evidence only: Williams rank promotions (this scale, broker store) of the formation of the turn's side in the
    candle containing the turn time."""
    side = s.chart.price
    lg = SwingLedger(tf)
    for c in cs:
        lg.update(LBar(c.end, getattr(c, f"{side}_high"), getattr(c, f"{side}_low"), c.end))
    want = "low" if direction == "up" else "high"
    cand = next((c for c in cs if c.start < turn <= c.end), None)
    if cand is None:
        return {}
    return {f"W{p.rank}": p.known_at.isoformat() for p in lg.history if p.ref.side == want and p.ref.formation == cand.end}


# ---- measures ------------------------------------------------------------------------------------------------------

def score(tl, turns, p0, p1, mins, ppp, exclude=None):
    """Turns with p0 <= turn < p1 (minus `exclude` interval); window = turn -> next turn, truncated at p1 (censored)."""
    allt = sorted(turns, key=lambda x: x["turn"])
    scored = [x for x in allt if p0 <= x["turn"] < p1 and not (exclude and exclude[0] <= x["turn"] < exclude[1])]
    per = []
    for x in scored:
        i = allt.index(x)
        nxt = allt[i + 1]["turn"] if i + 1 < len(allt) else (x["ref_end"] or p1)
        end = min(nxt, p1)
        d = x["direction"]
        hit = None
        if tl.at(x["turn"]) == d:
            hit = (x["turn"], None, "carried_in")
        else:
            for t, v, price in tl.ch:
                if x["turn"] < t <= end and v == d:
                    hit = (t, price, "change")
                    break
        rec = dict(turn=x["turn"].isoformat(), direction=d, origin=None if x["origin"] is None else str(x["origin"]),
                   window_end=end.isoformat(), censored=i + 1 >= len(allt) or nxt > p1, recognised=hit is not None,
                   how=None if hit is None else hit[2])
        if hit is not None and hit[2] == "change":
            rec["delay_market_min"] = mins.between(x["turn"], hit[0])
            rec["delay_days"] = round((hit[0] - x["turn"]).total_seconds() / 86400, 2)
            rec["delay_pips"] = None if x["origin"] is None else float(round(
                (1 if d == "up" else -1) * (hit[1] - x["origin"]) / ppp, 1))
            rec["at"] = hit[0].isoformat()
        per.append(rec)
    if not scored:
        return dict(turns=0, per_turn=[])
    span0, span1 = scored[0]["turn"], p1

    def in_force(t):
        cur = None
        for x in allt:
            if x["turn"] <= t:
                cur = x
            else:
                break
        return cur
    false = early = with_ = to_unres = 0
    for i, (t, v, _) in enumerate(tl.ch):
        if not (span0 <= t < span1) or (exclude and exclude[0] <= t < exclude[1]):
            continue
        if v == "unresolved":
            to_unres += 1
            continue
        f = in_force(t)
        if f is None or f["direction"] == v:
            with_ += 1
            continue
        nxt = next((x for x in allt if x["turn"] > t and x["direction"] == v), None)
        held = tl.ch[i + 1][0] if i + 1 < len(tl.ch) else V.HISTORY_END
        if nxt is not None and held >= nxt["turn"]:
            early += 1
        else:
            false += 1
    pts = sorted({span0, span1} | {t for t, _, _ in tl.ch if span0 < t < span1} |
                 {x["turn"] for x in allt if span0 < x["turn"] < span1} |
                 ({exclude[0], exclude[1]} if exclude else set()))
    w = a = n = 0
    for x0, x1 in zip(pts, pts[1:]):
        if exclude and exclude[0] <= x0 < exclude[1]:
            continue
        f = in_force(x0)
        if f is None:
            continue
        m = mins.between(x0, x1)
        v = tl.at(x0)
        if v == "unresolved":
            n += m
        elif v == f["direction"]:
            w += m
        else:
            a += m
    tot = w + a + n
    fresh = [p for p in per if p["recognised"] and p["how"] == "change"]
    med = lambda k: None if not fresh or any(p.get(k) is None for p in fresh) else float(stx.median(p[k] for p in fresh))  # noqa: E731
    return dict(turns=len(per), recognised=sum(p["recognised"] for p in per), missed=sum(not p["recognised"] for p in per),
                carried_in=sum(p["how"] == "carried_in" for p in per), censored=sum(p["censored"] for p in per),
                median_delay_days=med("delay_days"), median_delay_pips=med("delay_pips"),
                median_delay_market_min=med("delay_market_min"),
                false_changes=false, early_changes=early, with_changes=with_, to_unresolved=to_unres,
                share_with=None if not tot else round(w / tot, 3), share_against=None if not tot else round(a / tot, 3),
                share_unresolved=None if not tot else round(n / tot, 3), per_turn=per)


def dominates(x, y):
    """The pass rule (pre-registration section 6): x over y in one block. No numeric bar."""
    if not x["turns"]:
        return dict(passes=False, reason="no turns")
    if x["median_delay_days"] is None or y["median_delay_days"] is None:
        lower_d = lower_p = x["median_delay_days"] is not None and y["median_delay_days"] is None
    else:
        lower_d = x["median_delay_days"] < y["median_delay_days"]
        lower_p = (x["median_delay_pips"] is not None and y["median_delay_pips"] is not None
                   and x["median_delay_pips"] < y["median_delay_pips"])
    sa = lambda r, k: 1 if r[k] is None else r[k]  # noqa: E731
    parts = dict(misses_not_more=x["missed"] <= y["missed"], delay_days_lower=lower_d, delay_pips_lower=lower_p,
                 false_not_more=x["false_changes"] <= y["false_changes"],
                 against_not_larger=sa(x, "share_against") <= sa(y, "share_against"),
                 unresolved_not_larger=sa(x, "share_unresolved") <= sa(y, "share_unresolved"))
    return dict(passes=all(parts.values()), **parts)


def run_score(zpath, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rep, used = verify(zpath)
    (out / "archive_verification.json").write_text(json.dumps(rep, indent=1, default=str))
    if not rep["ok"]:
        print("VERIFICATION FAILED: not scored", json.dumps(rep["checks"], default=str))
        return 2
    s = A.settings()
    ppp = Decimal(s.market.points_per_pip)
    mins = V.Minutes(s)
    tl, candles, observed = readings(s)
    # daily warm-up: first availability at which BOTH planner readers' observed sequence is not "unknown"
    warm = max(next(t for t, o in observed[("1d", m)] if o != "unknown") for m in ("P-found", "P-alt"))
    dturns = daily_turns(used)
    wturns = weekly_turns(s, candles["1w"])
    blocks = {
        "daily-primary": ("1d", dturns, warm, DAILY_END, DAILY_DEBUG),
        "daily-secondary(debug-exposed)": ("1d", dturns, warm, DAILY_END, None),
        "weekly-primary(not independent)": ("1w", wturns, WEEKLY_PRIMARY_START, WEEKLY_END, None),
        "weekly-secondary(not independent, debug-exposed)": ("1w", wturns, WEEKLY_SECONDARY_START, WEEKLY_END, None),
    }
    res = {"prereg_sha256": sha((HERE / "PREREGISTRATION_HTF_VALIDATION_V2.md").read_bytes()),
           "scorer_sha256": sha(Path(__file__).read_bytes()), "daily_warm_up_end": warm.isoformat(),
           "archive": rep["archive_sha256"], "blocks": {}}
    readers = ("P-found", "P-alt", "C1")
    for name, (tf, turns, p0, p1, exc) in blocks.items():
        b = {m: score(tl[(tf, m)], turns, p0, p1, mins, ppp, exc) for m in readers}
        b["pairwise"] = {f"{x} over {y}": dominates(b[x], b[y]) for x in readers for y in readers if x != y}
        b["evidence_promotions"] = {p["turn"]: promotions(s, candles[tf], tf, u(p["turn"]), p["direction"])
                                    for p in b["P-found"]["per_turn"]}
        res["blocks"][name] = b
    res["validated_readers_primary"] = [x for x in readers if all(
        res["blocks"][blk]["pairwise"][f"{x} over {y}"]["passes"] for blk in ("daily-primary",)
        for y in readers if y != x)]
    res["weekly_dominant_primary_not_independent"] = [x for x in readers if all(
        res["blocks"]["weekly-primary(not independent)"]["pairwise"][f"{x} over {y}"]["passes"] for y in readers if y != x)]
    (out / "htf_prereg_v2_results.json").write_text(json.dumps(res, indent=1, default=str))
    for name, b in res["blocks"].items():
        print(name)
        for m in readers:
            x = b[m]
            print(f"  {m}: turns {x['turns']} rec {x.get('recognised')} miss {x.get('missed')} carried "
                  f"{x.get('carried_in')} censored {x.get('censored')} delay {x.get('median_delay_days')} d / "
                  f"{x.get('median_delay_pips')} p false {x.get('false_changes')} with/against/unres "
                  f"{x.get('share_with')}/{x.get('share_against')}/{x.get('share_unresolved')}")
        for k, v in b["pairwise"].items():
            print("   ", k, v["passes"])
    print("daily validated (dominates both others, primary):", res["validated_readers_primary"])
    print("weekly dominant (primary, NOT independent):", res["weekly_dominant_primary_not_independent"])
    return 0


def selfcheck(out):
    """Reader code only: P-found must reproduce the stored v1 shared timelines exactly; P-alt and C1 must run.
    Prints change counts only. No reference is built and no measure is computed."""
    s = A.settings()
    tl, candles, _ = readings(s)
    stored = json.loads((HERE / "out/htf_validation/htf_validation.json").read_text())
    ok = {}
    for tf in ("1w", "1d"):
        got = [(t.isoformat(), v, str(p)) for t, v, p in tl[(tf, "P-found")].ch]
        ok[tf] = got == [tuple(x) for x in stored["scales"][tf]["timelines"]["S"]]
        c1ok = [(t.isoformat(), v, str(p)) for t, v, p in tl[(tf, "C1")].ch] == \
            [tuple(x) for x in stored["scales"][tf]["timelines"]["C1"]]
        ok[tf + "_c1"] = c1ok
        ok[tf + "_alt_changes"] = len(tl[(tf, "P-alt")].ch)
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "selfcheck.json").write_text(json.dumps(ok, indent=1))
    print(ok)
    return 0 if all(v for k, v in ok.items() if isinstance(v, bool)) else 1


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "verify":
        r, _ = verify(sys.argv[2])
        Path(sys.argv[3]).mkdir(parents=True, exist_ok=True)
        (Path(sys.argv[3]) / "archive_verification.json").write_text(json.dumps(r, indent=1, default=str))
        print(json.dumps({k: r[k] for k in ("ok", "checks", "skipped_never_opened")}, default=str, indent=1))
        sys.exit(0 if r["ok"] else 2)
    if cmd == "score":
        sys.exit(run_score(sys.argv[2], sys.argv[3]))
    if cmd == "selfcheck":
        sys.exit(selfcheck(sys.argv[2]))
