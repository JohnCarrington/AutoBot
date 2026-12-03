"""Part A2/A3: sensitivity of the exit first-passage; opposite entries; reversal entries after a strong move; re-entry after a failed reversal."""
import json, collections
from datetime import timedelta
from common import *
from live_pattern import first_passage, exit_kind, stp_auth, near_level, window, c5, T, bot, trades

H = timedelta(hours=1)
print("== Sensitivity: profitable (best>=10) bot exits by trail/lock/ladder/level close")
prof = [a for a in bot if (a["best_pips"] or 0) >= 10 and exit_kind(a) in ("trail stop", "profit lock", "level close", "ladder stop")]
for hrs, cont, rev in [(1, 5, 15), (2, 5, 15), (4, 5, 15), (4, 10, 10), (4, 10, 20), (2, 10, 10)]:
    cnt = collections.Counter()
    for a in prof:
        d = 1 if a["direction"] == "buy" else -1
        best_px = a["entry_price"] + d * a["best_pips"]
        cnt[first_passage(d, best_px, a["close_price"], window(a["t_close"], a["t_close"] + hrs * H), cont, rev)[0]] += 1
    print(f"  within {hrs}h, continue = {cont} beyond best, reverse = {rev} beyond exit: {dict(cnt)}  (n={len(prof)})")
print("  exits counted:", collections.Counter(exit_kind(a) for a in prof))
print("  pips banked by these exits:", round(sum(a["pips"] for a in prof), 1), " best pips reached:", round(sum(a["best_pips"] for a in prof), 1))

# Opposite entries: B opens against a bot/owner trade A that is open (or closed <= 60 min before)
print("\n== Opposite entries (B against A open or closed within 60 min before B)")
rows = []
for b in trades:
    if b["owner"]: continue
    As = [a for a in trades if a is not b and a["direction"] != b["direction"] and a["t_open"] < b["t_open"] <= a["t_close"] + H]
    if not As: continue
    a = max(As, key=lambda a: a["t_open"])
    d = 1 if a["direction"] == "buy" else -1
    a_best_px = a["entry_price"] + d * (a["best_pips"] or 0)
    post = window(b["t_close"], b["t_close"] + 4 * H)
    a_dir_after = max((d * (x[1] if d > 0 else x[2]) for _, x in post), default=None)
    cont = None if a_dir_after is None else round(a_dir_after * d * d - d * b["close_price"], 1) if False else (None if a_dir_after is None else round(d * (a_dir_after * d) - d * b["close_price"], 1))
    reentry = [x for x in trades if x["direction"] == a["direction"] and b["t_close"] < x["t_open"] <= b["t_close"] + 4 * H]
    rows.append(dict(b=b, a=a, while_open=b["t_open"] <= a["t_close"], a_win=a["pips"] > 0, cont_after_b=cont, reentry=reentry,
                     b_near_a_best=abs(b["entry_price"] - a_best_px) <= 10))
for r in rows:
    b, a = r["b"], r["a"]
    print(f" {str(b['t_open'])[:16]} {b['strategy']:<20} {b['direction']:<4} {b['pips']:>6} {'STP' if stp_auth(b) else '   '} state={b.get('market_state','')[:22]:<22} vs A {a['strategy']} {a['direction']} {a['pips']:>6}{' OWNER-closed' if a['owner'] else ''} {'A open' if r['while_open'] else 'A closed'}{' near A best' if r['b_near_a_best'] else ''} | A-dir move after B closed (4h) {r['cont_after_b']} | re-entries in A dir: {[(x['strategy'], x['pips']) for x in r['reentry']]}")
n = len(rows); w = sum(r["b"]["pips"] > 0 for r in rows)
print(f" n={n} winners {w} net {round(sum(r['b']['pips'] for r in rows),1)}; STP-authorised {sum(stp_auth(r['b']) for r in rows)} net {round(sum(r['b']['pips'] for r in rows if stp_auth(r['b'])),1)}")
sub = [r for r in rows if r["a_win"] or (r["a"]["best_pips"] or 0) >= 10]
print(f" against a profitable A (A won or A best>=10): n={len(sub)} winners {sum(r['b']['pips']>0 for r in sub)} net {round(sum(r['b']['pips'] for r in sub),1)}")
json.dump([dict(b=r["b"]["reference"], a=r["a"]["reference"], b_pips=r["b"]["pips"], cont=r["cont_after_b"]) for r in rows], open("opposite.json", "w"), indent=1)

print("\n== Today's shape: B opposite a profitable A (A won or best>=10), B LOST; what price did next in A's direction; did the bot re-enter")
ep = [r for r in sub if r["b"]["pips"] < 0]
tot_cont = []; reent = 0; reent_pips = 0
for r in ep:
    b, a = r["b"], r["a"]
    d = 1 if a["direction"] == "buy" else -1
    a_best_px = a["entry_price"] + d * (a["best_pips"] or 0)
    lv = near_level(a_best_px, b["t_open"])
    tot_cont.append(r["cont_after_b"] or 0)
    if r["reentry"]: reent += 1; reent_pips += sum(x["pips"] for x in r["reentry"] if not x["owner"])
    print(f" {str(b['t_open'])[:16]} B {b['strategy']} {b['direction']} {b['pips']}{' STP' if stp_auth(b) else ''} | A {a['strategy']} {a['pips']} (best {a['best_pips']}){' OWNER' if a['owner'] else ''} | A turned at {lv and lv[0]} | A-dir move after B stop 4h {r['cont_after_b']} | re-entry {[(x['strategy'], x['pips']) for x in r['reentry']]}")
print(f" n={len(ep)} B net {round(sum(r['b']['pips'] for r in ep),1)}; A-direction move after B's stop: median {sorted(tot_cont)[len(tot_cont)//2]}, >=10 pips in {sum(c>=10 for c in tot_cont)}; episodes with an A-direction re-entry within 4h: {reent} (bot re-entry pips {round(reent_pips,1)})")
