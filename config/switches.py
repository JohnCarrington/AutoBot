"""The switches in .env (next to the IG secrets), checked at start-up:

  V115_ENTRY_POLICY           on or off (off if omitted): use the consolidated, tested movement-entry corrections.
                              Preserves baseline refusals, settings, execution safeguards and strategy management.
  STRATEGY_SPECIFIC_MANAGEMENT on or off (off if omitted): tested strategy-specific stops and exits with the hard
                              seven-position aggregate cap, not the individual strategy caps.
  PAIRS_ON                    the pairs switched on, e.g. GBPUSD or GBPUSD,EURUSD
                              (each must have a [pairs.<PAIR>] section in settings.toml)
  NEW_TRADES_FROM             trading hours, UK time "HH:MM": new trades from ...
  NEW_TRADES_UNTIL            ... until (must be earlier than hours.close_all_trades_at
                              in settings.toml, or the same)
  STRATEGY_SLOW_GRIND         on or off
  STRATEGY_EMA_PULLBACK       on or off
  STRATEGY_BOLLINGER_BOUNCE   on or off (the hourly-pierce bounce of 15 November 2026)
  STRATEGY_BOLLINGER_BOUNCE_5M  on or off (the first build's 5-minute band and level bounce, kept and renamed;
                              owner, 19 November 2026)
  STRATEGY_STP_STRUCTURAL     on or off (OFF if left out; owner, 7 December 2026): the Structural Trade Planner's own
                              trades at its live zones (strategies/stp_structural); needs STP_OPPORTUNITIES on; no
                              authority over any other strategy
  STP_SPREAD_AWARE_EXITS      on or off (OFF if left out; owner, 9 December 2026, exit corrections D-1/D-2): an STP
                              structural SELL's destinations (the half at the primary, the whole at the primary or at
                              the extended) count as reached when the BID reaches them, as STP draws them; the bot
                              then closes at market, at the ask quoted then; IG's take profit stays as a backstop.
                              Buys unchanged (strategies/stp_structural trade_exits)
  STP_STRUCTURAL_ZONE_ENTRY   on or off (OFF if left out; owner, 14 December 2026: the executor redesign, defect register
                              5fbe2ee): with STRATEGY_STP_STRUCTURAL on, STP structural opens when the executable price
                              (ask for a BUY, bid for a SELL) is inside a live recommendation's authorised zone, on
                              every tick, bound to that recommendation's ID, one trade per visit (D-8 / D-25); its own
                              rejection watcher is not built (trading/stp_zone_entry.py). Off: exactly as before
  STP_OBSERVED_EXTREME_REFERENCE  on or off (OFF if left out; owner, 15 December 2026, Bi of the STP recommendation
                              generation investigation 76f370f): while price is beyond the last confirmed 4-hour swing
                              on a plan's side (a BUY: below the last swing low; a SELL: above the last swing high), the
                              observed extreme of the finished candles since that swing replaces it as the reference
                              for reachability (UNLIKELY) and for the 4-hour structure-break invalidation; once
                              published, a recommendation's structure break stays where it was published. The confirmed
                              swing and its confirmation are unchanged. Off: exactly as before
  STP_MINIMUM_ZONE_WIDTH      on or off (OFF if left out; owner, 14 December 2026, OD-Z3): STP publishes no entry zone
                              narrower than [planner] min_executable_zone_pips (3): a narrower one is extended
                              symmetrically about its centre, its levels, targets and invalidation unchanged; not when
                              that would reach the zone break or the nearest destination (recorded). Off: as built
  STP_PROJECTED_INTERMEDIATE  on or off (OFF if left out; owner, 16 December 2026: STP projection design 082760d, R1):
                              an STP structural trade closes a third at the projected intermediate (planner/projection,
                              F7) with break-even there, moves its stop to that level less STP's stop buffer after an
                              hourly close beyond it, closes a third at the primary and the rest at the extended
                              destination. Off: D-5/D-6 exactly as before
  STP_TDST_STOP               on or off (OFF if left out; owner, 16 December 2026, 082760d R2-b with C1-C3 and C4-b): an
                              active M15/H1 TDST between the zone break and the structure break moves the trade's
                              invalidation (hourly close) and broker stop beyond it; the stake is scaled so the money at
                              risk is unchanged. Off: D-4 B exactly as before
  STP_DEMARK_EVIDENCE         on or off (OFF if left out; owner, 16 December 2026, 082760d R3-1): perfected setup 9s with
                              the analyser's emerging trend against the prior move are projection evidence (F7). Off:
                              not used
  STP_DEMARK_RISK_EXIT        on or off (OFF if left out; owner, 16 December 2026, 082760d R3-4): a trade whose plan
                              carried the DeMark marker closes on an hourly close beyond the 9's risk level. Off: no exit
  STP_DEMARK_CORRECTIVE_AUTHORISATION  on or off (OFF if left out; 082760d R3-2, to be turned on only through the
                              owner's Q2-C answer): the DeMark marker is recorded as admissible corrective evidence
  STP_DEMARK_TURN_CONFIRMATION  on or off (OFF if left out; 082760d R3-3, to be turned on only through the owner's Q2-D
                              answer): a perfected M15/M30 9 at or inside the zone is recorded as turn confirmation
  STP_PROJECTION_ZONES        on or off (OFF if left out; owner, 16 December 2026, 082760d R5): projection zones of
                              Moderate or Major projection class (F7) are published and ranked with structural zones on
                              one scale (D-16). Off: zones exactly as before
  STP_PROJECTED_DESTINATIONS  on or off (OFF if left out; owner, 16 December 2026, 082760d R6, R4 folded in): the primary
                              and extended destinations are the most credible candidates (structural or projection),
                              not simply the nearest Major. Off: D-18/D-19 exactly as before
  STP_INTRA_HOUR_PLANNING     on or off (OFF if left out; owner, 18 December 2026, stp_planning_cadence_spec_20261218):
                              STP's planning also at each planner.intra_hour_every_minutes (15) boundary, on finished
                              higher-timeframe candles; it only adds opportunities (never updates, supersedes or ends;
                              nothing overlapping a tracked one of the same direction). Off: hourly only, as before
  STP_NO_REISSUE_AFTER_DESTINATION  on or off (OFF if left out; owner, 18 December 2026): an opportunity ended
                              "destination reached before entry" is not issued again (same direction, overlapping zone,
                              same primary; a new ID or session level is not new) until the 00:00 UK re-plan
  STP_ONE_ENTRY_PER_PHYSICAL_VISIT  on or off (OFF if left out; owner, 18 December 2026): one same-direction STP zone
                              entry per physical visit of an overlapping zone, across recommendations; the opposite
                              direction and the existing visit rules unchanged
  STP_FIRST_DIRECTION_ONLY    on or off (OFF if left out; owner, 23 December 2026): STP zone entry never opens a plan
                              labelled "countertrend reversal"; the first-direction trade is closed there only by a
                              Bollinger bounce or level reversal opening the reversal, or by its own exits; the movement
                              ends when it closes (stp/live_zones.py)
  BOLLINGER_BOUNCE_PLANNER_ZONES  on or off (OFF if left out; owner, 23 December 2026): the hourly Bollinger bounce
                              opens only at a live planner zone of a plan labelled "countertrend reversal" in its
                              direction. It does not switch the bounce on (STRATEGY_BOLLINGER_BOUNCE does)
  COUNTER_TREND_ROOM_CHECK    on or off (OFF if left out; owner, 23 December 2026): every strategy: a trade against the
                              Daily or the 4-hour direction opens only with hourly room of at least 1.5 times its own
                              first stop to the nearest hourly band, level or swing; room not known: refused
                              (pma/room.py)
  LEVEL_REVERSAL_PLANNER_ZONES  on or off (OFF if left out; owner, 23 December 2026): the live planner zones' edges and
                              fixed levels are extra levels for the level reversal only
  STP_ROLLOVER_AFTER_DAILY_CANDLE  on or off (OFF if left out; owner, 18 December 2026): the 00:00 UK re-plan waits for
                              the previous day's daily (and previous week's weekly) candle; no re-plan without them
  STP_SEQUENTIAL_MOVEMENT     on or off (OFF if left out; owner, 18 December 2026: ID-1..ID-5, design fa2786e): STP
                              holds one active structural movement; only its origin enters in its direction, an
                              opposing plan only as its successor (terminal arrival), the first direction from the
                              approach on finished 5-minute candles; completion close before the successor's entry.
                              Needs STRATEGY_STP_STRUCTURAL and STP_STRUCTURAL_ZONE_ENTRY. Off: exactly as before
  STP_SEQUENTIAL_FAILED_PASSAGE  on or off (OFF if left out; owner, 18 December 2026: ID-2): the planner's existing
                              wick sweep on the current opposing obstacle plan concludes the movement (design 5.1-5.3).
                              Only with STP_SEQUENTIAL_MOVEMENT on. Off: a movement ends only by terminal arrival
  EMERGING_LADDER_EXCLUDES_EMA_PULLBACK  on or off (OFF if left out; owner, 15 December 2026: PR-2 of
                              profit_retention_investigation_20261215.md): the EMA pullback is left out of the
                              emerging-trend ladder (EMERGING_LADDER), whatever state it opened in; its stop, take
                              profit and TP100 lock unchanged; every other strategy keeps the ladder (trade_manager
                              plan()). Off: the ladder applies to the EMA pullback opened in emerging trend, as before
  RANGE_TRADE_NO_ANALYSER_LEVEL_CLOSE  on or off (OFF if left out; owner, 21 December 2026: R2 of
                              range_trade_recovery_design_20261220.md): the range trade is not closed on a confirmed
                              level rejection seen by the Market Analyser's watcher (strategies/common.py
                              closed_on_level_rejection); its other exits unchanged; every other strategy unchanged.
                              Off: closed on that rejection, as before
  RANGE_TRADE_NO_EMERGING_LADDER  on or off (OFF if left out; owner, 21 December 2026: R3 of
                              range_trade_recovery_design_20261220.md): the range trade is left out of the
                              emerging-trend ladder (EMERGING_LADDER), whatever state it opened in (trade_manager
                              plan()); every other strategy unchanged. Off: the ladder applies to it, as before
  MOMENTUM_NEWS_NO_OPENS      on or off (OFF if left out; owner, 15 December 2026: D-18 (b), no-opens part only, for
                              Momentum only): no new Momentum trade in a big-news no-new-trades window (the existing
                              news.* window and calendar, as every other strategy outside NEWS_ALLOWED). Momentum
                              stays in NEWS_ALLOWED: an open Momentum trade is NOT closed before big news. LSR
                              unchanged. Off: Momentum opens through big news, as researched (D-18 (a))
  OPPORTUNITY_RECORDING       on or off (OFF if left out; owner, 15 December 2026: O-1, recording only): every idea
                              decision record and every trade record at open also carry `opportunity_context`, the
                              Market Context regime and journey and STP's live recommendations as already published
                              at that moment (trading/opportunity.py). Written, never read: no trading effect. Off: the
                              records exactly as before (no such field)
  STP_ZONE_ENTRY_VISIT_DEPARTURE  on or off (OFF if left out; proposed for the owner's approval, 14 December 2026): with
                              STP_STRUCTURAL_ZONE_ENTRY on, several visits within one D-25 hourly test: a visit ends
                              with a finished 5-minute candle wholly more than [rejection] near_level_within_pips clear of
                              the zone, and a return is a new visit (key <lineage>#t<n>.v<m>; the first stays #t<n>).
                              Off: one visit per D-25 test
  STP_ZONE_ENTRY_BOLLINGER_EXCEPTION  on or off (OFF if left out; proposed for the owner's approval, 14 December 2026):
                              with STP_STRUCTURAL_ZONE_ENTRY on, a BUY with the chart price at or above the 5-minute
                              upper Bollinger band (a SELL at or below the lower) waits while exhaustion is evident
                              (STP's own EXHAUSTION recipe on the 5-minute chart: MACD histogram towards zero for
                              [planner] macd_weakening_candles candles, and RSI 3 or the close back inside; existing
                              settings only; strategies/stp_structural/extremes.py). A temporary refusal. Off: nothing
  STP_EXACT_DESTINATION       on or off (OFF if left out; owner, 14 December 2026, defect register 5fbe2ee D6): STP's
                              primary destination counts as reached only when the chart price actually reaches it, with
                              no 3-pip allowance, alike in issuing (D-1), the lifecycle (COMPLETED, destination reached
                              before entry) and STP structural's catch-up (planner/zones.py destination_touch)
  STP_SINGLE_TARGET_PROTECTION on or off (OFF if left out; owner, 9 December 2026, D-3/D-4): an STP structural trade
                              whose plan has no break-even (no extended destination, the intermediate not before the
                              primary) has its stop moved to the open price once half way to the primary on the bid
  STP_BREAK_EVEN_STEPPING     on or off (OFF if left out; owner, 9 December 2026, D-5/D-6/D-7): an STP structural
                              trade's stop moves: IG's minimum stop distance is a wait, not a failure (no attempt, no
                              alert); the best level IG allows is sent from the live price, at most every
                              orders.close_retry_seconds, the final move to the wanted level as soon as IG allows it;
                              one info message when break-even is complete; genuine failures alert as before
  PULLBACK_ENTRY              on or off (ON if left out; owner, approved 19 November 2026): the breakout and the Asian
                              range breakout wait for a pullback to the 5-minute 8 EMA and a close back beyond it,
                              within [pullback_entry] wait_candles (6), and open at the next candle's open; a close
                              beyond the 21 EMA against them cancels (strategies/pullback.py)
  HOURLY_CONTEXT              on or off (ON if left out; owner, 21 November 2026): in an hourly DOWN context no buy opens
                              within 5 pips of the daily pivot or the hourly 50 EMA; in an UP context no sell;
                              breakout and Asian range breakout exempt ([entry_filters]; strategies/entry_filters.py,
                              rule 1)
  RSI_STRETCH                 on or off (ON if left out; owner, 21 November 2026, in place of ENTRY_NEAR_EMA8): no sell
                              when the 5-minute RSI 3 is under 30, no buy when over 70; slow grind, breakout, Asian
                              range breakout and session sweep exempt (strategies/entry_filters.py, rule 2b)
  TREND_DAY_RSI_OFF           on or off (ON if left out; owner, 21 November 2026): on Johnny's slow-grind trend day (a
                              slow grind trade in profit between 06:00 and 09:00 UK; until 20:30 UK) RSI_STRETCH does
                              not apply to trades in the trend's direction (strategies/entry_filters.py)
  COUNTER_TREND_TIRING        on or off (ON if left out; owner, 23 November 2026): a bounce (hourly or 5m Bollinger bounce,
                              level reversal, session sweep, New York open reversal) against the analyser's trend
                              opens only if the hourly MACD 35/45/30 histogram is shrinking (1 bar) or past zero,
                              or the 5-minute histogram has crossed zero onto the bounce's side
                              (strategies/entry_filters.py, rule 3)
  TREND_ENDS_IN_CONSOLIDATION on or off (ON if left out; owner, 24 November 2026): once the analyser calls a trend it
                              stays in trend until consolidation: no possible reversal from a trend, and the 100 EMA,
                              fading and ranging exits go to consolidation (analyser/states.py)
  ANALYSER_CONSOLIDATION_FIRST on or off (OFF if left out; owner, 3 December 2026, P1): where the consolidation and
                              the ranging readings both pass, the analyser says consolidation (analyser/states.py)
  ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT on or off (OFF if left out; owner, 3 December 2026, P2): a level rejection
                              no longer ends consolidation; only a breakout (or the ranging reading) does
  ANALYSER_SLOW_TREND on or off (OFF if left out; owner, 9 December 2026, ST-1/ST-2): the trend proof accepts
                              persistence (each of the last ema100_flat_candles candles closed beyond the 100 EMA on
                              the trend's side) as well as the band's speed, and the consolidation and ranging readings
                              do not end an emerging trend or trend while its last pullback holds (analyser/states.py)
  ANALYSER_SLOW_TREND_FAILED_EXTENSION on or off (OFF if left out; owner, 15 December 2026, P-2): ST-2 keeps only a
                              proved trend through the consolidation and ranging readings, not an emerging trend
                              (whose last extension failed the trend proof)
  ANALYSER_POST_EXHAUSTION_CONSOLIDATION on or off (OFF if left out; owner, 15 December 2026, PEC): in the
                              consolidation that follows a failed extension, a level rejection in the exhausted
                              direction restarts an emerging trend only with its close beyond the failed extension's
                              extreme; a breakout, and the opposite direction, as before
  ANALYSER_PIVOT_TREND        on or off (OFF if left out; Johnny, 11 December 2026, fix 5): an active emerging trend
                              becomes a trend on a later completed close strictly beyond the daily pivot (below it for
                              down, above it for up); a confirmed trend that a reversal interrupted is restored if the
                              emerging trend the other way is cancelled before such a close, and its possible
                              reversal then needs a fresh 30-pip move from the restoring close (analyser/states.py)
  ANALYSER_TREND_PROOF_ONE_WAY on or off (OFF if left out; Johnny, 11 December 2026, fix 6): the trend proof's failed
                              bounce may instead be every candle since the emerging trend started being the trend's
                              colour (green up, red down), once the run is at least [market_states]
                              one_way_min_candles long; the rest of the proof is unchanged (analyser/states.py)
  ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL on or off (OFF if left out; owner, 16 December 2026, option B; matters only
                              with ANALYSER_TREND_PROOF_ONE_WAY on): a trend proved by the one-way route stays subject
                              to the emerging trend's own cancel rule until a later new extreme passes the normal proof;
                              the cancel wins on the candle that would prove it (analyser/states.py)
  STP_KEEPS_CONSOLIDATION     on or off (OFF if left out; owner, 3 December 2026, P3): STP authorisation no longer
                              replaces the analyser-state check in consolidation: consolidation refuses the 5m
                              bounce and the level reversal (strategies/common.py)
  OPPOSITE_POSITION_RULE      off, all, stp or pma (OFF if left out; owner's research brief, 3 December 2026; pma: owner,
                              21 December 2026, P6, needs PMA_DIRECTIONAL_ASSESSMENT): safety rule 12
                              (safety/rules.py): "all" refuses a new entry opposite an open position (option A);
                              "stp" the same except entries STP Stage B authorised (option B)
  COUNTER_TREND_EMERGING      on or off (ON if left out; owner, 24 November 2026): rule 3 also applies when the analyser
                              says "emerging trend", not only "trend"
  COUNTER_TREND_HOURLY_CONFIRMED on or off (ON if left out; owner, 24 November 2026): in rule 3 the hourly histogram past
                              zero counts as tiring only if it was on the trend's side of zero at an hourly candle since
                              the analyser's state began, and shrinking only while it is on the trend's side
  ENTRY_NEAR_EMA8             on or off (OFF if left out since 21 November 2026; was on): a sell opens only if its entry is no
                              more than 5 pips below the 5-minute 8 EMA, a buy no more than 5 pips above it; the slow
                              grind, breakout, Asian range breakout and session sweep exempt (strategies/entry_filters.py, rule 2)
  EMERGING_LADDER             on or off (ON if left out; owner, 21 November 2026): a trade opened while the analyser said
                              "emerging trend" has its stop at IG moved to +5 once +10, and to +10 once +15 (never
                              backwards; a tighter trail kept) ([emerging_ladder]; trade_manager/manager.py)
  ONE_SIGNAL_ONE_TRADE        on or off (off if left out; owner, 18 November 2026): one trade per rejection
                              candle and direction; the session sweep and New York open reversal under one view at
                              a time (safety/rules.py, rules 9 and 11)
  STRUCTURE_OBSERVE           on or off (off if left out; owner, 6 December 2026): the structural classification
                              recorder (structure_watch/), OBSERVE ONLY: after each new 5-minute candle it records the
                              hourly-structure classification beside the analyser's state, for daily review; nothing in
                              trading reads it
  MARKET_CONTEXT              on or off (off if left out; owner, 8 December 2026): the Market Context
                              (analyser/context.py), the Market Analyser's layered, persistent view of the market,
                              worked out after the market states on every new 5-minute candle, before the trading
                              engine, published for trading (analyser.context.current) and recorded; Phase 1 builds
                              it, the later phases use it in trading decisions
  RANGE_REGIME_TIMING         on or off (off if left out; owner, 8 December 2026: range trading corrections, RT-D1):
                              while the Market Context's regime is RANGING, the 5-minute state table is not applied to
                              the rejection strategies (range trade, level reversal, both bounces, session sweep, New
                              York open reversal, STP structural); the regime's edge rule (A-2) is their permission and
                              the 5-minute state is timing only. Every other regime, and no context, as before. Needs
                              REGIME_ADMISSION
  EDGE_ENTRY                  on or off (off if left out; owner, 8 December 2026: range trading corrections, RT-D2): in a
                              RANGING regime the range trade also enters at the open of the candle after the regime
                              confirms a rejection at a range edge (a buy after the bottom's, a sell after the top's),
                              once per edge test, never sent late, its band checked at the executable price. Needs
                              REGIME_ADMISSION (and RANGE_REGIME_TIMING to pass the 5-minute state table)
  EDGE_REACH                  on or off (off if left out; owner, 8 December 2026: range trading corrections, RT-D3): in a
                              RANGING regime the band of a rejection strategy never ends inside the edge's own reach (the
                              rejection line: the edge zone and the existing 3-pip distance) when the first inner zone
                              lies within it. Not at a journey's destination. Needs REGIME_ADMISSION
  REGIME_ADMISSION            on or off (off if left out; owner, 8 December 2026: market intelligence Phase 4, P4-D1 to
                              P4-D7): every strategy's idea except STP structural's (independent of the programme;
                              owner, 8 December 2026, P4-Q1 superseded) is also checked against the
                              Market Context's market regime: in a confirmed range continuation waits for a confirmed
                              breakout, and a rejection strategy enters only at its boundary (testing or rejected there)
                              inside the band before the first inner zone; the same at a journey's destination; nothing
                              changes in a trend. Needs MARKET_CONTEXT
  REGIME_MANAGEMENT           on or off (off if left out; owner, 8 December 2026: market intelligence Phase 5, P5-D1 to
                              P5-D6): each trade's structural premise, destination and invalidation are recorded at
                              entry from the Market Context, and after each finished candle the trade manager acts on
                              the context's confirmed events: half close and stop to break-even at arrival at the
                              destination, close on rejection there or when the premise is invalidated (existing
                              paths only; only tightens). Not STP structural (its own exits). Needs MARKET_CONTEXT
  REGIME_EXHAUSTION           on or off (off if left out; owner, 8 December 2026: market intelligence Phase 6, P6-D1 to
                              P6-D6): the 4-hour journey gets the journey's confirmed arrival, continuation and
                              rejection; with REGIME_ADMISSION, continuation into the 4-hour journey's destination
                              waits until it continues through; with REGIME_MANAGEMENT, a journey trade with no hourly
                              destination takes the 4-hour one, and a developing reversal against a journey trade in
                              profit moves its stop to break-even. No predictive exhaustion. Needs MARKET_CONTEXT
  TREND_STRATEGIES_INDEPENDENT on or off (off if left out; owner, 9 December 2026: P-TREND-IND, C-1): slow grind, EMA
                              pullback, breakout and Asian range breakout are exempt from the market regime's admission
                              (REGIME_ADMISSION, Phase 4, and REGIME_EXHAUSTION's 4-hour destination, Phase 6) and get
                              no structural premise, so no trade management by REGIME_MANAGEMENT or REGIME_EXHAUSTION
                              (Phases 5 and 6). They keep their own entry rules, the 5-minute state table, the direction
                              rule, their own exits and the account-wide risk, news and trading-hours controls. The
                              range and rejection strategies, the range trading corrections and STP structural are
                              unchanged. Off: exactly as before
  BREAKOUT_AT_BARRIER_REFUSAL on or off (off if left out; owner, 18 December 2026: admission corrections A): with
                              TREND_STRATEGIES_INDEPENDENT, the breakout gets the regime's existing continuation refusal
                              at a journey's destination again (A-3: AT BARRIER and REVERSAL RISK, in the journey's
                              direction); nothing else of the regime's admission, no 4-hour check, no premise
  BREAKOUT_HOURLY_RANGE_SETUP on or off (off if left out; owner's programme: Market Intelligence structure replaces the
                              analyser as the breakout's trigger): the breakout's setup is the Market Context hourly
                              layer's confirmed breakout from its range (ranging -> emerging trend, "breakout
                              confirmed", 2 closes), not the analyser's change; the analyser's state table is not
                              applied to the breakout; everything after the setup unchanged
  SLOW_GRIND_RANGING_REFUSAL  on or off (off if left out; owner, 18 December 2026: admission corrections A): with
                              TREND_STRATEGIES_INDEPENDENT, the slow grind gets the regime's existing refusal in RANGING
                              again (A-1); nothing else of the regime's admission, no 4-hour check, no premise
  REJECTION_ARRIVED_REFUSAL   on or off (off if left out; owner, 18 December 2026: admission corrections B): in AT
                              BARRIER (the journey arrived at its destination) a rejection strategy's idea in the
                              journey's direction is refused as continuation is; against the journey, REVERSAL RISK and
                              every other regime unchanged; never STP structural or the tick strategies
  LEVEL_REVERSAL_CHASE_LIMIT_KEPT on or off (off if left out; owner, 18 December 2026: admission corrections C): a
                              level reversal idea the regime refused as chasing keeps that limit for the same rejection
                              (same direction and level, set-up pierced by then) when the regime changes; a later set-up
                              is new (strategies/level_reversal/chase.py)
  LEVEL_REVERSAL_HOURLY_STRUCTURE on or off (off if left out; owner, 20 December 2026: L1(a), L2(a)): the analyser's
                              state table is not applied to the level reversal in any regime (the regime's admission,
                              B and C still decide); rule 3's "against the trend" for it is the Market Context hourly
                              layer's movement direction (a temporary correction: the trend it corrects), not the
                              5-minute state
  LEVEL_REVERSAL_SIDE_CHECK   on or off (off if left out; owner, 20 December 2026: "Restore the previously approved
                              approach-direction check from commit 51e1960"): a level counts for a sell only if the
                              piercing candle opened at or below it, for a buy only if at or above it
  LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE on or off (off if left out; owner, 20 December 2026): in RANGING, when the range's
                              latest edge event is not at the level reversal's boundary, its own level's zone is
                              positioned by the existing A-2 band instead of being refused
  LEVEL_REVERSAL_OWN_LEVEL_REACH on or off (off if left out; owner, 20 December 2026: "Not approving RT-3 parity yet.
                              Put it on its own switch"): only with LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE: RT-3's reach rule
                              applied to the own level's zone (the band ends at the rejection line when the first inner
                              zone lies within the reach); off: the plain A-2 band
  PLANNER_OBSERVE             on or off (off if left out): the Structural Trade Planner (planner/), OBSERVE ONLY
  STP_OPPORTUNITIES           on or off (OFF if left out; owner, 24 November 2026, OD-01/OD-02/OD-29): STP's tracker
                              keeps several opportunities, each ended only by its own conditions (planner/opportunities.py);
                              observe only by itself
  STP_BIDIRECTIONAL           on or off (OFF if left out; OD-06/OD-16/OD-17): STP proposes one opportunity per direction
                              per hourly re-plan, the 4-hour direction and condition recorded as context only
  STP_AUTHORISES_ENTRIES      on or off (OFF if left out; OD-03/OD-29): the hourly bounce, 5m bounce and level reversal
                              trade only at a live STP opportunity in their direction (stp/authorise.py); refuses every
                              gated idea unless STP_OPPORTUNITIES and STP_BIDIRECTIONAL are also on
  EMA_PULLBACK_TRADING_HOURS  on or off (off if left out; owner, 21 November 2026): new EMA pullback trades only
                              within the trading hours NEW_TRADES_FROM to NEW_TRADES_UNTIL (UK clock), as the other
                              strategies, and every open EMA pullback trade closed at hours.close_all_trades_at (20:30)
                              UK every day, not only on Friday; the 21:55-22:15 rollover pause stays as it is
  EMA_PULLBACK_TP100_LOCK     on or off (off if left out; owner, 6 December 2026): an EMA pullback whose take profit is
                              TAKE_PROFIT_PIPS (100: a big-news day or a trend day in its direction) gets the slow
                              grind's profit lock (slow_grind.lock_from_pips 15, lock_at_pips 10): once 15 pips up,
                              closed if price comes back to 10 pips up; its 100 take profit stays (strategies/common.py
                              profit_lock)
  EMA_PULLBACK_ONE_AT_A_TIME  on or off (off if left out; owner, 21 November 2026): while an EMA pullback trade is
                              open, no other EMA pullback trade opens (limits.max_open_trades_per_strategy, 1, as the
                              other strategies); setups still form and are logged; a skipped one is logged as refused
  EMA_PULLBACK_TREND_ONLY     on or off (off if left out; owner, 25 November 2026): the EMA pullback opens only when the
                              analyser says "trend" in the trade's direction; "emerging trend" no longer allows it
                              (strategies/common.py, allowed)
  EMA_PULLBACK_SLOPE_DIRECTION on or off (off if left out; owner, 25 November 2026): step 0's 3-hour slope check also
                              checks direction: each hourly 8/13/20 EMA higher than ema_pullback.hourly_slope_candles
                              (3) hourly candles before for a buy, lower for a sell; the size check unchanged
                              (strategies/ema_pullback/strategy.py, HourlyTrendReader)
  EMA_PULLBACK_RECHECK_AT_OPEN on or off (off if left out; owner, 25 November 2026): the full hourly check (step 0) is
                              run again when the entry price is reached, not only at the touch candle; if it fails
                              the setup is cancelled (strategies/ema_pullback/strategy.py, EmaPullback)
  EMA_PULLBACK_INTRABAR       on or off (off if left out; owner, 17 December 2026, design 02f8fc9 approved "with both
                              safeguards"): the EMA pullback is driven by every live tick: the first tick at or
                              beyond the 5-minute 8 EMA arms a setup at once (once per candle and direction), the first
                              tick reaching its entry opens it (the touch candle included), 20 minutes from the touch
                              tick; refused when the triggering tick is over 3 s old or over 2 pips beyond the entry
                              (strategies/ema_pullback/strategy.py, EmaPullback.on_tick; trading/engine.py, on_tick)
  EMA_PULLBACK_CANCEL_ON_EMA21_CROSS on or off (off if left out; owner, 17 December 2026): a waiting EMA pullback
                              setup is cancelled as soon as the price trades beyond the 5-minute 21 EMA against it
                              (below for a buy, above for a sell), live on the price, not at a candle's close; a
                              setup whose entry the price reached first still opens (strategies/ema_pullback/
                              strategy.py, EmaPullback.on_live_price; trading/engine.py, live entries)
  EMA_PULLBACK_ENTRY_PULLBACK_CANDLE on or off (off if left out; owner, 25 November 2026): the EMA pullback's entry is
                              when a later candle trades beyond the touch candle (above its high for a buy, below its
                              low for a sell), in place of 3 pips beyond the last 5 candles' high or low
                              (strategies/ema_pullback/strategy.py)
  ANALYSER_TREND_HOLDS_TO_100EMA on or off (off if left out; owner, 25 November 2026): an emerging trend that started
                              from a breakout is cancelled only by one close back past the 5-minute 100 EMA (above it
                              for a down trend, below it for an up trend), not by 2 closes back inside the Bollinger
                              bands; the level-rejection cancel is unchanged (analyser/states.py)
  EMA_PULLBACK_NO_HOURLY_GAP_MIN on or off (off if left out; owner, 25 November 2026): the EMA pullback's hourly
                              check (step 0) ignores the minimum gaps between the hourly EMAs (ema_pullback.
                              hourly_min_gap_fast_mid_pips, hourly_min_gap_mid_slow_pips); order, 1-hour direction and
                              3-hour slope unchanged (strategies/ema_pullback/strategy.py)
  EMA_PULLBACK_NO_R3_S3       on or off (off if left out; owner, 25 November 2026): no new EMA pullback buy when the
                              entry price is at or above the day's R3, no new sell at or below the day's S3 (the
                              bot's daily pivot levels; strategies/entry_filters.py)
  BOUNCE_ONLY_NEAR_TIMES      on or off (off if left out): while on, a Bollinger bounce opens only within
                              bounce.near_times_within_minutes (60) of bounce.near_times (10:00, 14:00,
                              16:00 UK) in settings.toml
  STRATEGY_RANGE_TRADE        on or off
  STRATEGY_BREAKOUT           on or off (never on while breakout.stop_loss_pips or
                              breakout.take_profit_pips is 0)
  STRATEGY_LEVEL_REVERSAL     on or off
  STRATEGY_ASIAN_RANGE_BREAKOUT    on or off (owner, 16 November 2026)
  STRATEGY_SESSION_SWEEP           on or off (owner, 16 November 2026)
  STRATEGY_NEW_YORK_OPEN_REVERSAL  on or off (owner, 16 November 2026)
  TRADING                     the master switch, on or off: while off everything runs and is
                              recorded, but no order is ever sent to IG
  STOP_LOSS_PIPS              the stop loss sent with every trade, in pips (whole, 1 to 100),
                              for every strategy except the EMA pullback
  STOP_LOSS_PIPS_EMA_PULLBACK the EMA pullback's stop loss, in pips (whole, 1 to 100)
  TAKE_PROFIT_PIPS            the take profit sent to IG with every trade, in pips
                              (whole, 1 to 1000); the bot may close earlier itself

Everything else is in config/settings.toml. Only these keys are read here:
the secrets in the same file are never looked at, printed or put in a message.
Each switch is documented in docs/SETTINGS.md (a test checks that).
"""

from __future__ import annotations

import re
from datetime import time
from pathlib import Path
from typing import Any, Callable

from config.env_file import parse

SWITCHES_SECTION = "switches"


def _pairs(v: str) -> tuple[str, ...]:
    names = [x.strip() for x in v.split(",")] if v.strip() else []
    if not names:
        raise ValueError("must name at least one pair, e.g. GBPUSD")
    for n in names:
        if not re.fullmatch(r"[A-Z]{6}", n):
            raise ValueError(f"{n!r} is not a pair name like GBPUSD")
    if len(set(names)) != len(names):
        raise ValueError("pairs must not repeat")
    return tuple(names)


def _time(v: str) -> time:
    m = re.fullmatch(r"(\d\d):(\d\d)", v.strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError(f'must be a UK time written "HH:MM", got {v!r}')
    return time(int(m.group(1)), int(m.group(2)))


def _pips(minimum: int, maximum: int) -> Callable[[str], int]:
    def check(v: str) -> int:
        if not re.fullmatch(r"\d+", v.strip()):
            raise ValueError(f"must be a whole number of pips, got {v!r}")
        n = int(v.strip())
        if not minimum <= n <= maximum:
            raise ValueError(f"must be between {minimum} and {maximum} pips, got {n}")
        return n
    return check


def _stake(minimum: int, maximum: int) -> Callable[[str], int]:
    def check(v: str) -> int:
        if not re.fullmatch(r"\d+", v.strip()):
            raise ValueError(f"must be a whole number of pounds a pip, got {v!r}")
        n = int(v.strip())
        if not minimum <= n <= maximum:
            raise ValueError(f"must be between {minimum} and {maximum} pounds a pip, got {n}")
        return n
    return check


def _on_off(v: str) -> bool:
    if v.strip().lower() not in ("on", "off"):
        raise ValueError(f"must be on or off, got {v!r}")
    return v.strip().lower() == "on"


def _opposite_rule(v: str) -> str:
    if v.strip().lower() not in ("off", "all", "stp", "pma"):
        raise ValueError(f"must be off, all, stp or pma, got {v!r}")
    return v.strip().lower()


# .env key -> (name in settings.switches, check)
SWITCHES: dict[str, tuple[str, Callable[[str], Any]]] = {
    "V115_ENTRY_POLICY": ("v115_entry_policy", _on_off),
    "STRATEGY_SPECIFIC_MANAGEMENT": ("strategy_specific_management", _on_off),
    "PAIRS_ON": ("pairs_on", _pairs),
    "NEW_TRADES_FROM": ("new_trades_from", _time),
    "NEW_TRADES_UNTIL": ("new_trades_until", _time),
    "STRATEGY_SLOW_GRIND": ("slow_grind", _on_off),
    "STRATEGY_EMA_PULLBACK": ("ema_pullback", _on_off),
    "STRATEGY_BOLLINGER_BOUNCE": ("bollinger_bounce", _on_off),
    "STRATEGY_BOLLINGER_BOUNCE_5M": ("bollinger_bounce_5m", _on_off),
    "BOUNCE_ONLY_NEAR_TIMES": ("bounce_only_near_times", _on_off),
    "PLANNER_OBSERVE": ("planner_observe", _on_off),
    "STRUCTURE_OBSERVE": ("structure_observe", _on_off),
    "MARKET_CONTEXT": ("market_context", _on_off),
    "RANGE_REGIME_TIMING": ("range_regime_timing", _on_off),
    "EDGE_ENTRY": ("edge_entry", _on_off),
    "EDGE_REACH": ("edge_reach", _on_off),
    "REGIME_ADMISSION": ("regime_admission", _on_off),
    "REGIME_MANAGEMENT": ("regime_management", _on_off),
    "REGIME_EXHAUSTION": ("regime_exhaustion", _on_off),
    "TREND_STRATEGIES_INDEPENDENT": ("trend_strategies_independent", _on_off),
    "BREAKOUT_AT_BARRIER_REFUSAL": ("breakout_at_barrier_refusal", _on_off),
    "BREAKOUT_HOURLY_RANGE_SETUP": ("breakout_hourly_range_setup", _on_off),
    "SLOW_GRIND_RANGING_REFUSAL": ("slow_grind_ranging_refusal", _on_off),
    "REJECTION_ARRIVED_REFUSAL": ("rejection_arrived_refusal", _on_off),
    "LEVEL_REVERSAL_CHASE_LIMIT_KEPT": ("level_reversal_chase_limit_kept", _on_off),
    "LEVEL_REVERSAL_HOURLY_STRUCTURE": ("level_reversal_hourly_structure", _on_off),
    "LEVEL_REVERSAL_SIDE_CHECK": ("level_reversal_side_check", _on_off),
    "LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE": ("level_reversal_own_level_in_range", _on_off),
    "LEVEL_REVERSAL_OWN_LEVEL_REACH": ("level_reversal_own_level_reach", _on_off),
    "STP_OPPORTUNITIES": ("stp_opportunities", _on_off),
    "STP_BIDIRECTIONAL": ("stp_bidirectional", _on_off),
    "STP_AUTHORISES_ENTRIES": ("stp_authorises_entries", _on_off),
    "ONE_SIGNAL_ONE_TRADE": ("one_signal_one_trade", _on_off),
    "PULLBACK_ENTRY": ("pullback_entry", _on_off),
    "EMA_PULLBACK_TRADING_HOURS": ("ema_pullback_trading_hours", _on_off),
    "EMA_PULLBACK_ONE_AT_A_TIME": ("ema_pullback_one_at_a_time", _on_off),
    "EMA_PULLBACK_TP100_LOCK": ("ema_pullback_tp100_lock", _on_off),
    "EMA_PULLBACK_TREND_ONLY": ("ema_pullback_trend_only", _on_off),
    "EMA_PULLBACK_SLOPE_DIRECTION": ("ema_pullback_slope_direction", _on_off),
    "EMA_PULLBACK_RECHECK_AT_OPEN": ("ema_pullback_recheck_at_open", _on_off),
    "EMA_PULLBACK_NO_R3_S3": ("ema_pullback_no_r3_s3", _on_off),
    "EMA_PULLBACK_ENTRY_PULLBACK_CANDLE": ("ema_pullback_entry_pullback_candle", _on_off),
    "EMA_PULLBACK_CANCEL_ON_EMA21_CROSS": ("ema_pullback_cancel_on_ema21_cross", _on_off),
    "EMA_PULLBACK_INTRABAR": ("ema_pullback_intrabar", _on_off),
    "ANALYSER_TREND_HOLDS_TO_100EMA": ("analyser_trend_holds_to_100ema", _on_off),
    "EMA_PULLBACK_NO_HOURLY_GAP_MIN": ("ema_pullback_no_hourly_gap_min", _on_off),
    "HOURLY_CONTEXT": ("hourly_context", _on_off),
    "ENTRY_NEAR_EMA8": ("entry_near_ema8", _on_off),
    "RSI_STRETCH": ("rsi_stretch", _on_off),
    "TREND_DAY_RSI_OFF": ("trend_day_rsi_off", _on_off),
    "EMERGING_LADDER": ("emerging_ladder", _on_off),
    "COUNTER_TREND_TIRING": ("counter_trend_tiring", _on_off),
    "COUNTER_TREND_EMERGING": ("counter_trend_emerging", _on_off),
    "TREND_ENDS_IN_CONSOLIDATION": ("trend_ends_in_consolidation", _on_off),
    "ANALYSER_CONSOLIDATION_FIRST": ("analyser_consolidation_first", _on_off),
    "ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT": ("analyser_consolidation_ends_on_breakout", _on_off),
    "ANALYSER_SLOW_TREND": ("analyser_slow_trend", _on_off),
    "ANALYSER_SLOW_TREND_FAILED_EXTENSION": ("analyser_slow_trend_failed_extension", _on_off),
    "ANALYSER_POST_EXHAUSTION_CONSOLIDATION": ("analyser_post_exhaustion_consolidation", _on_off),
    "ANALYSER_PIVOT_TREND": ("analyser_pivot_trend", _on_off),
    "ANALYSER_TREND_PROOF_ONE_WAY": ("analyser_trend_proof_one_way", _on_off),
    "ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL": ("analyser_trend_proof_one_way_provisional", _on_off),
    "STP_KEEPS_CONSOLIDATION": ("stp_keeps_consolidation", _on_off),
    "OPPOSITE_POSITION_RULE": ("opposite_position_rule", _opposite_rule),
    "COUNTER_TREND_HOURLY_CONFIRMED": ("counter_trend_hourly_confirmed", _on_off),
    "STRATEGY_RANGE_TRADE": ("range_trade", _on_off),
    "STRATEGY_BREAKOUT": ("breakout", _on_off),
    "STRATEGY_LEVEL_REVERSAL": ("level_reversal", _on_off),
    "STRATEGY_ASIAN_RANGE_BREAKOUT": ("asian_range_breakout", _on_off),
    "STRATEGY_SESSION_SWEEP": ("session_sweep", _on_off),
    "STRATEGY_NEW_YORK_OPEN_REVERSAL": ("new_york_open_reversal", _on_off),
    "STRATEGY_STP_STRUCTURAL": ("stp_structural", _on_off),
    "STRATEGY_LSR": ("lsr", _on_off),
    "STRATEGY_MOMENTUM": ("momentum", _on_off),
    "STP_SPREAD_AWARE_EXITS": ("stp_spread_aware_exits", _on_off),
    "STP_EXACT_DESTINATION": ("stp_exact_destination", _on_off),
    "STP_STRUCTURAL_ZONE_ENTRY": ("stp_structural_zone_entry", _on_off),
    "STP_ZONE_ENTRY_BOLLINGER_EXCEPTION": ("stp_zone_entry_bollinger_exception", _on_off),
    "STP_ZONE_ENTRY_VISIT_DEPARTURE": ("stp_zone_entry_visit_departure", _on_off),
    "STP_MINIMUM_ZONE_WIDTH": ("stp_minimum_zone_width", _on_off),
    "STP_OBSERVED_EXTREME_REFERENCE": ("stp_observed_extreme_reference", _on_off),
    "STP_PROJECTED_INTERMEDIATE": ("stp_projected_intermediate", _on_off),
    "STP_TDST_STOP": ("stp_tdst_stop", _on_off),
    "STP_DEMARK_EVIDENCE": ("stp_demark_evidence", _on_off),
    "STP_DEMARK_RISK_EXIT": ("stp_demark_risk_exit", _on_off),
    "STP_DEMARK_CORRECTIVE_AUTHORISATION": ("stp_demark_corrective_authorisation", _on_off),
    "STP_DEMARK_TURN_CONFIRMATION": ("stp_demark_turn_confirmation", _on_off),
    "STP_PROJECTION_ZONES": ("stp_projection_zones", _on_off),
    "STP_PROJECTED_DESTINATIONS": ("stp_projected_destinations", _on_off),
    "STP_INTRA_HOUR_PLANNING": ("stp_intra_hour_planning", _on_off),
    "STP_NO_REISSUE_AFTER_DESTINATION": ("stp_no_reissue_after_destination", _on_off),
    "STP_ONE_ENTRY_PER_PHYSICAL_VISIT": ("stp_one_entry_per_physical_visit", _on_off),
    "STP_ROLLOVER_AFTER_DAILY_CANDLE": ("stp_rollover_after_daily_candle", _on_off),
    "STP_FIRST_DIRECTION_ONLY": ("stp_first_direction_only", _on_off),
    "BOLLINGER_BOUNCE_PLANNER_ZONES": ("bollinger_bounce_planner_zones", _on_off),
    "LEVEL_REVERSAL_PLANNER_ZONES": ("level_reversal_planner_zones", _on_off),
    "COUNTER_TREND_ROOM_CHECK": ("counter_trend_room_check", _on_off),
    "STP_SEQUENTIAL_MOVEMENT": ("stp_sequential_movement", _on_off),
    "STP_SEQUENTIAL_FAILED_PASSAGE": ("stp_sequential_failed_passage", _on_off),
    "MOMENTUM_NEWS_NO_OPENS": ("momentum_news_no_opens", _on_off),
    "EMERGING_LADDER_EXCLUDES_EMA_PULLBACK": ("emerging_ladder_excludes_ema_pullback", _on_off),
    "RANGE_TRADE_NO_ANALYSER_LEVEL_CLOSE": ("range_trade_no_analyser_level_close", _on_off),
    "RANGE_TRADE_NO_EMERGING_LADDER": ("range_trade_no_emerging_ladder", _on_off),
    "OPPORTUNITY_RECORDING": ("opportunity_recording", _on_off),
    "PROSPECTIVE_RECORD_EMA_PULLBACK": ("prospective_record_ema_pullback", _on_off),
    "PROSPECTIVE_RECORD_BREAKOUT": ("prospective_record_breakout", _on_off),
    "PROSPECTIVE_RECORD_SLOW_GRIND": ("prospective_record_slow_grind", _on_off),
    "PROSPECTIVE_RECORD_LEVEL_REVERSAL": ("prospective_record_level_reversal", _on_off),
    "PROSPECTIVE_RECORD_RANGE_TRADE": ("prospective_record_range_trade", _on_off),
    "PROSPECTIVE_RECORD_MOMENTUM": ("prospective_record_momentum", _on_off),
    "PROSPECTIVE_RECORD_LSR": ("prospective_record_lsr", _on_off),
    "PROSPECTIVE_RECORD_STP_STRUCTURAL": ("prospective_record_stp_structural", _on_off),
    "MARKET_ASSESSMENT_PUBLISH": ("market_assessment_publish", _on_off),
    "PMA_VALIDATION_SLOW_GRIND": ("pma_validation_slow_grind", _on_off),
    "PMA_VALIDATION_RANGE_TRADE": ("pma_validation_range_trade", _on_off),
    "PMA_VALIDATION_BREAKOUT": ("pma_validation_breakout", _on_off),
    "PMA_VALIDATION_LEVEL_REVERSAL": ("pma_validation_level_reversal", _on_off),
    "PMA_DIRECTIONAL_ASSESSMENT": ("pma_directional_assessment", _on_off),
    "PMA_DIRECTIONAL_VALIDATION": ("pma_directional_validation", _on_off),
    "STRUCTURAL_OPPORTUNITY_RECORD": ("structural_opportunity_record", _on_off),
    "STP_SINGLE_TARGET_PROTECTION": ("stp_single_target_protection", _on_off),
    "STP_BREAK_EVEN_STEPPING": ("stp_break_even_stepping", _on_off),
    "TRADING": ("trading", _on_off),
    "STOP_LOSS_PIPS": ("stop_loss_pips", _pips(1, 100)),
    "STOP_LOSS_PIPS_EMA_PULLBACK": ("stop_loss_pips_ema_pullback", _pips(1, 100)),
    "TAKE_PROFIT_PIPS": ("take_profit_pips", _pips(1, 1000)),
    # The initial stake, stops and take profits and the daily close (owner, 23 December 2026): numeric values, not
    # switches. Required, with no fallback; load_settings puts each into the settings section named before the dot, so
    # every consumer reads settings.<section>.<name> as before.
    "SIZE_GBP_PER_PIP": ("trade.size_gbp_per_pip", _stake(1, 1000)),
    "CLOSE_ALL_TRADES_AT": ("hours.close_all_trades_at", _time),
    "TAKE_PROFIT_PIPS_EMA_PULLBACK": ("ema_pullback.take_profit_pips", _pips(1, 1000)),
    "STOP_LOSS_PIPS_SLOW_GRIND": ("slow_grind.stop_loss_pips", _pips(1, 100)),
    "TAKE_PROFIT_PIPS_SLOW_GRIND": ("slow_grind.take_profit_pips", _pips(1, 1000)),
    "STOP_LOSS_PIPS_BREAKOUT": ("breakout.stop_loss_pips", _pips(1, 100)),
    "TAKE_PROFIT_PIPS_BREAKOUT": ("breakout.take_profit_pips", _pips(1, 1000)),
    "STOP_LOSS_PIPS_ASIAN_RANGE_BREAKOUT": ("asian_range_breakout.stop_loss_pips", _pips(1, 100)),
    "STOP_LOSS_PIPS_NEW_YORK_OPEN_REVERSAL": ("new_york_open_reversal.stop_loss_pips", _pips(1, 100)),
    "MIN_STOP_PIPS_SESSION_SWEEP": ("session_sweep.min_stop_pips", _pips(1, 100)),
    "STOP_BEYOND_FURTHEST_PIPS_SESSION_SWEEP": ("session_sweep.stop_beyond_furthest_pips", _pips(1, 100)),
    "STOP_BEYOND_FURTHEST_PIPS_LEVEL_REVERSAL": ("level_reversal.stop_beyond_furthest_pips", _pips(1, 100)),
    "TAKE_PROFIT_PIPS_LEVEL_REVERSAL": ("level_reversal.take_profit_pips", _pips(1, 1000)),
    "STOP_LOSS_PIPS_LSR": ("lsr.initial_stop_pips", _pips(1, 100)),
    "INITIAL_TRAIL_PIPS_MOMENTUM": ("momentum.initial_trail_pips", _pips(1, 100)),
}

# Switches that may be left out of .env, and their value then (owner, 15 November 2026: both off by default).
# Restoration of Step 3 (owner, 6 December 2026): every trading restriction added after Step 3 is OFF if left out;
# the comments below say when each was added.
OPTIONAL: dict[str, str] = {"V115_ENTRY_POLICY": "off", "STRATEGY_SPECIFIC_MANAGEMENT": "off", "BOUNCE_ONLY_NEAR_TIMES": "off", "PLANNER_OBSERVE": "off", "ONE_SIGNAL_ONE_TRADE": "off",
                            # the structural classification recorder, observe only (owner, 6 December 2026)
                            "STRUCTURE_OBSERVE": "off",
                            # the Market Context, Phase 1 of the market intelligence roadmap (owner, 8 December 2026)
                            "MARKET_CONTEXT": "off",
                            # the range trading corrections RT-1, RT-2, RT-3 (owner, 8 December 2026)
                            "RANGE_REGIME_TIMING": "off", "EDGE_ENTRY": "off", "EDGE_REACH": "off",
                            # strategy admission by the market regime, Phase 4 (owner, 8 December 2026)
                            "REGIME_ADMISSION": "off",
                            # trade management by structure, Phase 5 (owner, 8 December 2026)
                            "REGIME_MANAGEMENT": "off",
                            # exhaustion and reversal by confirmed structure, Phase 6 (owner, 8 December 2026)
                            "REGIME_EXHAUSTION": "off",
                            # the trend strategies exempt from the regime's admission and management (owner, 9
                            # December 2026: P-TREND-IND, C-1)
                            "TREND_STRATEGIES_INDEPENDENT": "off",
                            # admission corrections A, B, C (owner, 18 December 2026): each off if left out
                            "BREAKOUT_AT_BARRIER_REFUSAL": "off", "SLOW_GRIND_RANGING_REFUSAL": "off",
                            "REJECTION_ARRIVED_REFUSAL": "off", "LEVEL_REVERSAL_CHASE_LIMIT_KEPT": "off",
                            # the breakout's setup from the hourly layer's range breakout: off if left out
                            "BREAKOUT_HOURLY_RANGE_SETUP": "off",
                            # the level reversal's recovery (owner, 20 December 2026): each off if left out
                            "LEVEL_REVERSAL_HOURLY_STRUCTURE": "off", "LEVEL_REVERSAL_SIDE_CHECK": "off",
                            "LEVEL_REVERSAL_OWN_LEVEL_IN_RANGE": "off", "LEVEL_REVERSAL_OWN_LEVEL_REACH": "off",
                            # the breakout's and Asian range breakout's pullback entry (owner, 19 November 2026): ON
                            "PULLBACK_ENTRY": "off",
                            "EMA_PULLBACK_TRADING_HOURS": "off", "EMA_PULLBACK_ONE_AT_A_TIME": "off",
                            # the slow grind's lock on an EMA pullback with take profit 100 (owner, 6 December 2026)
                            "EMA_PULLBACK_TP100_LOCK": "off",
                            # the EMA pullback's trend rules (owner, 25 November 2026): all OFF
                            "EMA_PULLBACK_TREND_ONLY": "off", "EMA_PULLBACK_SLOPE_DIRECTION": "off",
                            "EMA_PULLBACK_RECHECK_AT_OPEN": "off", "EMA_PULLBACK_NO_R3_S3": "off",
                            # the EMA pullback's entry and the breakout emerging trend's cancel (owner, 25 November
                            # 2026): both OFF
                            "EMA_PULLBACK_ENTRY_PULLBACK_CANDLE": "off", "ANALYSER_TREND_HOLDS_TO_100EMA": "off",
                            # the EMA pullback's hourly gap minimums not checked (owner, 25 November 2026): OFF
                            "EMA_PULLBACK_NO_HOURLY_GAP_MIN": "off",
                            # the entry filters (owner, 21 November 2026): rule 1 ON; rule 2 OFF, replaced by
                            # rule 2b (RSI_STRETCH) ON, with the slow-grind trend day (TREND_DAY_RSI_OFF) ON
                            "HOURLY_CONTEXT": "off", "ENTRY_NEAR_EMA8": "off", "RSI_STRETCH": "off",
                            "TREND_DAY_RSI_OFF": "off",
                            # Johnny's exit for emerging-trend trades (owner, 21 November 2026): ON
                            "EMERGING_LADDER": "off",
                            # rule 3, counter-trend tiring (owner, 23 November 2026): ON
                            "COUNTER_TREND_TIRING": "off",
                            # rule 3: also in an emerging trend; the hourly must have confirmed the trend (owner,
                            # 24 November 2026): ON
                            "COUNTER_TREND_EMERGING": "off", "COUNTER_TREND_HOURLY_CONFIRMED": "off",
                            # a trend ends only in consolidation (owner, 24 November 2026): ON
                            "TREND_ENDS_IN_CONSOLIDATION": "off",
                            # P1, P2 and P3 of the regime investigation (owner, 3 December 2026): all OFF
                            "ANALYSER_CONSOLIDATION_FIRST": "off", "ANALYSER_CONSOLIDATION_ENDS_ON_BREAKOUT": "off",
                            # slow trend recognition, ST-1/ST-2 (owner, 9 December 2026)
                            "ANALYSER_SLOW_TREND": "off",
                            # exhaustion P-2 (owner, 15 December 2026): OFF until the owner activates it
                            "ANALYSER_SLOW_TREND_FAILED_EXTENSION": "off",
                            # post-exhaustion consolidation, PEC (owner, 15 December 2026): OFF until activated
                            "ANALYSER_POST_EXHAUSTION_CONSOLIDATION": "off",
                            # Johnny's pivot rule and the one-way trend proof (11 December 2026): fixes 5 and 6, OFF
                            "ANALYSER_PIVOT_TREND": "off", "ANALYSER_TREND_PROOF_ONE_WAY": "off",
                            # one-way trend proof, option B (owner, 16 December 2026): OFF until activated
                            "ANALYSER_TREND_PROOF_ONE_WAY_PROVISIONAL": "off",
                            "STP_KEEPS_CONSOLIDATION": "off",
                            # opposite-position research, options A ("all") and B ("stp") (3 December 2026): OFF
                            "OPPOSITE_POSITION_RULE": "off",
                            # the STP strategy integration (owner, 24 November 2026, OD-29): all OFF until the
                            # owner's separate activation approval
                            "STP_OPPORTUNITIES": "off", "STP_BIDIRECTIONAL": "off", "STP_AUTHORISES_ENTRIES": "off",
                            # STP as an independent strategy (owner, 7 December 2026; design revision 3): OFF until
                            # the owner switches it on
                            "STRATEGY_STP_STRUCTURAL": "off",
                            # the tick strategies LSR and Momentum (owner, 11 December 2026): OFF until switched on
                            "STRATEGY_LSR": "off", "STRATEGY_MOMENTUM": "off",
                            # STP structural's exit corrections (owner, 9 December 2026: D-1 to D-8): all OFF
                            "STP_SPREAD_AWARE_EXITS": "off", "STP_SINGLE_TARGET_PROTECTION": "off",
                            "STP_BREAK_EVEN_STEPPING": "off",
                            # STP's exact destination (owner, 14 December 2026: defect register D6): OFF
                            "STP_EXACT_DESTINATION": "off",
                            # STP structural's direct zone entry (owner, 14 December 2026: executor redesign): OFF
                            "STP_STRUCTURAL_ZONE_ENTRY": "off",
                            "STP_ZONE_ENTRY_BOLLINGER_EXCEPTION": "off",
                            "STP_ZONE_ENTRY_VISIT_DEPARTURE": "off",
                            "STP_MINIMUM_ZONE_WIDTH": "off",
                            "STP_OBSERVED_EXTREME_REFERENCE": "off",
                            # the STP projection techniques (owner, 16 December 2026: design 082760d): OFF
                            "STP_PROJECTED_INTERMEDIATE": "off",
                            "STP_TDST_STOP": "off",
                            "STP_DEMARK_EVIDENCE": "off",
                            "STP_DEMARK_RISK_EXIT": "off",
                            "STP_DEMARK_CORRECTIVE_AUTHORISATION": "off",
                            "STP_DEMARK_TURN_CONFIRMATION": "off",
                            "STP_PROJECTION_ZONES": "off",
                            "STP_PROJECTED_DESTINATIONS": "off",
                            # STP planning cadence and visit corrections (owner, 18 December 2026): OFF
                            "STP_INTRA_HOUR_PLANNING": "off",
                            "STP_NO_REISSUE_AFTER_DESTINATION": "off",
                            "STP_ONE_ENTRY_PER_PHYSICAL_VISIT": "off",
                            "STP_ROLLOVER_AFTER_DAILY_CANDLE": "off",
                            # STP sequential structural movement (owner, 18 December 2026: ID-1..ID-5): OFF
                            "STP_SEQUENTIAL_MOVEMENT": "off",
                            "STP_SEQUENTIAL_FAILED_PASSAGE": "off",
                            # STP structural in the first direction only; the hourly bounce only at planner zones; the
                            # planner's zones as extra level reversal levels (owner, 23 December 2026): all OFF
                            "STP_FIRST_DIRECTION_ONLY": "off",
                            "BOLLINGER_BOUNCE_PLANNER_ZONES": "off",
                            "LEVEL_REVERSAL_PLANNER_ZONES": "off",
                            "COUNTER_TREND_ROOM_CHECK": "off",
                            # the EMA pullback's immediate cancel on an adverse 21 EMA crossing (owner, 17 December
                            # 2026): OFF
                            "EMA_PULLBACK_CANCEL_ON_EMA21_CROSS": "off",
                            # the EMA pullback's intrabar touch, arming and tick entry (owner, 17 December 2026): OFF
                            "EMA_PULLBACK_INTRABAR": "off",
                            # Momentum's big-news no-opens window (owner, 15 December 2026: D-18 (b) opens only): OFF
                            "MOMENTUM_NEWS_NO_OPENS": "off",
                            # the EMA pullback left out of the emerging-trend ladder (owner, 15 December 2026: PR-2): OFF
                            "EMERGING_LADDER_EXCLUDES_EMA_PULLBACK": "off",
                            # the range trade not closed on the analyser watcher's level rejection, and left out of the
                            # emerging-trend ladder (owner, 21 December 2026: R2, R3): both OFF
                            "RANGE_TRADE_NO_ANALYSER_LEVEL_CLOSE": "off",
                            "RANGE_TRADE_NO_EMERGING_LADDER": "off",
                            # O-1, the opportunity recorded on ideas and trades, recording only (owner, 15 December
                            # 2026): OFF
                            "OPPORTUNITY_RECORDING": "off",
                            # the prospective-movement record and the PMA's reading on each strategy's ideas and
                            # trades, recording only (owner, 20 December 2026: F-14..F-17, P6-D3 level 1): all OFF
                            "PROSPECTIVE_RECORD_EMA_PULLBACK": "off",
                            "PROSPECTIVE_RECORD_BREAKOUT": "off",
                            "PROSPECTIVE_RECORD_SLOW_GRIND": "off",
                            "PROSPECTIVE_RECORD_LEVEL_REVERSAL": "off",
                            "PROSPECTIVE_RECORD_RANGE_TRADE": "off",
                            "PROSPECTIVE_RECORD_MOMENTUM": "off",
                            "PROSPECTIVE_RECORD_LSR": "off",
                            "PROSPECTIVE_RECORD_STP_STRUCTURAL": "off",
                            # the dashboard's market-assessment files, display only (owner, 21 December 2026): OFF
                            "MARKET_ASSESSMENT_PUBLISH": "off",
                            "PMA_VALIDATION_SLOW_GRIND": "off", "PMA_VALIDATION_RANGE_TRADE": "off",
                            "PMA_VALIDATION_BREAKOUT": "off", "PMA_VALIDATION_LEVEL_REVERSAL": "off",
                            # the PMA's directional assessment, P1-P6 (owner, 21 December 2026): OFF
                            "PMA_DIRECTIONAL_ASSESSMENT": "off", "PMA_DIRECTIONAL_VALIDATION": "off",
                            # the structural opportunity assessment, O1 record only (owner, 21 December 2026): OFF
                            "STRUCTURAL_OPPORTUNITY_RECORD": "off"}


def read_switches(path: Path) -> tuple[dict[str, Any], list[str]]:
    """The checked switches, and a list of problems (empty if all is well)."""
    try:
        values = parse(Path(path).read_text())
    except FileNotFoundError:
        return {}, [f"The file {path} does not exist (it holds the switches)."]
    except PermissionError:
        return {}, [f"The file {path} cannot be read (it holds the switches)."]
    out: dict[str, Any] = {}
    problems: list[str] = []
    for key, (name, check) in SWITCHES.items():
        if key not in values and key in OPTIONAL:
            out[name] = check(OPTIONAL[key])
            continue
        if key not in values:
            problems.append(f"Missing switch {key} in {path}.")
            continue
        try:
            out[name] = check(values[key])
        except ValueError as e:
            problems.append(f"Invalid switch {key} in {path}: {e}.")
    return out, problems
