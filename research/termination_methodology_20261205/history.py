"""METHOD.md v1 over every primary-degree move, Jan 2024 - 4 Dec 2026, rules unchanged. Read-only; no P&L.
Decision points: when the move is first identified (its origin swing is confirmed) and each time a new impulse is
confirmed. Writes history_decisions.csv and prints the summary."""
import csv, os, statistics as st, sys
from tm import *
M = Market()
SW1, SW2, SW025 = zigzag(M, 1.0), zigzag(M, 2.0), zigzag(M, 0.25)
rows = []
for m in range(len(SW1) - 1):
    A, B = SW1[m], SW1[m + 1]
    o, kind, conf = A; end_i = B[0]
    d = "down" if kind == "H" else "up"; s = -1 if d == "down" else 1
    if M.ADR(o) is None or conf > end_i: continue
    endpx = M.L[end_i] if d == "down" else M.H[end_i]
    Wfull = waves(M, o, end_i, d, M.ADR(end_i))
    dec = [conf] + [i for i in Wfull["new_impulse_at"] if i >= conf]
    for t in sorted(set(dec)):
        a = M.ADR(t)
        if a is None or M.AWR(t) is None: continue
        W = waves(M, o, t, d, a)
        ext = W["cur"][3]
        P = projections(W, d) + range_projections(M, t, d)
        am = active_move(M, SW2, t)
        if am and am[1] == d:
            P += projections(waves(M, am[0], t, d, a), d, "_htf")
        Z = zone(P, d, ext, a)
        ex = exhaustion(M, W, d, t, o)
        remain = (ext - endpx) * (-s) / a if d == "up" else (ext - endpx) / a
        remain = abs(endpx - ext) / a
        r = dict(move=m, t=M.T[t].isoformat(), year=M.T[t].year, dir=d, wave=W["wave"], state=W["state"],
                 move_adr=round(ex["move_adr"], 3), remain_adr=round(remain, 3), adr=round(a, 1),
                 day_adr=round(ex["day_range_adr"], 3), week_awr=round(ex["week_range_awr"], 3),
                 last_slower=ex.get("last_slower"), rsi_div=ex.get("rsi_divergence"), macd_div=ex.get("macd_divergence"),
                 atr_contr=ex.get("atr_contracting"), disp1h=ex["disp_ema50_1h_atr"], dispd=ex["disp_ema20_d_adr"],
                 bb_out=ex["bb_closes_outside_this_impulse"],
                 td1h_setup=ex["td_1h"]["setup"], td1h_seq=ex["td_1h"]["seq_countdown"], td1h_combo=ex["td_1h"]["combo_countdown"],
                 td4h_setup=ex["td_4h"]["setup"], td4h_seq=ex["td_4h"]["seq_countdown"], td4h_combo=ex["td_4h"]["combo_countdown"])
        if Z:
            err = (endpx - Z["price"]) * s / a          # + = move went further than projected
            r.update(zone=round(Z["price"], 1), zone_dist_adr=round(abs(Z["price"] - ext) / a, 3), n_fam=Z["n_families"],
                     sources="+".join(Z["sources"]), independent=Z["independent"], err_adr=round(err, 3),
                     hit=abs(endpx - Z["price"]) <= 0.1 * a)
            c = confirmation(M, Z, d, t, min(M.N, end_i + 288), SW025)
            r.update(touched=c["touch"] is not None,
                     invalidated=c.get("invalidation") is not None and c["invalidation"] <= end_i + 1)
        rows.append(r)
    if m % 50 == 0: print(f"move {m}/{len(SW1)}", file=sys.stderr)
keys = sorted({k for r in rows for k in r})
with open(os.environ.get("TM_OUT", "history_decisions.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(rows)
print(f"{len(SW1)-1} primary moves, {len(rows)} decisions, {sum(1 for r in rows if 'zone' in r)} with a zone")
