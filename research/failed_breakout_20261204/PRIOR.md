# Research 7: previous research recovered (read only, 4 Dec 2026)

## How often levels and breakouts fail
- **Rejections at daily levels** (P, R1–3, S1–3, previous day's high/low), 2024 to 3 Dec 2026: 2,043 rejections. 40% continued and 47% reversed. A 12-pip stop was hit first 49% of the time.
  - Source: docs/research/s3_s2_case_study_20261203.md §6, branch research/s3-s2-case-20261203.
- **Consolidation-breakout confirmation** (25 Oct – 12 Nov): two closes, pip margins and retest-holds were all worse. Every +50 breakout ran away without a retest.
  - Source: docs/research/breakout_confirmation_20261112.md.
- **Analyser consolidation-breakout calls**: at chance (25 good, 37 bad). A 2-close rule was rejected.
  - Source: memory regime-admission-investigation-20261203.
- **Narrow-band false breakouts**: a 1–2 pip poke out of a 6.9–9.6 pip band counts as a breakout.
  - Source: ~/research/trade_review_2026-11-17 W5.
- **"False breakout of the previous day" days**: 137 days, no edge in the day's direction.
  - Source: ~/research/stp_market_phase_20261118 §E5.

## Session sweep
- Live 9–25 Nov: 6 trades, +41.1.
- Best trade: 25 Nov BUY +61.4; the owner said to "preserve the sweep".
- 6e50e66 replay: 3 trades, +51.7. Its 12 refused setups: −56.3.

## Level reversal
- Week 16–20 Nov: 14 trades, −129.4. Its stop is uncapped.
- 6e50e66 replay: 0 trades, because the 5m bounce takes the shared signals.
- Owner, 4 Dec: keep the admission rules and observe the bounce / level-reversal priority live.
- Tolerance study (8 Nov): only round 00s were positive.

## Breakout and Asian range breakout
- Live, small samples: breakout 8 trades, +17.1 (two winners). Week 16–20 Nov: breakout −18.0, Asian range breakout −2.3.
- 6e50e66 replay: breakout 5 trades, +42.0; Asian range breakout 3 trades, +24.5. Every refused setup lost.
- Stops: breakout 6, Asian range breakout 12.
- No earlier study attributes breakout losses to failed breakouts.

## STP and the planner
- **Wick-sweep rule** (a wick-only 4h break counts as a sweep): owner rejected it on 19 Nov for reversal exposure. Sweep size does not separate holding trends from reversals. Candidate C failed the same way.
- **Planner FAILED_BREAKOUT** (H1 close back inside): target first 65.6% of the time against a random walk's 64.9%. Edge +0.8 (−4.2, +5.2). Observe only.
  - Source: docs/research/stp_technical_20261120.
- **OD-31**: a reclaimed zone keeps its id and test count.

## Already tested with no edge (not repeated)
- Wick-sweep rule and candidate C.
- Breakout confirmations: two closes, pip margins, retests.
- Rejection-at-daily-level reversals.
- Continuation re-entry after a reclaimed level (closed 3 Dec).
- Trend-exhaustion and TD fades (Research 6).
- Pivot continuation (Research 5).
- STP technical forecasts.

## Not found
- Any measurement of how often breakouts fail.
- Any fakeout study.
- Any per-trade attribution of breakout losses to failed breakouts.
