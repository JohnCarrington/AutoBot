# AutoBot movement foundation — implementation design and isolated first build
18 December 2026. Research-only package, not a production branch. No strategy, admission, stake, broker, service or switch changes. No trade replay or profit calculations.

## 1. Architecture decision

Retain the existing Market Context as the factual read model. **Do not build another governing component or restore the final NMS authority.** Separate three parallel structural descriptions (4H, 1H, M5) from the shared incoming price. Each timeframe has its own origin, directional evidence, protected reference, movement extent, retracement and relevant boundaries. The timeframe sets the scale of structural evidence; price updates its relationship to that evidence as soon as it is observed. Strategy code owns its original premise and trade cycle, not Market Analyser.

A bullish H4, bearish H1 and bullish M5 may be coherent. No majority vote, score, directional inheritance, compulsory alignment, exhaustion veto or new watch state. The existing H1 and H4 structural rules and STP's planner/executor decisions remain untouched pending separate approval.

## 2. Source-grounded build map

Repository inspected: AutoBot ancestor a81e9ce; exact live efc7754 was not accessible. Reconcile live source and enabled settings on the server before wiring anything.

| Existing machinery | Verified implementation | Proposed treatment |
|---|---|---|
| Completed prices | prices/model.py stores separate IG buy/offer and sell/bid OHLC and ticks; prices/store.py retains original data and can rebuild incomplete higher timeframe candles | Reuse configured chart price side and points-per-pip; preserve both broker sides; never infer OHLC tick order. |
| 4H structural reference | planner/structure.py: swings, dominant_structure; each Swing has candle_utc and known_utc. analyser/context.py H4Layer stores structure, swing, move and invalidation. | Keep the official structural evidence, including sweep and transitional/neutral outcomes. Use its actual availability time, even when the pivot was earlier. |
| 4H journey | analyser/journey.py: H4JourneyLayer, H4JourneyTracker; the latter already tracks destinations on M5 updates under REGIME_EXHAUSTION | Reuse origin, direction, destination and confirmed events where available. Expose observations even between H4 closes. Do not enable that feature switch or change its admission effect. |
| H1 structure and journey | analyser/context_hourly.py: HourlyView / Classifier, confirmed swings, equal/failed extreme rules; analyser/journey.py: JourneyTracker stores origin, extreme, retracement and destination | Retrieve the actual H1 swing evidence and events, retaining the genuine hourly structural sequence and identified range boundaries. Do not equate a Bollinger correction label with a new opposite confirmed structure. Don't restore a rejected high as a new higher high. |
| M5 | analyser/states.py feeds states into ContextEngine as M5Layer (state/direction/trend_type). The 9 December branch has price_legs.py using original NMS confirmed M5 swings. | Compare original strict confirmed swings and prior experiment, not their permission decisions. Implement the missing local movement evidence in a common interface. Do not simply make the old price_legs protected-swing flip trade; the prior experiment failed. |
| Timing | prices/service.py contains _tick_hook and candle pipeline; ContextEngine.advance presently evaluates every closed M5 and composes all layers | Reuse the existing stream, candle store and single publication route. Inspect actual production tick consumers (EMA routing change is queued). A movement reader must not depend on an unrelated strategy being enabled, but don't alter that route until integration is approved. |
| State / admission | analyser/states.py publishes strategies_allowed; analyser/regime.py contains admission, premise and management; context.py publishes current and replay views | Inventory all consumers and reasons, including generation, admission and trade management. Do not add a second gate. Leave this behaviour intact for any first isolated comparison. Replace dependences only after each strategy's original purpose is reconstructed and validated. |

Source links:
- https://github.com/JohnCarrington/AutoBot/blob/a81e9ce/analyser/context.py
- https://github.com/JohnCarrington/AutoBot/blob/a81e9ce/analyser/context_hourly.py
- https://github.com/JohnCarrington/AutoBot/blob/a81e9ce/analyser/journey.py
- https://github.com/JohnCarrington/AutoBot/blob/a81e9ce/planner/structure.py
- https://github.com/JohnCarrington/AutoBot/blob/a81e9ce/analyser/states.py
- https://github.com/JohnCarrington/AutoBot/blob/a81e9ce/analyser/regime.py
- https://github.com/JohnCarrington/AutoBot/blob/research/nms-price-leg-replay-20261209/analyser/price_legs.py
- https://github.com/JohnCarrington/AutoBot_161/blob/e5374578/market_structure.py

## 3. Interface and transitions

The isolated Python module movement.py implements one common clock and three independent Frame records. All prices are Decimal in original chart units; points_per_pip is supplied by settings, not hard-coded. A Reference includes the level, source, knowable timestamp and optional pivot time. Structure is a point-in-time provider event. It may describe up/down, mixed, unknown or an explicitly established range. The latest structural reading and last established leg remain separate. A confirmed break is supplied by the owning timeframe source. This is not a new live trade decision.

For each timeframe:
- Signature of the structural evidence prevents repeated publication from creating a new leg or resetting the origin.
- Only a new source-established directional leg resets its movement record. A new confirmed protection reference updates protection without moving the origin. A mixed/unknown reading does not assert a new direction or delete past evidence.
- Incoming valid prices extend the observed extreme or quantify retracement relative to it, without using direction classification as a substitute for price.
- A quote observed beyond the protected reference reports the fact; a later quote back inside reports reclaim. An opposing quote on its own cannot flip direction. A breach discovered after a gap is explicitly an observation, not an exact timed crossing.
- A confirmed invalidation marks the old movement invalidated, no assumption of the next direction. Fresh directional evidence is required to renew it. Repeated stale reference snapshots cannot do so.
- Explicitly supplied range boundaries retain their identity; positions above/below/inside are facts, not automatic range breaks or reverse trades. A lower confirmed high or higher confirmed low is also a fact, not a forecast.
- Candle-only observation uses H/L of a finished bar to describe an observed extreme or wick relative to a reference, and close for the final position. Wick beyond and close inside is not fabricated as two timed tick events. A new bar's high/low cannot be assigned to an exact intrabar time.
- Gaps and rejected price samples remove continuity certainty. A path from the movement's original pivot is not asserted unless reconstructed from genuinely available history. This prototype never claims complete path coverage.
- No automatic inference of exhaustion from elapsed time, shrinking candles or single lower highs; no numerical threshold except the legacy M5 comparator's original strict 3-left/3-right pivot formation. Propose any replacement rule only if validation establishes the need.

One local position output (at extreme, retracing, protected reference breached, invalidated, unresolved or gap unresolved) is relative to the last established leg. It is not a new market regime. A snapshot with structure=range or mixed and last_established=up is not a claim that the market is currently in an uptrend.

### Source availability and event ordering for the next integration

1. On start-up read only completed candles and stored ticks, using the actual availability timestamps, original chart-side setting and loaded structural parameters. Replay the same inputs to the same read model, not a saved last direction disconnected from its origin/reference. Reject missing/invalid inputs using existing data-health handling. Don't assume weekend/closure bars should exist; use existing trading hours.
2. Apply new price information to the references known immediately before it arrives. If the event is a completed candle, only its end/storage availability permits the OHLC and any new confirmed structure to be read.
3. Recompute the affected structural source only when its confirmed evidence becomes available. Keep H4 and H1 established structure fixed between source updates while updating their price observations. For mixed or unresolved structural evidence, report that explicitly.
4. On a shared M5/H1/H4 closing boundary, process completed price then newly available structure (using the source timestamps), publish one consistent snapshot once all actually available events at that point are processed. Late-arriving higher candles cannot be read early. Do not backdate a new reference to its pivot. If tick coverage already exists for the bar, do not reintroduce its OHLC as synthetic ticks; reconcile only as a completed bar observation at the close. The isolated module uses separate quote and bar-only paths; the server adapter must implement coverage/deduplication and atomic publication.
5. Preserve original broker bid/offer values, news/hours, minimum data freshness, spread rules, stops, account and execution protections. No new stale or spread threshold.
6. At strategy recovery stage, test raw setup vs current generated setup vs authorisation vs entry and management. An analyser observation must never by itself call an order path.

## 4. What is built and tested here

- movement.py: executable pure event context for all three timeframe records, separate actual quote and completed chart-candle input, immutable reference provenance, structural updates, extension and retracement, breach and reclaim, invalidation, range location and confirmed swing comparison.
- HistoricM5Structure: a comparator using the original strict 3/3 confirmed M5 shape-only rule (not the whole old NMS, not the final candidate detector). It waits for the right shoulder; no forced direction on mixed structure. Does not calculate the original 3-close CHoCH override. H1/H4 provider facts are supplied to the common module; the native AutoBot source adapter has **not** been built here.
- test_movement.py: 26 local unit tests exercise independence, no false reversal on a quote, unchanged origin through retracement, range boundaries, confirmed swing facts, invalidation and re-establishment, identical evidence, reference change, gaps, source time, quote side, price scaling and no look-ahead in M5 swing detection.
- sep25_specimen.csv and run_specimen.py: one real, published M5 price excerpt, not raw tick data and not a reconstruction of all three timeframe structures. No trade or P&L simulation. The recorded pre-existing bearish protection is exactly 13228.45. The table source uses candle START timestamps, so the script emits the corresponding CLOSE/availability times. The true origin/pivot time is not available in the excerpt; the tool seeds with the protected high as a proxy and makes no claim about movement distance. No 4H/H1 references were supplied because their point-in-time values are not present in the excerpt.

Run locally (stdlib only):
    python -m unittest -v test_movement
    python run_specimen.py

Recorded specimen:
| Evidence | Known UTC | Difference from historic NMS upward flip at 08:10 |
|---|---|---|
| Wick beyond protected high, close back inside | 07:55 | 15 min earlier |
| Close above protected high | 08:00 | 10 min earlier |
| Historic NMS confirmed CHoCH (3 closes > high + 2p) | 08:10 | baseline |

The new prototype reports earlier contradiction of DOWN, not an earlier established UP movement. Its last-established direction remains DOWN in the excerpt, with a breached-reference observation; full opposing structure is not provided. This is precisely why the full historical validation remains necessary. Source: https://github.com/JohnCarrington/autobot_reports/blob/main/trend_v3_vs_nms_direction_disagreement_20260925.md (sections 4 and 7). Use the included recorded result files to verify.

## 5. Next concrete server task — run, do not speculate

This package is the start of the approved recovery work, not a fully validated replacement. Use the existing isolated research worktree and existing settings loader, preserving live config. Confirm exact current production and historical NMS branches/flags. Do not change /opt/autobot, .env, orders, services, queued commits, the A–C deployment, or sequential STP verification. No permanent parallel service. No profitability replay. Heavy historical runs only after market close.

**A. Wire research-only adapters to existing provider facts.** Use actual HourlyView and H4 structural output with source evidence and known timestamps. Inspect actual H1 boundary and failed extreme handling rather than mapping a label to a reversal. Use H4 and H1 reference chronology. Compare the current M5 state, legacy shape plus CHoCH rules, 9 December leg detector and common observation model. Do not tune the reference parameters. Run the 26 tests and add adapter-specific exact-source parity, bar/tick ordering, simultaneous boundaries, restart, gaps, source replacement and rollover tests. Test that production is untouched. When parameters differ across legacy and current providers, show them exactly.

**B. Freeze the validation dataset and comparison definitions.** Use 7–18 December for diagnosis (same interval already agreed for STP), and a separate chronological holdout chosen before evaluation. Compare ticks where real ticks are recorded, and separately completed candle-only records. No simulated four-tick fills. Include 25 September and 18 December as documented controls; include real trend, orderly pullback, rotational range, failed break, sharp reversal and news impulse that settles into range. Review published 9 Dec results before running. For each of H4/H1/M5, agree an independent reference set of price legs, origin, turning points, exact knowable events and ambiguous cases; retrospective labels never enter the model. Keep thresholds the owner already approved for higher reference calculations, report any scale mismatch. Use the previously agreed hourly turning-point benchmark only as a retrospective comparison at its appropriate scale; it is not a live M5 rule.

**C. Execute the chronological functional study.** For each movement and timeframe record first factual pressure/extension, first contradictory evidence, actual break/reclaim, first genuinely demonstrated opposite direction, false or missed direction changes, latency (minutes and pips), time holding a contradicted reading, and any unavailable data. Include event timestamps and price values; reference lag is measured separately from opposite-direction establishment. Compare the same inputs and reference definitions, with the trade engine disconnected. Publish an annotated per-day timeline and a comparison table, not economic performance. Show whether the common observation approach genuinely improves the timeliness/false-change trade-off; earlier breach alone does not pass a directional-recognition test. Mark provisional evidence and missed turns. If no method improves recognition, report it rather than adding a gate or tuning a number around a bad example.

**D. Acceptance and next decision.** To pass the architectural portion: independent readings, no false flips from quotes, immutable time-correct references, no lookahead, continuity/parity, no forced stale market-wide direction and no admission effects. To accept a market-recognition methodology, agree the quantitative comparison criteria before opening the holdout; then demonstrate materially better timing without concealing increased false flips or losses of meaningful movements. This package does not set a new numerical cutoff or assert that the empirical acceptance has passed. After the report, obtain approval for any production implementation or migration. Only after the agreed analyser study, work strategy-by-strategy using the previously prepared AutoBot recovery roadmap and original requirements, with all external admission rules isolated in research for diagnosis.

## 6. Limitations

Only local interface/behaviour tests and a single recorded historical price excerpt were executed here. Exact prod efc7754 and native provider settings, broker ticks, full chronological data and restart/state parity are not available in this workspace. Prototype contains no order code, persistence, production adapter, threaded stream hand-off, calibrated classification, session-day reset policy or live strategy interface. The original strict M5 shape comparator is included for reproducibility, not recommended as a final timing rule; it is known to lag. The project still needs the full recognition study and strategy restoration. Neither unit tests nor earlier observations establish trading effectiveness.
