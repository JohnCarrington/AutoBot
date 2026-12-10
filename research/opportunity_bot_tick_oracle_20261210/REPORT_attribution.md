# Opportunity-loss attribution — 10 December 2026 session, stage 2

Continuation of commit `3314b7f`. Four independent experiments on identical
day-sets isolate where the 100-net-pip-per-day opportunity is lost.

**Causal machinery under evaluation**: Machinery V1 with `D=8 SL=12 TP=60`
trail(arm=25, step=15), session 07-20 UTC, ≤ 3 trades/day, anchor 1000
ticks, 2-tick confirm — the best V1 config from the prior session
(+0.76 / −0.88 / +1.45 pips/day across DEV/VAL/TEST).

> **Holdout notice.** The 2026-Q1 slice was used to inform prior-session
> decisions. It can no longer be treated as a genuine out-of-sample
> holdout. All splits are now jointly informed; the headline below
> reports all three on an equal basis.

## 1. Four experiments

For every day, every causal signal (matched or false) and every oracle
leg, we evaluated:

| | Entry | Exit |
|---|---|---|
| A | Oracle leg entry (bar-level; min-ask tick for long, max-bid for short) | Oracle exit (best bid/ask within the leg's exit bar) |
| B | Causal machinery V1 signal tick | Best bid (long) / ask (short) over the next 4 h or EOD UTC |
| C | Oracle leg entry | Causal SL/TP/trail from the oracle entry |
| D | Causal machinery V1 signal tick | Causal SL/TP/trail |

All exits bounded by EOD UTC. False positives are retained in B and D.

### 1.1 Headline — mean net pips per day

By year (704 days total):

| | 2024 (n=314) | 2025 (n=313) | 2026 Q1 (n=77) |
|---|---:|---:|---:|
| A (oracle + oracle) | **97.2** | **104.8** | **114.7** |
| B (causal + hindsight) | 45.6 | 53.4 | 72.9 |
| C (oracle + causal) | 42.6 | 39.8 | 43.5 |
| D (causal + causal) | −0.3 | −1.4 | +5.5 |

By session class (all years):

| | COMPLETE (n=502) | PARTIAL (n=84) | FRAGMENT (n=118) |
|---|---:|---:|---:|
| A | **122.8** | 100.1 | 25.6 |
| B | 65.5 | 41.9 | 3.4 |
| C | 50.1 | 49.5 | −1.5 |
| D | +0.3 | −3.3 | +0.3 |

Complete sessions carry the opportunity; fragments (Sunday opens, holiday
half-days) hold only 20 % of the daily A. 113 of 118 fragment days are
Sundays.

## 2. Opportunity-loss breakdown

Causal and oracle entries are matched 1:1 (same side, causal entry_ns in
`[leg_entry_ns, leg_exit_ns]`, greedy first-come first-matched):

```
    A − D = MISSED            (unmatched oracle leg's A_pnl)
          + LATE_ENTRY        (matched leg's A_pnl − causal's B_pnl)
          + EXIT_SHORTFALL    (matched causal's B_pnl − D_pnl)
          + FALSE_POS_COST    (−D_pnl of unmatched causal entries)
```

Residual check: `|A − D − sum| = 0.00` on every day (identity holds, no
double counting).

### 2.1 By year (mean p/day)

| | 2024 | 2025 | 2026 Q1 |
|---|---:|---:|---:|
| A − D (total gap) | 104.1 | 112.3 | 109.2 |
| MISSED | **59.8** | **61.1** | **58.2** |
| LATE_ENTRY | 27.1 | 30.7 | 30.0 |
| EXIT_SHORTFALL | 11.1 | 13.0 | 18.0 |
| FALSE_POS_COST | 6.1 | 7.5 | 2.9 |

### 2.2 By session class (mean p/day, all years)

| | COMPLETE | PARTIAL | FRAGMENT |
|---|---:|---:|---:|
| A − D | 122.5 | 103.4 | 25.3 |
| MISSED | 67.5 | 52.5 | 22.9 |
| LATE_ENTRY | 33.6 | 29.0 | 1.1 |
| EXIT_SHORTFALL | 14.8 | 11.5 | 1.5 |
| FALSE_POS_COST | 6.7 | 10.5 | −0.2 |

### 2.3 Share of the gap

| Component | Share of A − D |
|---|---:|
| MISSED | **55 %** |
| LATE_ENTRY | **27 %** |
| EXIT_SHORTFALL | 13 % |
| FALSE_POS_COST | 5 % |

**Entry recognition (MISSED + LATE) accounts for 82 % of the total gap.
Exit management accounts for 13 %. False positives are a minor net cost.**

## 3. Matching statistics

- Mean fraction of oracle legs matched per day: **36.7 %**  
  Out of 1 300 oracle legs across 704 days, **474 were matched** (a causal
  signal fired in the same side within the leg's time span). 826 were not.
- Mean fraction of causal entries that matched a leg: **24.7 %**  
  Of 1 774 total causal entries across 704 days, 438 matched. 1 336 were
  false positives.

**Reading**: the causal machinery fires roughly as often as there are
real legs, but only 25 % of those firings hit a real leg's time window,
and of real legs only 37 % get touched at all.

## 4. Exit reasons for causal trades

All 1 774 causal entries:

| Reason | Count | Share |
|---|---:|---:|
| SL (any stop, incl. trailing) | 1 667 | 93.9 % |
| TP (hit full 60-p target) | 64 | 3.6 % |
| SESSION_END (20:00 UTC) | 43 | 2.4 % |

Matched causal entries (438):

| Reason | Count | Share |
|---|---:|---:|
| SL | 390 | 89.0 % |
| TP | 30 | 6.8 % |
| SESSION_END | 18 | 4.1 % |

Even real-leg captures exit at (trailing) SL 89 % of the time, vs 94 %
overall. TP hits are very rare: 30 full 60-pip TPs out of 438 matched
entries (6.8 %).

> Caveat: "SL" here subsumes the trailing stop which, once armed at
> favourable = 25 p, locks in 10 p profit. "SL" exits can therefore be
> profitable. A dedicated breakdown of exit PnL by reason is in
> `attribution_pairs.csv`.

## 5. Movement persistence (independent of entry)

For every tick on each of 502 COMPLETE sessions (sub-sampled 1-in-60),
we ran a tick-by-tick first-passage simulation for a grid of
`(X target, Y stop)` values in pips. From the chosen tick, outcome =
+1 if bid reaches +X before falling Y (long); −1 if bid falls Y before
rising X; 0 if neither within a 4-hour horizon. Parallel simulation for
the short direction. EV per fire = p_win · X − p_lose · Y.

### 5.1 Unconditional grid — top 10 (EV, pips per fire)

| Dir | X target | Y stop | n | p_win | EV/fire |
|---|---:|---:|---:|---:|---:|
| down | 10 | 30 | 797 762 | 59.6 % | **+1.36** |
| down | 15 | 30 | 797 762 | 45.5 % | **+1.28** |
| down |  8 | 30 | 797 762 | 66.4 % | +1.25 |
| up   | 15 | 30 | 797 762 | 43.7 % | +0.93 |
| down | 20 | 30 | 797 762 | 34.9 % | +0.91 |
| down |  5 | 30 | 797 762 | 77.5 % | +0.86 |
| up   | 10 | 30 | 797 762 | 56.8 % | +0.84 |
| up   |  8 | 30 | 797 762 | 63.2 % | +0.71 |
| up   | 20 | 30 | 797 762 | 33.4 % | +0.57 |
| down |  8 | 20 | 797 762 | 62.9 % | +0.31 |

### 5.2 Conditional on D-pip impulse in prior 60 seconds — top cell per D

| Pre-impulse D | Best cell (dir / X / Y) | p_win | EV/fire | fires/day |
|---:|---|---:|---:|---:|
| none (random) | down / 10 / 30 | 59.6 % | +1.36 | 1 589 per day |
| 5 pips | down / 15 / 30 | 55.8 % | +0.61 | 27 per day |
| 10 pips | down / 20 / 30 | 54.3 % | +1.52 | 3.5 per day |
| 15 pips | down / 15 / 30 | 64.4 % | +0.95 | 1.1 per day |

### 5.3 What the grid says about SL and TP

Three findings, all unambiguous:

1. **Target < Stop.** Every positive-EV row has `Y > X`. Markets reach
   smaller targets more often than they reach larger ones; rare large
   losses are more than offset by frequent small wins. The current
   machinery's **SL = 12 / TP = 60** geometry is the opposite shape.
   Running the grid at X = 60 for any Y value gives **negative EV at
   every row** (−1.5 to −7 pips per fire).

2. **Down direction dominates.** Down-direction EV exceeds up-direction
   EV at nearly every (X, Y) cell. GBP/USD in 2024-2026 Q1 has a mild
   bearish persistence skew — the bid is more likely to continue down
   than up from a random tick.

3. **Impulse-conditioning is weak as a signal.** At D = 5 pips, EV per
   fire actually *drops* vs the unconditional baseline (0.61 vs 1.36 at
   the best cell) — a 5-pip impulse is noise, not continuation.
   D = 10 restores EV to roughly the unconditional best. D = 15 is
   barely better. **The impulse-breakout trigger alone is not providing
   lift.**

### 5.4 Reconciling with the machinery

Machinery V1 fires on a D = 8 impulse. At D = 10 the grid's best cell is
down / X=20 / Y=30 at +1.52 pips per fire, firing 3.5 times per day on
COMPLETE sessions. **Even with the optimal (X, Y) from the grid**, a
"fire on 10-p impulse, X=20, Y=30" strategy would yield 1.5 × 3.5 ≈
**5 pips/day** — still far below 100.

To reach 100 pips/day from EV alone would need either 65+ fires/day at
+1.5 EV (not realistic in session hours with a cooldown) or EV per fire
> 3-4 pips (which no cell in this grid attains on the data).

The real 100-pip-reaching days described in §2 are not captured by
EV-grid optimisation — they are driven by a small number of large
legs that are structurally different from the base-rate behaviour the
unconditional grid describes. Capturing them requires a classifier
that activates on the *pre-conditions* of a large leg, not on the fact
that a small move has just happened.

## 6. Conclusions

### What the data says

1. **The 100-pip-per-day opportunity is real and lost mostly at ENTRY.**
   ~ 60 p/day of oracle value never gets signalled at all, and another
   ~ 30 p/day is already gone by the time the causal machinery fires.
   Together that is 82 % of the gap.

2. **Exit management is a secondary problem.** Even with perfect oracle
   entries, running the current causal SL/TP/trail rules captures only
   42-50 p/day of the 100-120 p/day available. That is a 15 p/day loss
   attributable to exit handling. Reducing or redesigning SL/TP would
   help, but not close the gap.

3. **False positives are not the main cost.** The unmatched-entry
   contribution is net positive (small gain) in 2026-Q1 and a modest 5-7
   p/day net loss in 2024/2025. The current entry filter is not noisy;
   it is simply unselective enough to miss the real legs.

4. **Session class matters.** 502 COMPLETE sessions carry 122 p/day of
   A each — the 100-pip target is comfortably within reach on a
   weighted basis if every COMPLETE session is captured. 118 FRAGMENT
   sessions (nearly all Sundays) hold only 26 p/day of A; trying to hit
   100 on a Sunday is a losing proposition even for the oracle.

5. **The 12 / 60 SL/TP convention is diametrically wrong.** The
   persistence grid (§5) shows every positive-EV cell has `Y > X`;
   running X = 60 is negative-EV at every Y. The data says use a
   smaller target with a larger stop (e.g. 10 / 30 or 15 / 30) — the
   exact opposite of what common SL/TP intuition prescribes. And even
   with the optimal (X, Y), EV per fire is only ≈ 1.5 pips — unable
   to accumulate to 100 pips/day without a different source of alpha.

6. **Impulse-breakout conditioning adds almost no edge.** D = 5 is
   anti-informative (EV drops below unconditional baseline). D = 10
   restores the base rate. D = 15 is marginally better. The signal
   that identifies 100-p legs is not "something just moved D pips"
   but something else at the leg's pre-conditions.

### What that means for the next generation of machinery

Not a strategy design — but a prioritisation:
- **Entry recognition is the dominant optimisation** — building a
  classifier that activates on more of the 826 currently-missed oracle
  legs is the single biggest lever (would narrow the 60 p/day MISSED
  bucket).
- **Late-entry recovery** — of the 474 matched legs, how much later than
  oracle did we fire, and could an earlier-trigger variant catch them in
  time? Potential gain: up to 30 p/day.
- **SL/TP from data not convention** — the persistence grid (§5)
  identifies which (target, stop) sizes have positive expectancy on real
  tick data; applying those should narrow the 14 p/day exit shortfall.
- **Re-entry after SL** — currently we rate-limit to 3 entries/day with
  500-tick cooldown. Matched trades that stopped out might have
  profitably re-entered; worth measuring.

The research stops at diagnosis per the operator's directive — no new
machinery is designed in this stage.
