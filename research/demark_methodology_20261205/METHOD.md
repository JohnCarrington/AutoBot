# DeMark methodology for trend exhaustion and termination price: rules used

**Date:** owner's brief, 5 December 2026.

**Scope:** analytical only. No profitability backtesting, strategy development, architectural change or production change. Historical validation has not started; it waits for the owner's review of this method.

**Sources:** the full source notes, with citations, are in `SOURCES.md`. Each rule below is labelled:

- **[P] Published.** Stated in a primary source that was read. That means one of:
  - Perl, *DeMark Indicators* (Bloomberg Press 2008), chapter 1;
  - DeMARK Analytics' own published descriptions and default settings;
  - DeMark's 2007 *Active Trader* interview;
  - DeMark's 1997 *Futures* article;
  - DeMark's books, where quoted.
- **[S] Secondary.** Only found in secondary sources: tutorials, platform code, or books seen only as search snippets.
- **[I] My interpretation.** A choice I made where the sources are silent or disagree. Each one is an option in the code, so it can be changed.

**Data:**
- GBPUSD 5-minute candles on the chart (sell) price. Prices are in the bot's units, so 12925 means 1.2925 and 1 unit is 1 pip.
- Bars are built from the 5-minute candles, and a bar is known only when it has closed (`bars.py`). The timeframes are:
  - 15m, 30m, 1h, 2h and 4h, all UTC-aligned;
  - daily, using the FX trading day of 22:00 to 22:00 UTC [I] (see 1.1);
  - weekly.
- **Sources:**
  - 2024 to 17 Nov 2026: the STP validation store;
  - 18 Nov to 3 Dec: the production candle snapshot of 4 Dec;
  - 4 Dec: the production 5-minute file, read only.

## 1. Three separate questions

The earlier studies mixed these together. Here they are kept apart, and each DeMark tool is assigned to one of them.

| Question | What it answers | DeMark tools |
|---|---|---|
| **A. Maturity** | How far through its exhaustion sequence is the active move, on each timeframe? | TD Setup count (1–9 and beyond), setup perfection, TD Sequential countdown (1–13, deferral), TD Combo countdown, the count on each timeframe read together, TD REI / TD DeMarker level and duration |
| **B. Termination price** | Where might the move end? | TD Range Projection, TD Line break objectives, TD Propulsion target, TD Relative Retracement / Magnet, and the price each count still needs to reach (the qualification prices). TD Risk Level and TDST are **invalidation** prices, not targets |
| **C. Confirmation** | Is exhaustion actually happening? | Bullish price flip (C > C[4]), close above the TD Reference Close, TD Camouflage / Clop / Clopwin / Open / Trap, an REI exit from oversold that is "mild" by duration, and the countdown's TD Risk Level holding |

### 1.1 The trading day [I]

DeMark's daily rules assume one daily bar per session. For GBPUSD I use the FX trading day, 22:00 to 22:00 UTC (17:00 New York), which gives five daily bars a week. Sunday-evening candles join Monday.

The bot's own daily candle runs midnight to midnight UK time and has a short Sunday candle. Where that changes a result, the report shows both.

## 2. Maturity (A)

| Element | Rule (buy side = exhaustion of a down move; the sell side mirrors it) | Status |
|---|---|---|
| Price flip | `C[t-1] > C[t-5]` and `C[t] < C[t-4]`; that bar is setup bar 1 | [P] Perl |
| Setup | Nine consecutive closes `C < C[4]` (strictly less). It is interrupted if the run breaks before bar 9. It may extend beyond 9 | [P] Perl, DA |
| Perfection | Low of bar 8 or bar 9 ≤ the lows of bars 6 and 7. If not, a later low can perfect it ("deferred") until an opposite flip | [P] Perl. Perl's text says ≤, his captions say <; I use ≤ |
| TDST | Highest true high of setup bars 1–9 | [P] DA, Perl. Bars 1–9 only is [I] |
| Countdown start | From setup bar 9 inclusive | [P] |
| Countdown bar | `C ≤ L[t-2]`; bars need not be consecutive | [P] |
| Bar 13 | It must also have `L13 ≤ close of countdown bar 8`. Otherwise it is deferred ("+"), and the deferral count is recorded | [P] |
| Cancellation | (1) An opposite setup 9 completes. (2) A **true low above the TDST** of the setup that started the countdown | [P] Perl, DA. The "close above TDST" variant is [S] and kept as an option |
| Recycling | **Perl 2008:** a new same-side setup whose size (highest true high − lowest true low) is ≥ 1.0× and < 1.618× the active setup's restarts the countdown. A smaller setup lying inside the active one leaves it intact. A setup that extends to 18 bars recycles ("R") | [P] Perl. On the 18-bar recycle the countdown restarts from the extended setup: [I] |
| Recycling, current version | 1.0–2.0×, or 22 bars | [P] DA. Option `recycle="da"` |
| Ratio 1.618–2.0, ratio ≥ 2.0, smaller setup not inside the active one | Countdown continues | [I] (no source) |
| Aggressive countdown | `L ≤ L[t-2]` | [P] Perl. Option only |
| Combo setup | Same as the Sequential setup | [P] DeMark 2007 |
| Combo countdown | Starts at setup bar 1. Each bar needs `C ≤ L[t-2]`, `L < L[t-1]`, `C < C[t-1]`, and `C <` the previous Combo countdown close (the last test is not applied to bar 1). No bar-13 deferral | Start, consecutive lower closes and no deferral: [P]. The exact four-test set: [S] |
| Combo Version I / II | V-I applies all tests to bars 1–13 (Perl recommends it). V-II relaxes bars 11–13, but sources disagree how: (a) close below the previous countdown close only; (b) `C ≤ L[t-2]` only | V-I/V-II exist: [P] Perl's contents. The V-II rule is [S]. Both are kept as options `v2a` and `v2b` |
| Combo cancellation and recycle | As for Sequential | That they apply: [P] DA. That the arithmetic is the same: [I] |
| Response windows | 1–4 bars after a setup 9; 12 bars after a 13 | [P] Perl, DA |
| TD REI | 5 bars. Raw value `(H−H[2]) + (L−L[2])`, kept only if both overlap conditions hold, otherwise 0; then divided by the sum of absolute values ×100. Bands ±45 | Formula and ±45: [P] DeMark 1999 as quoted; ±40 in later use |
| Duration | Fewer than 6 bars beyond the band = "mild" (suits exhaustion); 6 or more = "severe" (trend strength, do not fade) | [P] via snippets of DeMark 1997; the full text was not read |
| TD DeMarker I | 13 bars, `ΣDeMax / (ΣDeMax + ΣDeMin)` | [S] |
| Timeframes together | No mechanical rule exists. Perl: "the dailies are the most important"; take intraday buy signals only when the daily has an active qualified buy; weigh higher-timeframe exhaustion as reinforcement | [P] as Perl's judgement only. My reading here: a matrix of every timeframe's state at each decision, with no combined score [I] |

## 3. Termination price (B)

| Tool | Rule | Status | What it is |
|---|---|---|---|
| TD Range Projection | If C < O: `X = (H+2L+C)/2`; if C > O: `X = (2H+L+C)/2`; if C = O: `X = (H+L+2C)/2`. Next bar's projected low = `X − H`, high = `X − L` | [P] DeMark 1994, seen as snippets | An estimate of the next bar's range. It is not a trend-termination rule. On days that close below the open, the projected low equals the S1/S2 pivot midpoint |
| TD Line objective | Level-1 TD point lows. The demand line joins the most recent point low to the most recent lower point low to its left. A break is a close below the line. Objective = line value at the break minus the largest distance from a high to the line between the two points (Projector 1) | Qualifiers [P] DeMark 2007; construction and objective [S]. Lines whose earlier point is more than 3 days back are left out [I] | A continuation objective after a break, so a candidate end of the next leg |
| Breakout qualifiers | (1) The bar before the break closed up, or closed down but above its open. (2) The break bar opened below the line and traded below its open. (3) The line value is below (prior close − prior selling pressure). Disqualified breaks may be faded for one bar | [P] DeMark 2007. Treating any one qualifier as enough is [I] | A judgement on the break |
| TD Propulsion | Down swing X→Y, then a bounce to Z of more than 23.6% of X−Y. Propulsion Down = `Z − 0.236(X−Y)`; target = `Z − 0.472(X−Y)` (another version uses 25%/50%) | [S] only. Choosing X, Y and Z: [I]; every Level-1 TD point high is shown as a candidate X | DeMARK Analytics calls it an "exhaustion level". Only the formula is secondary |
| TD Relative Retracement | From a high, look left to the last bar above it, and take the lowest low between them. Levels at 0.382 and 0.618, plus the Magnet (the close of the low bar) | [P] DeMark 2007. The 1.0, 1.382 and 1.618 extensions: [I] | Retracement levels for a counter-move |
| TD Absolute Retracement | Ratios of the price itself; needs an all-time high, or a rally of at least 138.2% | [P] | Not applicable to GBPUSD at this scale |
| TD D-Wave | Bar counts and projection ratios disputed between sources | [S], conflicting | Not used |
| Qualification prices | The low a setup needs for perfection; the close the next setup or countdown bar needs; the low bar 13 needs (≤ bar 8's close) | [P]. Using them as price requirements is [I] | The minimum price for a count to complete, not a target |
| TD Risk Level | The bar with the lowest true low across all countdown bars (or setup bars), minus that bar's true range | [P] Perl. DA's current formula is not published | Invalidation price |

## 4. Confirmation (C)

| Reading | Rule (buy side) | Status |
|---|---|---|
| Price flip | `C > C[4]` after `C[-1] < C[-5]`. Perl's conservative entry after a 13 | [P] |
| TD Reference Close | Within 12 bars of a 13, a close above the highest close of the four bars before the trend low | [P] Perl |
| Camouflage | `C < C[-1]`, `C > O`, `L <` the true low two bars earlier | [P] Perl |
| Clop | Opens below the prior close and the prior open, then trades above both | [P] Perl |
| Clopwin | Open and close both inside the prior bar's open–close range, and `C > C[-1]` | [P] Perl |
| TD Open | Opens below the prior low, then trades above it | [P] Perl |
| TD Trap | Opens inside the prior bar's range, then trades above the prior high | [P] Perl |
| REI mild exit | REI back above −45 after fewer than 6 bars below | Duration rule [P] via snippets; using the exit as the trigger is [I] (the TD POQ trigger is [S] only) |
| Risk Level holds | No break of the count's TD Risk Level. DeMark's valid-break test is partly garbled in the extract; here a 5-minute low below the level counts as a break, which is Perl's own practice | [P] Perl |

DeMark intends these entry readings to follow a completed count. Section 6 of the report shows what happens when they are read without one.

## 5. Code

- `bars.py`: candles and causal bars.
- `td.py`: TD Setup, Sequential, Combo, cancellation, recycling, risk levels and qualification prices, with every option above.
- `momentum.py`: TD REI, TD DeMarker, duration.
- `selftest.py`: synthetic checks you can verify by hand.
- `recon_counts.py`: state on seven timeframes at each decision point.
- `projections.py`: price projections.
- `confirm.py`: confirmation readings and risk-level breaks.

Each script writes `*_output.txt`.
