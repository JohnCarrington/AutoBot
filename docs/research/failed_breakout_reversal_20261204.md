# Research 7: failed breakout reversal (GBPUSD, 2024 – 3 December 2026, baseline 6e50e66)

Status: research only, 4 December 2026. Nothing was implemented, deployed or changed in production. Replays ran under the
established safeguards (sandboxed code copy, guard, `systemd-run` CPUQuota 50% / MemoryMax 1500M, `nice 19`, watchdog).

## Summary

1. **How often breakouts fail:** about 58% of 5-minute closes through a structural level fail. That rate is
   indistinguishable from levels drawn at random prices (SHAM 58.5%, z = −0.5), in every year and both directions.
   Breakouts of structural levels do not fail more often than breaks of any other price.
2. **What separates genuine from failed breakouts:** only momentum. That means how far the close goes beyond the level,
   the candle body, the move in the hour before, the session, and how far price has already travelled. These separate
   equally well at the random SHAM prices. Nothing about the level itself (touches, first break versus re-break, level
   type, analyser trend) adds anything.
3. **Reclaim entries:** reclaiming the broken level is not a reliable reversal entry. All 12 entry/stop/exit variants
   lose at structural levels, and they lose just as much at SHAM levels. The one exception is the previous day's
   high/low (PDHL), which is positive in most variants. That is a weak lead, not a finding: it is one family picked after
   the fact, out of 84 rows tested.
4. **Excursions after a failed breakout:** the adverse median (19.0) is about the same as the favourable median (17.7).
   Price trades beyond the failed breakout's furthest point again 56% of the time. All of this is identical to SHAM.
5. **Do existing strategies already capture these?** 90% of structural reclaim trades coincide with an allowed idea from
   an existing reversal-type strategy, and 92% of the confirmed (E2) ones do. Session sweep ideas fall at failed
   structural breakouts 61% of the time.
6. **Does a distinct failed-breakout strategy add profitable trades?** No. Only 15 of 2,411 reclaim trades have no
   existing idea, and they lose: 1 winner, 14 losers, −205.3 pips. For PDHL, 0–1 trades are additional.
7. **Do failed breakouts cause the losses in the breakout strategies?** Yes, as attribution: 88% of the breakout
   strategy's losing pips and 95% of the Asian range breakout's come from breakouts that later failed. But this cannot
   be told apart at entry beyond the momentum features above. Exiting at the reclaim recovers almost nothing (+84 and
   +26 pips over about 3 years), because the 6- and 12-pip stops are hit before the reclaim close.

**Recommendation: build no failed-breakout strategy, and keep the existing functionality as it is.** Record PDHL
reclaims as a weak lead only.

## 1. Previous research and existing functionality (recovered first)

The full summary with sources is in `PRIOR.md`. In brief:

- **Earlier tests with no edge:**
  - rejections at daily levels: 2,043 cases, 40% continued and 47% reversed;
  - breakout confirmations (two closes, pip margins, retests) were worse;
  - "false breakout of the previous day" days showed no edge;
  - the STP wick-sweep rule was rejected by the owner on 19 November;
  - planner FAILED_BREAKOUT: edge +0.8, observe-only;
  - continuation re-entry after a reclaimed level was closed on 3 December.
- **Existing strategies that trade failed breaks:**

  | Strategy | Rules |
  |---|---|
  | Session sweep | Asian or London high/low; a 3-pip sweep, then a close back inside; confirmation within 3 candles; stop at the furthest point +1, minimum 12; trail 12/3 |
  | Level reversal | R2/S2 and round 00s; stop at the furthest point +6; TP 20 |
  | Bollinger bounce (hourly and 5m), New York open reversal, range trade | Their usual rules |

- **Breakout strategies:**
  - Breakout: stop 6, TP 50, emerging ladder.
  - Asian range breakout: stop 12, trail 12/3, 20:30 close.
- **Not found anywhere before this study:** any measure of how often breakouts fail, and any attribution of breakout
  losses to failures.

## 2. Method

### Levels

All levels are treated as zones, using the bot's own settings: zone 3 pips, merge 5 pips, clearly moved away 20 pips.

| Family | Levels | Known from |
|---|---|---|
| TURN | Hourly turning levels as the bot defines them: 3 candles each side, a 20-pip move within 6 candles | Confirmation; kept 2 weeks |
| PDHL | Previous day's high/low | — |
| ASIA | Asian session high/low (00–07 UK) | 07:00 |
| LON | London session high/low (07–12 UK) | 12:00 |
| R2S2 and RN00 | R2/S2 and round 00s, as reference levels | — |
| SHAM (control) | Every structural level shifted ±15–35 pips | — |

Levels within 5 pips of each other are merged in time order.

### Breakouts and outcomes

- **Breakout:** a 5-minute close more than 3 pips beyond a level that had been armed by a close on its inner side.
- **Probe:** a wick beyond the level without a close beyond. Probes are counted separately and are not breakouts.
- **Outcome**, judged within 24 hours, using hindsight only to label the event:
  - FAILED: a close back through the whole zone (more than 3 pips on the inner side) before price reached 20 pips beyond
    the level;
  - SUSTAINED: 20 pips beyond reached first;
  - UNRESOLVED: neither within 24 hours.
- A temporary return inside the zone does not count as a failure. Overshoots up to 20 pips and retests are allowed for.

### Reclaim trades (Q3)

All inputs are known at entry.

| Element | Variants |
|---|---|
| Entry | E1: the next open after the reclaim close. E2: only after a session-sweep-style confirmation within 3 candles. |
| Stop | SS: furthest point +1, minimum 12. LR: furthest point +6. |
| Exit | TP 20, the trail (12 behind 3 candles), or end of day. |
| Execution | 06:00–20:25 UK; close at 20:30; bid/ask candles. |

### Coverage (Q5/Q6)

- The ideas of every 6e50e66 strategy come from the historical replay (`strategies.replay`, production `.env`
  switches, read only):
  - 147 weeks, 2 January 2024 – 13 November 2026;
  - plus the live-store snapshot for 15 November – 4 December.
- A reclaim trade counts as **captured** when an existing reversal-type idea, allowed by its own checks, falls in the same
  direction between the breakout and 65 minutes after the reclaim.
- The replay store has no candles from 28 February to 22 March 2026. The trades in that gap are left out of Q5/Q6.

### Breakout attribution (Q7)

- Breakout and Asian range breakout ideas, allowed by their own checks: the first idea per breakout candle, or per day.
- They are simulated with production stops and exits.
- Each is classified FAILED or SUSTAINED against the edge it broke (the analyser base high/low, or the Asian high/low)
  by the rule above.

### Limits

- **Historical replay:**
  - STP zones are not available for history, so STP authorisation is off;
  - the cross-strategy admission gates (opposite position, one trade at a time, priority) are not applied;
  - the level-rejection exit is not simulated.
- **Read the totals as relative, not as forecasts.** Per the standing rule, the live demo is the judge.

## 3. Q1: how often breakouts of structural levels fail

| Level family | Breakouts | Failed / decided | Failed % | Up failed | Down failed | Wick-only probes |
|---|---:|---:|---:|---:|---:|---:|
| Turning levels | 3,425 | 1,945 / 3,389 | 57.4% | 56.7% | 58.0% | 2,869 |
| Previous day high/low | 389 | 243 / 389 | 62.5% | 64.8% | 58.3% | 639 |
| Asian high/low | 823 | 472 / 818 | 57.7% | 59.0% | 56.3% | 911 |
| London high/low | 476 | 283 / 471 | 60.1% | 58.8% | 61.4% | 580 |
| R2/S2 | 308 | 163 / 305 | 53.4% | 54.7% | 51.9% | 280 |
| Round 00 | 1,408 | 811 / 1,399 | 58.0% | 58.3% | 57.6% | 1,014 |
| **All structural** | **5,113** | **2,943 / 5,067** | **58.1%** | | | |
| SHAM control | 6,680 | 3,859 / 6,594 | 58.5% (z = −0.5) | 59.0% | 58.0% | 4,717 |

**By year:**

| Year | Structural failed | SHAM failed |
|---|---:|---:|
| 2024 | 57.9% | 57.8% |
| 2025 | 57.5% | 57.0% |
| 2026 | 59.1% | 61.2% |

**How failed breakouts behave:**
- They reclaim the level a median 45 minutes after the break (IQR 20–95), and 63% do so within an hour.
- Before failing, they go a median 9.3 pips beyond the level (IQR 6.5–13.1).
- Merged levels (several within 5 pips) fail 53.6% of the time; single levels fail 62.6%.
- For scale, a driftless random walk starting 3–6 pips beyond a level reaches L−3 before L+20 about 60–70% of the time.
  The observed failure rate is what that geometry produces.

## 4. Q2: what separates genuine from failed breakouts

The figures are the failure share, structural levels against the SHAM control. Each predictor works the same at random
prices, so these describe momentum, not the level.

**Known at the breakout close:**

| Feature | Structural | SHAM |
|---|---:|---:|
| Close beyond the level: 3–4 pips | 67.5% | 67.7% |
| Close beyond the level: 4–6 pips | 63.0% | 62.7% |
| Close beyond the level: 6–10 pips | 49.8% | 50.0% |
| Close beyond the level: 10+ pips | 18.0% | 21.3% |
| Breakout body under 2 pips | 66.9% | 66.3% |
| Breakout body 8+ pips | 43.7% | 43.0% |
| Move in the previous hour 5–10 pips | 65.2% | 64.1% |
| Move in the previous hour 20+ pips | 46.3% | 46.9% |
| Session: Asian (before 07:00) | 63.5% | 62.5% |
| Session: New York (12–17) | 52.8% | 54.4% |
| Session: late (17:00 on) | 66.0% | 65.7% |
| Analyser in consolidation | 63.3% | 62.2% |
| Analyser trending with the break | 57.9% | 58.2% |
| Earlier touches: 1 | 58.0% | 56.5% |
| Earlier touches: 3+ | 58.2% | 60.4% |
| First break of the level | 57.7% | 56.9% |
| Re-break after a failure | 58.5% | 60.3% |
| Previous day's range | 56–59% | 57–60% |

**Known later:**

| Feature | Structural | SHAM |
|---|---:|---:|
| Hourly close beyond the zone | 53.1% | 52.2% |
| Hourly close back inside | 65.3% | 64.6% |
| Already 10 pips beyond without failing | 37.8% | 38.7% |
| Already 15 pips beyond without failing | 19.0% | 18.6% |

- The only usable separators are a strong breakout (large close beyond, large body, fast approach) and New York hours.
- Earlier research already found that confirmation margins and two-close rules make the breakout strategy worse
  (`PRIOR.md`).
- No feature that is specific to the level helps.

## 5. Q3: is reclaiming the broken level a reliable reversal entry?

### Structural levels (turning, PDHL, Asian, London)

**Main variants:**

| Variant | Trades | W / L | WR | Net pips | PF | Max DD | Median risk |
|---|---:|---:|---:|---:|---:|---:|---:|
| E1 SS TP20 | 2,411 | 1,025 / 1,383 | 42.5% | −2,772.3 | 0.86 | 3,049.8 | 16.5 |
| E1 SS TRAIL | 2,411 | 1,214 / 1,191 | 50.4% | −1,884.5 | 0.89 | 2,037.7 | 16.5 |
| E1 LR TRAIL | 2,411 | 1,335 / 1,069 | 55.4% | −1,674.0 | 0.91 | 2,065.4 | 21.5 |
| E2 SS TRAIL | 1,285 | 707 / 576 | 55.0% | −1,000.6 | 0.89 | 1,238.0 | 20.2 |
| E2 LR TRAIL | 1,285 | 757 / 526 | 58.9% | −803.2 | 0.92 | 1,153.1 | 25.2 |

**By year:**

| Variant | 2024 | 2025 | 2026 |
|---|---:|---:|---:|
| E1 SS TP20 | −500.4 | −1,247.1 | −1,024.8 |
| E1 SS TRAIL | −916.6 | +29.0 | −996.9 |
| E1 LR TRAIL | −496.3 | −94.1 | −1,083.6 |
| E2 SS TRAIL | −391.4 | −73.9 | −535.3 |
| E2 LR TRAIL | −146.5 | −27.9 | −628.8 |

**By direction:**

| Variant | BUY | SELL |
|---|---:|---:|
| E1 SS TP20 | −1,578.7 | −1,193.6 |
| E1 SS TRAIL | −1,164.4 | −720.1 |
| E1 LR TRAIL | −1,190.5 | −483.5 |
| E2 SS TRAIL | −451.7 | −548.9 |
| E2 LR TRAIL | −294.5 | −508.7 |

All 12 variants lose. The full table, including the end-of-day and TP20 exits, is in `fb_trades_output.txt`.

### Comparison with SHAM and the reference levels

| Variant | SHAM net (PF) | Reference levels net, R2/S2 and round 00s (PF) |
|---|---|---|
| E1 SS TP20 | −3,758.5 (0.86) | −261.4 (0.96) |
| E1 LR TRAIL | −1,649.9 (0.93) | −711.4 (0.87) |
| E2 LR TRAIL | −1,238.9 (0.90) | −354.9 (0.89) |

Reclaim trades at structural levels are no better than reclaim trades at random prices.

### By level family, E1 SS

| Family | TP20 net (PF) | TRAIL net (PF) |
|---|---|---|
| Turning | −2,270.8 (0.83) | −1,524.4 (0.87) |
| **PDHL** | **+207.9 (1.19)** | **+190.2 (1.20)** |
| Asian | −639.3 (0.84) | −404.1 (0.88) |
| London | −70.1 (0.96) | −146.2 (0.91) |
| R2/S2 | −262.9 (0.77) | −259.2 (0.74) |
| Round 00 | +1.5 (1.00) | −212.0 (0.95) |

### The PDHL lead

PDHL is tested against 10,000 random SHAM draws matched on BUY/SELL. The last column is the share of draws that do as
well as PDHL.

| Variant | Trades | Net | Draws ≥ PDHL |
|---|---:|---:|---:|
| E1 SS TP20 | 148 | +207.9 | 2.8% |
| E1 LR TP20 | 148 | +278.3 | 1.7% |
| E2 LR TRAIL | 84 | +350.1, PF 1.77 | 0.9% |
| E1 SS EOD | 148 | −153.1 | 54% |
| E1 LR EOD | 148 | −160.3 | 53% |

- E2 LR TRAIL is positive in every year and in both directions.
- Only 17 of 84 rows (family × entry × stop × exit) are positive, and they are mostly PDHL.
- PDHL is one family picked after the fact, and its end-of-day variants lose. It is a weak lead, not evidence.

## 6. Q4: excursions after a failed breakout (from the E1 entry, to 20:30)

| Group | n | To the furthest point at entry (median) | Adverse median (IQR) | Favourable median (IQR) | Beyond the furthest point again | Favourable ≥ 20 within 4 h |
|---|---:|---:|---|---|---:|---:|
| All structural | 2,411 | 15.5 | 19.0 (8.8–36.8) | 17.7 (7.0–37.3) | 56% | 46% |
| BUYs (failed breakdowns) | 1,209 | 16.6 | 19.7 | 17.3 | 55% | 45% |
| SELLs (failed breakouts up) | 1,202 | 14.3 | 18.3 | 18.3 | 57% | 47% |
| SHAM | 3,036 | 15.5 | 19.4 | 17.1 | 56% | 45% |

- After a reclaim, price moves about as far against the reversal as for it.
- In more than half the cases it trades beyond the failed breakout's extreme again, so a stop at the furthest point is
  usually hit.

## 7. Q5/Q6: already captured by existing strategies, or additional?

"Captured" means an allowed existing reversal-type idea, in the same direction, between the breakout and 65 minutes after
the reclaim. The max DD for each set is in `fb_cover_output.txt`.

### Structural levels, E1 SS TP20 (2,411 trades)

| Group | Trades | W / L | WR | Net | PF |
|---|---:|---:|---:|---:|---:|
| Captured by an allowed existing idea | 2,162 (90%) | 945 / 1,214 | 43.7% | −1,773.4 | 0.90 |
| Only blocked existing ideas | 234 | 79 / 155 | 33.8% | −793.6 | 0.62 |
| **Additional (no existing idea)** | **15** | **1 / 14** | **6.7%** | **−205.3** | **0.03** |

### Other variants, structural levels

| Variant | Captured | Additional |
|---|---|---|
| E1 SS TRAIL | 2,162 trades, −920.7 | 15 trades, −187.1 |
| E1 LR TRAIL | 2,162 trades, −530.0 | 15 trades, −243.8 |
| E2 LR TRAIL | 1,183 trades (92%), −351.8 | 1 trade, −19.8 |

### PDHL

| Variant | Captured | Additional |
|---|---|---|
| E2 LR TRAIL | 75 trades, +376.1, PF 1.98 | 0 trades |
| E1 SS TP20 | 129 trades, +199.8 | 1 trade, −20.9 |

PDHL's gains come at the same times as existing ideas. Its trades with only blocked ideas lose (E2 LR TRAIL: 9 trades,
−26.0).

### SHAM control, E1 SS TP20

- Captured 70%.
- 38 additional trades, −338.4.

### Which strategies capture the trades

A trade can be captured by more than one strategy.

| Strategy | Reclaim trades captured |
|---|---:|
| Bollinger bounce 5m | 1,379 |
| Session sweep | 1,342 |
| Bollinger bounce | 742 |
| Level reversal | 651 |
| New York open reversal | 139 |
| Range trade | 36 |

### Allowed existing ideas that fall at a failed structural breakout

These are deduplicated to one idea per strategy and direction per hour.

| Strategy | Ideas | At a failed breakout | Share |
|---|---:|---:|---:|
| Session sweep | 1,914 | 1,167 | 61% |
| Bollinger bounce | 1,537 | 669 | 44% |
| New York open reversal | 276 | 113 | 41% |
| Bollinger bounce 5m | 4,096 | 1,551 | 38% |
| Level reversal | 3,541 | 775 | 22% |
| Range trade | 328 | 40 | 12% |

### Live and replay trades

- **Live bot, 9 November – 3 December (older code):** reversal-type trades at failed structural breakouts: 23 trades,
  13 winners / 9 losers, +80.4, PF 2.57, max DD 16.4. Other reversal-type trades: 61 trades, −214.0.
- **6e50e66 replay, 23 November – 2 December:** reversal-type trades at failed breakouts: 8 trades, +14.8. Others: 16
  trades, +90.2.

So the existing reversal strategies already trade failed breakouts, and live they make money doing it. A separate
strategy would mostly duplicate their entries. The few setups they miss lose.

## 8. Q7: do failed breakouts cause the losses in the breakout strategies?

These are historical ideas allowed by their own checks, simulated with production exits. The cross-strategy gates and
STP are not applied (see Limits).

| Strategy | Trades | W / L | WR | Net | PF | Max DD | 2024 | 2025 | 2026 | BUY | SELL |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Breakout | 1,183 | 280 / 903 | 23.7% | −1,526.6 | 0.71 | 1,573.6 | −317.6 | −577.5 | −631.5 | −454.2 | −1,072.4 |
| – sustained | 276 | 174 / 102 | 63.0% | +2,525.2 | 5.13 | | | | | | |
| – failed | 886 | 99 / 787 | 11.2% | −4,048.0 | 0.14 | | | | | | |
| – unresolved | 21 | 7 / 14 | | −3.8 | | | | | | | |
| Asian range breakout | 447 | 204 / 243 | 45.6% | −570.6 | 0.80 | 668.4 | −218.7 | −32.4 | −319.5 | −303.3 | −267.3 |
| – sustained | 119 | 104 / 15 | 87.4% | +1,216.2 | 9.49 | | | | | | |
| – failed | 328 | 100 / 228 | 30.5% | −1,786.8 | 0.34 | | | | | | |

**Share of losses from failed breakouts:**
- Breakout: 75% of breakouts failed, giving 88% of losing pips (−4,706.0 of −5,351.9) and 787 of 903 losing trades.
- Asian range breakout: 73% failed, giving 95% of losing pips (−2,727.6 of −2,870.9) and 228 of 243 losing trades.

**Exiting at the reclaim** (a rule known at the time):

| Strategy | Exit at the reclaim | Actual | Difference |
|---|---:|---:|---:|
| Breakout | −1,442.1 | −1,526.6 | +84.5 |
| Asian range breakout | −544.7 | −570.6 | +25.9 |

The stops (6 pips and 12 pips) are normally hit before a close back through the zone.

### What this attribution means

- Failed breakouts do account for almost all the breakout strategies' losses. That is close to true by definition: a
  breakout trade loses when the break does not hold.
- The useful question is whether failure can be seen in advance. The answer is the same as Q2: only momentum separates
  them, it does so equally at random levels, and earlier confirmation tests (margins, two closes, retests) were worse.
- The breakout failure rates here (75% and 73%) are well above the 58% for structural levels. The analyser's breakout
  candle is often a small break of a narrow base. This matches the earlier finding that 1–2 pip pokes count as breakouts.
  It is recorded here as an observation; no change is proposed.
- **Live:** breakout-type trades at failed structural breakouts: 5 trades, −31.0. Others: 17 trades, +68.6. The 6e50e66
  replay: 3 trades −7.0 against 5 trades +73.5. The samples are small.

## 9. Recommendation

1. **Do not build a failed-breakout reversal strategy:**
   - the reclaim entry has no edge at structural levels beyond random prices;
   - 90% of its trades are already covered by session sweep, the Bollinger bounces, level reversal and New York open
     reversal;
   - the trades they miss lose.
2. **Keep the existing functionality unchanged.** The reversal strategies already earn at failed breakouts live (+80.4
   on 23 trades).
3. **Do not add a failed-breakout filter or early exit to the breakout strategies.** Failure is not visible at entry
   beyond momentum, and exiting at the reclaim recovers almost nothing.
4. **Record the PDHL reclaim as a weak lead only.** Its gains coincide with existing ideas. If the owner ever wants it
   examined, the right test is the live demo or a pre-registered out-of-sample period, not more fitting on this history.

## Files

All files are in `research/failed_breakout_20261204/`:

| File | Contents |
|---|---|
| `PRIOR.md` | Previous research recovered |
| `ideas_hist.py`, `run_ideas.sh` | Historical ideas replay |
| `fb_events.py` | Levels and breakout events |
| `fb_analyse.py` → `fb_analyse_output.txt` | Q1/Q2 |
| `fb_trades.py` → `fb_trades_output.txt` | Q3/Q4 |
| `fb_checks.py` → `fb_checks_output.txt` | PDHL bootstrap |
| `fb_cover.py` → `fb_cover_output.txt` | Q5–Q7, live and replay |

The large JSON files (events, trades, ideas) are not committed. They are regenerated by the scripts.
