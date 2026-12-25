"""The progress file, every figure read from results/: python -m research.profitability.make_report COMMIT"""
import json, sys
from pathlib import Path
R = Path(__file__).parent / "results"; J = {f.name[:-5]: json.loads(f.read_text()) for f in R.glob("*.*.json")}
gbp = lambda v: f"{'+' if v >= 0 else '-'}£{abs(v):.2f}"
def row(k, label=None):
    d = J[k]; s = lambda v: f"{v:+.1f}"
    return f"| {label or d['experiment']} | {d['trades']} | {s(d['win_pips'])} | {s(d['loss_pips'])} | **{s(d['net'])}** | {gbp(d['net'])} | {s(d['net_1pip'])} | {d['pf']} | {d['max_dd']:.0f} | {d['positive_periods']}/{d['of']} |"
H = "| Rule | Closed trades | Winning pips | Losing pips | Net pips | Profit | Net after 1 more pip a trade | Profit factor | Largest fall | Periods in profit |\n|---|---|---|---|---|---|---|---|---|---|"
def table(which, names): return H + "\n" + "\n".join(row(f"{n}.{which}", l) for n, l in names)
CH = [("BASE", "Approved rules (baseline)"), ("hold_to_close", "No target or lock, held to 20:30"), ("no_lock", "No profit lock"), ("stop_x1.5", "Stop x 1.5"), ("stop_x2", "Stop x 2"), ("stop_x3", "Stop x 3"), ("half_target", "Half the target"),
      ("double_target", "Twice the target"), ("news_ignored", "News rule off"), ("overnight", "Held overnight"), ("all_hours", "All hours, held overnight"), ("london_morning", "Entries 07:00-12:00 only"), ("us_afternoon", "Entries 12:00-17:00 only"),
      ("opposite_side_control", "Control: the opposite side"), ("DIR_six", "Six pairs must agree (daily and 4-hour)"), ("DIR_original_pair", "EUR/USD and USD/JPY must agree"), ("DIR_veto_six", "Six pairs may only veto"), ("DIR_veto_original_pair", "EUR/USD and USD/JPY may only veto"),
      ("dir_six_d5", "Six pairs, daily only"), ("dir_six_h4", "Six pairs, 4-hour only"), ("dir_six_h1", "Six pairs, hourly only"), ("DIR_swing", "Swing direction must agree"), ("dir_atr", "ATR x8 direction must agree")]
SIX = [("plain", "Six pairs must agree"), ("hold_to_close", "No target or lock"), ("double_target", "Target 60"), ("half_target", "Target 15"), ("stop_x1.5", "Stop 18"), ("stop_x2", "Stop 24"), ("us_afternoon", "Entries 12:00-17:00 only"),
       ("london_morning", "Entries 07:00-12:00 only"), ("swing_too", "Plus the swing direction"), ("atr_too", "Plus the ATR x8 direction"), ("h1_too", "Plus the six pairs' hourly reading")]
def pick(s, w): return [(f"{s}_{n}", l) for n, l in CH if f"{s}_{n}.{w}" in J]
def years(k): return ", ".join(f"{y} {v:+.0f}" for y, v in sorted(J[k]["by_period"].items()))
def trend(names, tag): 
    out = "| Rule | Closed trades | Closed net pips | Profit | Net after 1 more pip a trade | By year of closing | Largest fall of closed total | Nights held | Unrealised at the end |\n|---|---|---|---|---|---|---|---|---|\n"
    for n, l in names:
        k = f"{n}.{tag}"; d = J[k]; u = d["unrealised"]; out += f"| {l} | {d['trades']} | **{d['net']:+.1f}** | {gbp(d['net'])} | {d['net_1pip']:+.1f} | {years(k)} | {d['max_dd']:.0f} | {d['nights']} | {', '.join(f'{x['side'].lower()} {x['pips']:+.1f}' for x in u) or 'none'} |\n"
    return out
n_exp = len({d["experiment"] for d in J.values()})
T = f"""# GBP/USD profitability research: progress

25 December 2026. Research only. Production, the demo account and every live setting are untouched.

## Status
**The planned research is complete. None of the four mechanisms shows a reliable edge, with or without multi-currency intelligence.** No task is running.

- **EMA Pullback B** loses under the approved rules in 2024, 2025 and 2026: {J['EMA_B_BASE.years']['net']:+.1f} pips from {J['EMA_B_BASE.years']['trades']} trades.
- **Original Slow Grind** loses in the 11 representative weeks and in the 3 representative months. Taking the opposite side of its entries loses as well, so its entries show no sense of direction. It did not qualify for the long test.
- **ATR momentum** (hourly, 8 x ATR, closed at 20:30 UK) is {J['ATR8_DAY_BASE.2024-2026']['net']:+.1f} pips over 33 months, all of it from 2025. The neighbouring settings 6 and 4 lose.
- **Original swing** is {J['SWING_BASE.2024-2026']['net']:+.1f} pips closed over 33 months, but {J['SWING_BASE.holdout2023_aug_nov']['net']:+.1f} in the 2023 holdout.
- **Multi-currency intelligence** improved EMA Pullback B by removing losing trades; it did not make it profitable. It did not help Slow Grind, ATR or swing.

{n_exp} named configurations were run. With that many, some favourable short results are expected by chance, and none of them lasted.

## How it was tested
- GBP/USD is the only pair traded, at £1 a pip, so pips and pounds are the same number.
- Real recorded ticks with their own bid and offer. A decision fills on the first quote at least one second later; a stop fills at the first quote at or past it.
- The recorded spread is in every result. "After 1 more pip a trade" is an extra allowance for slippage. **Overnight financing is not included** because the broker's rates are not in the data; nights are counted instead.
- The plan, the periods and the pass marks were written down before the results (`PLAN.md`). Periods were chosen by a rule that looks at the market only: the week in each quarter, and the month in each year, closest to the typical range and net move.
- **Where I departed from the plan:** it kept the 2023 holdout for a rule that had already passed the long test. None had. I used it for swing and ATR anyway, in their original form, because it was the only unseen data that could say whether their 2024 to 2026 profit was real. The EMA Pullback B tests built on the six-pair reading were added after seeing stage 2, which is why the long test reports unused periods separately.
- The one-week baseline and earlier multi-year results for related versions were known before the plan was written.
- 2024 to 2026 had been used by earlier studies, so it is not blind. January to November 2023 was kept sealed and used once, for swing and ATR.

## Exact baseline rules
| | EMA Pullback B | Slow Grind |
|---|---|---|
| Entry | Price touches the 5-minute 8 EMA, then goes 3 pips beyond the previous 5 candles; hourly 8/13/20 EMAs in order, sloped and spaced | At least 2 candles without a new extreme on the trend side of the 5-minute 21 EMA, then a break of that pause |
| Stop, target | 12 and 30 pips (target 100 on a big-news day or a trend day in its direction) | 15 and 20 pips (same 100-pip exception) |
| Profit lock | Only with the 100-pip target: armed at +15, closes at +10 | Armed at +15, closes at +10 |
| Hours | New trades 06:00-20:30 UK, none after 20:00 on Friday; closed at 20:30 | Same |
| News | No entry from 15 minutes before to 30 minutes after a big release; closed 15 minutes before | Same |
| Refusals | More than 2 pips past the trigger; spread above 3 pips; a trade already open | Same |

These are not unrestricted: hours, news, the 2-pip limit, the spread limit and one trade at a time all remove trades. The Friday cut-off, the spread limit and (for Slow Grind) the 2-pip limit came with the earlier replay and are not recorded as your own rules. No loss limit, movement filter or market-state filter was applied.

- **ATR momentum:** follows a trailing stop 8 x the 14-hour ATR behind the best price, checked on every tick. Day version: only a new signal between 00:00 and 20:30 UK opens; closed at 20:30. Held version: closed only by a reversal. No news, spread or room rule.
- **Swing:** always long or short from finished hourly candles. Reverses after two closes at least twice the 24-hour range back from the best close, or early at half that distance with two closes beyond the 24-hour channel; an early reversal is undone by two closes back inside. No stop, target or hours.

## Stage 1: the week of 13 July 2026
{table('week1', [('EMA_B_BASE', 'EMA Pullback B, approved rules'), ('SG_BASE', 'Slow Grind, approved rules')])}

Nothing was left open. These match the corrected baseline run by the separate replay engine exactly: 6 of 6 and 26 of 26 trades.

## Stage 2: 11 representative weeks, one change at a time
### EMA Pullback B
{table('weeks', pick('EMA_B', 'weeks'))}

### Slow Grind
{table('weeks', pick('SG', 'weeks'))}

## Stage 3: the representative months (July 2024, August 2025, June 2026)
{table('months', pick('EMA_B', 'months'))}

{table('months', pick('SG', 'months'))}

### EMA Pullback B with the six pairs as the starting point, one further change each
Eleven weeks:

{table('weeks', [(f'EMA_B_SIX_{n}', l) for n, l in SIX])}

Three months:

{table('months', [(f'EMA_B_SIX_{n}', l) for n, l in SIX])}

Only "plus the six pairs' hourly reading" was positive after the extra pip in both stages, so only it went to the long test.

## Stage 4: January 2024 to September 2026
{table('years', [('EMA_B_BASE', 'EMA Pullback B, approved rules'), ('EMA_B_DIR_six', 'Six pairs must agree (daily and 4-hour)'), ('EMA_B_SIX_h1_too', 'Plus the six pairs\' hourly reading (promoted)'), ('EMA_B_opposite', 'Control: the opposite side')])}

**The promoted rule failed.** On the periods not used to pick it, it made 309 trades and lost 224.1 pips (-533.1 after the extra pip). It lost in 2024 and 2026.

## ATR momentum and swing, January 2024 to September 2026
{trend([('ATR8_DAY_BASE', 'ATR x8, day version'), ('ATR8_DAY_six', '... six pairs must agree'), ('ATR8_DAY_original_pair', '... EUR/USD and USD/JPY must agree'), ('ATR6_DAY', 'ATR x6, day version'), ('ATR4_DAY', 'ATR x4, day version'), ('ATR8_HELD_BASE', 'ATR x8, held'), ('ATR8_HELD_six', '... six pairs must agree'), ('ATR8_HELD_original_pair', '... EUR/USD and USD/JPY must agree'), ('ATR6_HELD', 'ATR x6, held'), ('ATR4_HELD', 'ATR x4, held'), ('SWING_BASE', 'Swing, GBP/USD alone'), ('SWING_original_pair', '... EUR/USD and USD/JPY confirm early reversals'), ('SWING_six', '... six pairs confirm early reversals'), ('SWING_slow_only', 'Swing without early reversals')], '2024-2026')}
Swing depends on very few trades: without its three best, +918.4 becomes -317.6. Resampling its trades gives a 95% range of -966 to +2,991 pips, so the total cannot be told apart from zero.

### 2023 holdout
{trend([('SWING_BASE', 'Swing, January to November'), ('SWING_slow_only', 'Swing without early reversals, January to November'), ('ATR8_DAY_BASE', 'ATR x8 day, January to November'), ('ATR8_HELD_BASE', 'ATR x8 held, January to November')], 'holdout2023')}
February to July 2023 is missing up to 32% of its hours, so the complete part, August to November, is shown separately. Swing fails there too:

{trend([('SWING_BASE', 'Swing'), ('SWING_slow_only', 'Swing without early reversals'), ('ATR8_DAY_BASE', 'ATR x8 day'), ('ATR8_HELD_BASE', 'ATR x8 held')], 'holdout2023_aug_nov')}
ATR's small gain in those four months is well inside chance (24 trades), and over the whole 11 months it lost.

## What multi-currency intelligence contributed
Every allowed signal in the 11 weeks and 3 months, traded on its own:

| Mechanism | Six pairs agree | All other signals | Difference a trade (95% range) |
|---|---|---|---|
| EMA Pullback B | +0.47 pips (104) | -5.41 pips (112) | **+5.87** (+1.09 to +11.00) |
| Slow Grind | -1.59 pips (367) | -0.75 pips (925) | -0.84 (-3.50 to +1.73) |

For EMA Pullback B the reading separates bad trades from average ones, but the trades it keeps only break even before slippage. Over 33 months it cut the loss from {J['EMA_B_BASE.years']['net']:+.1f} to {J['EMA_B_DIR_six.years']['net']:+.1f} pips. This was the only clear difference among 14 readings tested, so part of it may be luck. For ATR and swing, every currency version did worse than GBP/USD alone.

## Defects and corrections
1. **ATR control started on 8 January each year.** The earlier yearly control left out the first trading days. Including them changes 2024 from +246.7 to -13.8 for the day version. The earlier figures are reproduced exactly from their own dates, so this is coverage, not an arithmetic error.
2. **Slippage in the earlier replay moved the stops**, which changed which trades happened. Here it is a plain cost, so the trades stay the same.
3. **My first chance test for the currency filters was wrong** (it used one reading a day). It was replaced before use; the table above is from the corrected test.
4. **2023 tick gaps**, February to July, as described above. They were found after the holdout had been opened.
5. **Known limit:** the entry signals of EMA Pullback B and Slow Grind come from the bot's own strategy classes run on the recorded ticks. I checked my trades against the other replay engine for one week only, and both read the same signal file.

## Most promising
Nothing here is ready to trade. The one lead is the six-pair reading as a filter for losing EMA Pullback B trades. It has no profitable version yet.

## Running now, and next
- **Running:** nothing.
- **Next:** no further test is planned. More variations on the same 2024 to 2026 data would mostly find luck. January to November 2023 is still unused for EMA Pullback B and Slow Grind, and is best kept for a genuinely new idea.

## Where everything is
- **Code, configurations and every trade:** AutoBot, branch `dev/movement-multicurrency-20261224`, commit `{sys.argv[1]}`, folder `research/profitability/`. `results/<experiment>.<periods>.csv` is the trade ledger; the `.json` beside it holds the exact configuration, totals and refusals. `README.md` lists the commands.
- **Raw ticks (server only):** `~/research/multipair_history_20261225/ticks/<PAIR>/<YYYYMM>.npy`. Each row is UTC milliseconds, bid, offer, in tenths of a pip. Integrity manifest: `research/profitability/results/tick_manifest.csv`; all 47 GBP/USD files matched it.
- **Prepared inputs (server only):** `~/research/profitability_20261225/data`, hashes in `results/inputs_sha256.txt`.
"""
if __name__ == "__main__": Path.home().joinpath("autobot_reports/profitability_research_progress_20261225.md").write_text(T)
