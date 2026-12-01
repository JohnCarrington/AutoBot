# Trading-performance regression investigation, 23 November – 1 December 2026

Prepared 1 December 2026 at the owner's request. **Offline and read-only.** Nothing was implemented, deployed, rolled
back, reconfigured or restarted. IG was never contacted. Phase 3 stays undeployed and STP authorisation stays off.

Production during the investigation: `/opt/autobot` at **695cfed** (Phase 2). `autobot-prices` has run since 1 Dec
06:44:54 UTC (PID 1506924, restarted by unattended-upgrades). `STP_AUTHORISES_ENTRIES=off`.

> **Production change observed during the investigation (not made by this investigation).** At 15:53:59 UTC `.env`
> was changed to `STP_AUTHORISES_ENTRIES=on`, and both services were restarted at 15:59:35 UTC (prices PID 1527472,
> dashboard 1527468). The bot now logs "refused by STP" for bounce ideas. Everything above was measured with
> authorisation off, as production ran until 15:59.
>
> In light of §7: under 695cfed, opportunities on the four lineages with IG-unrecoverable uncertain hours (home zones
> across 13047–13103) can never authorise an entry. Bounces and level reversals at those places will be refused for as
> long as STP republishes them, by design (PD-5, D-R2).

## 0. Answer in brief

| Question | Finding | Evidence |
|---|---|---|
| Software regression? | **No.** Phase 1 (fadf228) and Phase 2 (695cfed) trade exactly as last week's code (b2d4123): 13 of 13 trades, same entries and exits, this week. Strategy, analyser, safety and entry-filter code are byte-identical b2d4123 → 695cfed. | §3, §4 |
| Configuration changed? | Only `STP_AUTHORISES_ENTRIES` (on → off, 27 Nov 14:58). Otherwise `.env` equals 25 Nov 12:56. | §3.2 |
| Did STP being off cause today's losses? | **No.** Slow grind and EMA pullback were never STP-gated. With STP on, last week's code would most likely have added one losing bounce SELL; Phase 2 code would have authorised nothing (data gap). | §3.3 |
| Market-data corruption / wrong analyser state? | **Not on 1 Dec.** The live analyser equals the clean-data replay for every state change on 1 Dec. 30 Nov 12:00–14:05 differed (outage). Today's trades are reproduced exactly by the replay. | §3.4 |
| Changed market conditions? | **Yes, contributes.** 23–24 Nov were strong one-way days (efficiency 0.29–0.31). 1 Dec was a two-way reversal day (0.05), like 25–27 Nov. The current code replayed on last week makes +273 pips on 23–24 Nov and +11 on 25–27 Nov. | §1.3, §4.3 |
| Existing admission weakness? | **Yes, the actual cause of today's two losers.** Slow grind and EMA pullback have no structural awareness, and the bot's level map has no weekly levels. Both BUYs entered 0.8 and 1.2 pips (bid) under a live STP SELL zone (weekly pivot, daily R1, former support). | §2, §6 |
| Trade management correct? | **Yes.** Peaks +14.7 and +14.9 (IG candle bid high 13092.4); the slow-grind lock arms at +15 and was missed by 0.3. Both stops filled exactly at the stop level at IG. | §2.4 |
| Last week strongly profitable? | **No.** The bot made +8.0 pips over 48 trades (38% wins). Two outliers (+61.4 sweep, +50.0 breakout) carried it; the other 46 trades made −103.4. | §1 |
| Last known good version | 695cfed itself (no regression found). The runtime trading path is unchanged since b2d4123. | §4 |
| Rollback? | **Not supported by the evidence.** Every earlier build opens today's 09:00 BUY. The pre-24 Nov builds add counter-trend bounces that also lost today. | §4.2 |

Today, 1 December, the bot closed −15.0, −12.0 and +20.0: **−7.0 pips, −£70**. The 14:00 slow grind SELL closed at its
take profit after the first report.

## 1. Trading performance

All P&L comes from `data/records/GBPUSD/trades.jsonl`, with IG-corrected closes applied. Owner closes (IG channel
SYSTEM/WEB, not at stop or target) are separated out. Full table: `evidence/per_strategy_stats.txt`.

### 1.1 Bot trades

| Period | Trades | Win rate | Pips | £ | Avg winner | Avg loser |
|---|---|---|---|---|---|---|
| 23–27 Nov | 48 | 38% | +8.0 | +80 | +17.7 | −10.3 |
| 30 Nov (all after the outage) | 2 | 50% | +5.0 | +50 | +20.0 | −15.0 |
| 1 Dec | 3 | 33% | −7.0 | −70 | +20.0 | −13.5 |

By day, last week: Mon −39.8 (21 trades), Tue +33.0, Wed +36.9, Thu −14.1, Fri −8.0.

By strategy, last week: session sweep +60.1 (3), slow grind +34.9 (7), breakout +26.0 (5), Asian range breakout +1.4,
EMA pullback +0.3, NY open reversal −12.0, level reversal −11.2, Bollinger bounce −33.2, bounce 5m −58.3. This week
only slow grind (4) and EMA pullback (1) traded.

**Owner closes:** 10 last week (+23.1), 1 this week (+0.1).

**Outage:** the IG DEMO stream was silent from Sun 29 Nov 21:00 to Mon 30 Nov 11:58. No live trades happened in that
window. The replay on recovered candles opens 9 trades there; 7 lose (§4).

### 1.2 Excursion, entry and exit quality

- **MFE and MAE** are measured from IG 5-minute candles at the executable price. Limits: the entry and exit candles
  include price action before entry and after exit. MAE is capped by the stop. The 25 Nov 18:02 orphan has no
  tracking.
  - Last week: MFE averaged 10.9 and MAE 11.0. This week: MFE 15.3, MAE 12.7. This week's losers got further into profit
    than last week's.
- **Directional alignment:**
  - All 5 trades on 30 Nov–1 Dec were with the daily pivot and with the analyser's direction.
  - Last week the 12 counter-analyser trades lost −86.0 pips. The filters added on 23–25 Nov now refuse most of these.
- **Exits:**
  - Last week: 27 stops, 9 strategy closes, 7 targets, 4 forced closes.
  - This week: 3 stops and 2 targets; one of the targets was the stream-recovery close.
- **Entry reasons:** all of this week's trades come from the trend strategies. Bounce ideas were refused by rule 3, the RSI
  stretch and hourly context, which were all live last week too (journal `decisions.jsonl`).

### 1.3 Market conditions

07:00–16:00 UTC net move ÷ path of 5-minute bodies:

| Date | 07–16 range | Net | Efficiency |
|---|---|---|---|
| 23 Nov | 126.6 | −109.7 | 0.31 |
| 24 Nov | 89.7 | +83.3 | 0.29 |
| 25 Nov | 38.2 | −18.6 | 0.05 |
| 26 Nov | 27.2 | +7.6 | 0.04 |
| 27 Nov | 36.9 | −18.9 | 0.08 |
| 30 Nov | 78.3 | −43.6 | 0.16 |
| 1 Dec | 66.0 | −11.3 | 0.05 |

## 2. Every trade on 1 December

The STP state at each entry is rebuilt from production's own journal. The rebuild was validated against production's
`current.json`: live opportunities, data gaps and uncertain hours are identical at 14:25:02 (§5.1).

| | 09:03:08 slow grind BUY | 09:16:18 EMA pullback BUY | 14:00:30 slow grind SELL |
|---|---|---|---|
| Why it opened | Break of a 10-candle pause high 13076.1 in "trend up, slow grind" | Touch of the 5m 8 EMA at 09:10; break of the touch-candle high 13075.4; hourly 8/13/20 EMAs rising | Break of a 2-candle pause low 13034.7 in "trend down, strong push" |
| Analyser | trend up, slow grind (since 08:25) | same | trend down, strong push (since 13:25) |
| Pivot (P 13049.3, R1 13084.6, S1 13003.9) | above P, 8.4 below R1 | above P, 9.2 below R1 | below P |
| Fill / bid at entry | 13077.7 / 13076.2 | 13077.5 / 13075.8 | 13034.6 (bid) |
| Live STP opportunities | SELL 0800-77 ACTIVE 13077–13086.7 (weekly pivot 13080.8, daily R1 13084.6, 4h/1h swing lows 13077–13077.5 now resistance, H4 Bollinger middle); SELL 0000-73 ACTIVE 13077–13085.0 (open 06:40 data gap); SELL 0100-74 and 0705-76 BROKEN below | same | BUY 1100-79 and 1300-81 BROKEN above; SELL 1400-82 WAITING 13037.3–13047.3 (agreeing); SELL 0000-73 ACTIVE far above |
| Room to opposing zone (bid) | **0.8 pips** | **1.2 pips** | none ahead (past two broken BUY zones) |
| Late or exhausted? | 3 h into a +30-pip move, 9.6 h after the 07:20 start; entered into structure | same | continuation after a confirmed break |
| Outcome | −15.0 (stop 13062.7, 12:57) | −12.0 (stop 13065.5, 12:08) | **+20.0** (target) |
| Under last week's code and config? | **Yes**, every version (§4) | Yes on b2d4123/fadf228; on older builds no EMA idea fired (§4.2) | Yes on b2d4123/fadf228 |
| Cause | Structurally inappropriate: a trend continuation into a live SELL zone that held (10:00 hourly wick 13092.4, closed 13080.1 below the 13089.7 break) | same | none (winner) |

### 2.4 Trade management, verified

- **No tick log.** Production records no tick log. The authoritative tick-level evidence is IG's own 5-minute candles,
  which IG builds from every tick, plus the trade manager's best pips (sampled every tick, then the finished IG candle).
- **Peaks:** IG's bid high was 13092.4 at 10:30, so the slow grind peaked at +14.7 and the EMA pullback at +14.9. Both
  equal the bot's recorded best pips.
- **Profit lock:** the slow-grind lock (15/10) needed a bid of 13092.7, so it missed by 0.3 pips. The EMA pullback has
  no lock or trail in a trend state (by design).
- **Stops:** IG's closes were 13062.7 and 13065.5, exactly the stop levels, with no slippage.
- **No management code change** since last week, except recording IG's close level.

## 3. What changed

### 3.1 Code (b2d4123 → 695cfed, runtime files)

- **Changed:** `orders/sender.py`, `orders/executions.py`, `records/book.py`, `stp/authorise.py`,
  `trade_manager/manager.py` (`closed_at_ig` records IG's level), `trading/engine.py` (STP context, recovery),
  `planner/*`, `dashboard/*`, and 2 settings lines (`unresolved_no_record_after_minutes`, `ig_close_level_checks`).
- **Unchanged:** `analyser/`, `strategies/`, `safety/`, `rejection/`, `levels/`, `strategies/entry_filters.py`.

### 3.2 Configuration

`evidence/switch_history.txt` gives the switch values in force at every production start since 23 Nov. The only
difference between Stage B (25 Nov 13:10 – 27 Nov 16:26) and now is `STP_AUTHORISES_ENTRIES`. The pre-25 Nov builds
ran without 7 EMA/analyser switches; the pre-23 Nov 18:37 build (4635175) ran without rule 3, the RSI stretch, hourly
context and the ladder.

### 3.3 STP authorisation off

- **What Stage B did:** gated only Bollinger bounce, bounce 5m and level reversal, letting authorised ones bypass five
  filters. Its 8 bot trades last week made +5.2 pips.
- **Today with last week's code:** a 09:30 bounce SELL at about 13078 would have been authorised. It would have been
  stopped at the 10:05 high (offer 13092.5), and rule 11 would then block the rest of that test.
- **Today with 695cfed:** nothing would have been authorised. 0000-73 has an open data gap and 0800-77's lineage holds
  the uncertain 06:00 hour.

### 3.4 Analyser, state continuity, rollover, missing candles

- **Analyser:** live state changes from 30 Nov 11:00 to 1 Dec 14:25 against the clean replay: 38 of 47 identical. All
  1 Dec changes are identical. The differences are 30 Nov 12:00–14:05 (live called the down trend on gapped data) and
  18:50–19:00 (during the recovery).
- **Restart continuity:** the 06:44:53 restart on 1 Dec rebuilt the identical state.
- **Rollover:** 1 Dec pivots come from the Mon 30 Nov daily candle (274 of 288 parts). The missing parts are inside the
  10:25–11:55 IG DEMO gap, which holds neither day extreme, so P = 13049.3 is correct.
- **Missing candles:** the 06:40 candle missing on 1 Dec does not affect any strategy entry. It does affect STP and
  Phase 3 (§5).

## 4. Controlled regression replay

Harness: `harness/`. Each run uses a `git archive` of the version, every settings path rewritten into a sandbox, and a
data snapshot taken 14:29:14 UTC. A guard refuses all network connections and all writes under `/opt/autobot` and
`/home/autobot`. Orders go to a paper sender with a pretend IG that raises on any call. Entries fall at the start of
the candle that reached them (there are no ticks), so times differ from live by up to 5 minutes. Every run started from
the week's open, so all used the same data and the same initial state.

### 4.1 Fidelity

695cfed with the current switches reproduces all three 1 Dec live trades: the same strategy, direction and entry
price, with the EMA exit at 12:20 against 12:08 live. On 30 Nov it reproduces the 14:55 slow grind SELL. The other
live 30 Nov trades came from the gapped analyser.

### 4.2 Versions on this week's data (`evidence/version_comparison_this_week.txt`)

| Version + config | Trades | Against production (695cfed + current switches) |
|---|---|---|
| fadf228 + current | 13 | identical |
| b2d4123 + current | 13 | identical |
| fc4db27 + Stage A switches (Wed morning) | 11 | no 30 Nov 07:25 EMA SELL, no 30 Nov 14:55 SG SELL, **no 1 Dec 09:15 EMA BUY**; adds 30 Nov 14:15 EMA SELL (−12) |
| 63d9c04 + Tue night | 11 | same as fc4db27 |
| 882eede + Tue day | 13 | as above, plus 1 Dec 09:55 bounce SELL (−12) and 10:00 bounce 5m BUY (−3.9) |
| e11b4af + Mon night | 18 | 9 more: counter-trend bounces 1 Dec 08:20 ×2 (−12, −12), 09:30 (−12), 10:00 (−3.9); 30 Nov 09:25 bounce/LR SELLs (+18.7, +20) |
| 4635175 + Mon day | 25 | 16 more, mostly counter-trend bounces and level reversals (−12 to −22.4); 1 Dec 03:15 SG BUY +20, 10:55 bounce +10.5 |

Every version opens the 1 Dec 09:00 slow grind BUY (−15). No earlier build avoids today's losses without adding
others.

### 4.3 Current build on last week's data

The current build (695cfed + current switches) over 23–27 Nov produces 39 trades. It keeps the 24 Nov breakout (+50)
and the 25 Nov sweep (+47.8 replay). It refuses most counter-trend bounces of 23–26 Nov and adds trend trades on
23–24 Nov.

Replay by day: 23 Nov +124.7, 24 Nov +148.7, 25 Nov +30.3, 26 Nov −15.5, 27 Nov −3.7.

This is a diagnostic only, not a forecast or a verdict on any idea: candle entries, no owner closes, no slippage. It
shows that the same code earns on one-way days and is flat on two-way days.

## 5. Phase 3 candidate 10bfdf9 on today's trades

### 5.1 Method

- **STP state:** production's `current.json` keeps only its latest state. The state at each moment was rebuilt from
  production's own journal, `harness/stpstate.py`:
  - `issued.jsonl` gives every opportunity as issued;
  - `recommendations.jsonl` gives every status, zone-edge, lineage and data-gap event, in order;
  - zone-break = far edge ±3 pips, which holds for all 79 issued records;
  - lineage uncertain hours count from the end of that hour + 1 hour (inferred: no event records the marking).
- **Validation:** at production's 14:25:02 write, the rebuilt and actual live opportunities, data gaps and uncertain
  hours are identical (`evidence/stp_snapshots/validation_against_production.json`).
- **Assessment:** the real `structure.coherence.assess` of 10bfdf9 was run at each precise live entry time
  (`harness/sca_point.py`). The full engine replay with `STRUCTURAL_COHERENCE=on`, fed the rebuilt snapshots, gives the
  same verdicts.

### 5.2 Results

| Trade | Phase 3 as built | Exact rule | Gap evidence reconciled, idea price (bid) | Reconciled, offer fill |
|---|---|---|---|---|
| 09:03 SG BUY | **S4 refuse** | S4(d): opposing SELL 0100-74 is BROKEN *below* the entry (supports the buy), but its open 06:40 data gap makes the break "unverifiable" | **S3 approaching opposing, permit** (0000-73 and 0800-77 NEAR_AHEAD 0.9 pips) | S4(a) refuse (AT the zone) |
| 09:16 EMA BUY | **S4 refuse** | S4(d), same | **S3, permit** (1.6 pips) | S4(a) refuse |
| 14:00 SG SELL (+20 winner) | **S4 refuse** | S4(d): BUY 1100-79 and 1300-81 BROKEN above, but their lineages hold uncertain hours (30 Nov 10:00/11:00 and 1 Dec 06:00; 29 Nov 21:00 and 30 Nov 05:00–10:00) | S6 confirmed breakout, permit | S6, permit |

- **S3 or S4 (owner's question 3):** on Phase 3's own price basis, the two losing BUYs are **S3, approaching resistance,
  permitted (D-8)**. They are not refused under S4. Phase 3 measures position from the idea's entry price, a bid-side
  trigger, which is the same basis as STP's bid-built zones. The offer fills were inside the zone only by the spread.
- **What Phase 3 would actually do today:** refuse all three, purely through missing-candle evidence. That includes the
  +20 winner.
- **This week overall:** 33 assessments. 20 refusals are structural and stand on complete evidence; 4 exist only through
  data restriction (today's three trades plus a repeat trigger) (`evidence/sca_refusals_thisweek.json`).
- **Limit:** before 30 Nov 12:00 the rebuild treats STP as current. Production's STP tracker was not running during the
  outage, so production's Phase 3 would have given UNKNOWN (permit) there. Results before 30 Nov 12:00 are not reliable.

## 6. Structural room research

Sample: every live trade from 18 Nov (when STP records begin) to 1 Dec, 92 closed. All prices are on the **bid**, the
series STP builds its zones from: a SELL's fill, a BUY's recorded bid at entry (else its bid-side trigger). Profit
available at a zone edge = room − spread.

**Coverage:** STP tracked only SELL opportunities before 25 Nov 09:15, so only BUY trades can be judged then. That gives
65 one-sided trades and 27 two-sided; 32 SELL trades have no evidence. Classifier: `harness/room2.py`. Data:
`evidence/room2.json` (live) and `evidence/room2_replay.json` (current build's replay trades, two-sided period,
hypothetical outcomes).

| Class (first that applies) | Live: trades / wins / pips | Replay: trades / wins / pips |
|---|---|---|
| INSIDE a live opposing zone (S4a-like) | 11 / 2 / −87.9 | 6 / 1 / −60.7 |
| PAST an opposing zone with no confirmed break (S4b-like) | 6 / 1 / −59.6 | 7 / 2 / −43.2 |
| APPROACH, opposing zone within 3 pips (STP's NEAR) | 3 / 0 / −33.4 | 2 / 0 / −27.0 (today's two) |
| APPROACH, opposing zone within the strategy's target | 4 / 2 / +7.8 | 3 / 0 / −40.7 |
| BEYOND a confirmed break (S6-like) | 2 / 1 / +18.0 | 1 / 1 / +0.5 |
| REVERSAL at a live agreeing zone | 3 / 1 / +8.2 | – |
| Healthy CONTINUATION (no opposing zone within target) | 13 / 6 / +19.4 | 5 / 2 / −13.8 |
| CLEAR (reversal family, no zone involved) | 18 / 7 / −48.4 | 1 / 1 / +47.8 |
| NO EVIDENCE (SELL, one-sided period) | 32 / 16 / +76.4 | – |

### Findings

1. **Inside or past an unresolved opposing zone** is the only condition with a consistent, multi-day loss record
   (17 live trades, 3 wins, −147.5 pips, across 20, 23, 25, 26 and 27 Nov). That is what Phase 3's approved S4(a)/(b)
   already targets. No new rule is needed for it.
2. **Approaching within 3 pips:** 3 of 3 live losers, but two are today's trades. The only independent example is
   26 Nov 12:51 (−6.4). This is too few for a rule, and a rule fitted here would be fitted to today.
3. **Zones are not hard ceilings.** Approaching trades went *into* the zone before the outcome was decided:
   - today's MFE was +14.7 and +14.9 against 0.8 and 1.2 pips of room;
   - 23 Nov 01:47 had 4.0 pips of room and reached its full +20 target through the zone;
   - 26 Nov 12:51 had 1.2 of room and 4.7 MFE.
   What decided them was whether STP's zone held at the hourly close, which cannot be known at entry.
4. **Winners a restriction would block:**
   - "refuse INSIDE": 26 Nov 06:01 bounce +4.5, 27 Nov 15:11 bounce +9.0 (owner close), 26 Nov 08:00 LR +5.0 (replay);
   - "refuse PAST": 27 Nov 15:47 SG +4.3 (owner), 30 Nov 09:55 LR +20.0 (replay);
   - "room < target": 23 Nov 01:47 SG **+20.0** and 26 Nov 14:22 bounce +2.1;
   - "room ≤ 3": none in the sample, which has 3 trades.
5. **The bot's own level map** does not separate winners from losers: median room about 4.9 pips for both, and under
   5 pips for 10 of 19 bot winners and 18 of 33 losers. It has no weekly levels, so it did not see the weekly pivot
   today.

**Conclusion:** the evidence supports Phase 3's S4(a)/(b) as designed. It does not support a room or approach threshold.
A larger two-sided sample is needed, and the live demo from 25 Nov onward is the only reliable source.

## 7. Phase 3: persistent data restrictions

### 7.1 How S4(d) arises

S4(d) applies when the evidence that would resolve an opposing zone (its break: S6; a contested pair: S5), or that
would label a conflict, is unreconciled under `stp.authorise.unreconciled`. That happens in two cases:

- **(i) Opportunity data gap:** a 5-minute candle is missing during that opportunity's life.
- **(ii) Lineage uncertain hour:** an incomplete hourly candle whose stored parts are clear of the zone. It might have
  hidden a test or a re-arm of the D-25 count.

### 7.2 What clears them (existing code, by owner decision PD-5 and D-R1/D-R2)

| Restriction | Cleared by | Otherwise |
|---|---|---|
| (i) Opportunity data gap | IG's recovered candle stored (`history_fill gap-go` in maintenance), then the tracker re-checks | Lasts the life of **that opportunity**; it ends by its own rules (hours to days) |
| (ii) Lineage uncertain hour | The hour's **complete** candle stored, then `_reconcile_uncertain` | **Permanent**: a lineage is a structural place, continued by every later opportunity at that place ("continues the structural lineage"); there is no expiry and no override (`planner/review.py`: "There is no manual override") |

Later complete evidence does **not** supersede an uncertain hour. A complete wholly-clear hour re-arms the D-25 count,
but it never removes the earlier uncertainty.

### 7.3 Affected now (production `current.json`, read-only)

5 of 16 lineages hold uncertain hours. 4 hold hours that **IG DEMO cannot supply** (the 22 candles recorded in the
30 Nov recovery, plus the 22 Nov Sunday-open 4):

| Lineage (home zone) | Permanent hours | Possibly recoverable | Complete re-arms since |
|---|---|---|---|
| 1124-1000-19 (13062.1–13071.5) | 29 Nov 21, 30 Nov 05 | – | 1 |
| 1125-1000-28 (13047.3–13055.1) | 29 Nov 21, 30 Nov 05, 07, 08, 10 | – | 3 |
| 1125-1700-34 (13084.1–13096.0) | 30 Nov 10, 11 | 1 Dec 06 | 1 |
| 1126-0400-38 (13093–13103) | 30 Nov 07, 10, 11 | – | 1 |
| 1124-0000-17 (13075–13084.1) | – | 1 Dec 06 (no recovery run since) | 1 |

Together these places span **13047–13103**, essentially today's whole range. Any opportunity STP publishes at them
inherits the flags.

### 7.4 Consequences

- **Phase 2 (in production):** these places can never authorise an STP entry again, while authorisation is on. This is
  fail-closed by design, and harmless while authorisation is off.
- **Phase 3, if deployed:**
  - A trade past one of these places when STP breaks it can never be S6. It becomes S4(d) and is refused, as the
    1 Dec 14:00 +20 winner was.
  - A reversal at a contested pair involving them can never be S5.
  - **Otherwise valid trades can be refused indefinitely**, for as long as price trades around these places, for
    reasons unrelated to their structure.
  - The 18–27 Nov Phase 3 evidence had 0 unverifiable S4 refusals, because these flags did not exist yet.
- **Why the conflation matters:** an uncertain hour is a doubt about **test numbering**, which matters for rule 11's
  duplicate keys. A break STP later observes on complete hourly candles (1100-79 broken 12:00, 1300-81 broken 14:00)
  does not depend on that numbering. S4(d) treats a numbering doubt as a doubt about the break itself.

### 7.5 Legitimate options (for the owner; not implemented, no expiry, nothing silently ignored)

- **(a) Recover what IG still has.** No IG recovery has run for the 1 Dec 06:40 candle (its STP gap is still open). If IG DEMO holds it, one
  maintenance-window `gap-go` clears 0000-73's gap and the 06:00 flags on lineages 0000-17 and 1700-34.
- **(b) Scope the Phase 3 test.** Treat only evidence that bears on the finding as unverifiable. A zone break observed
  on complete candles after the uncertain hour would be verifiable; the lineage's test numbering stays uncertain for
  rule 11, unchanged. This is a design change to D-14 and would need the owner's decision and review.
- **(c) Record a durable owner disposition** for each IG-unrecoverable hour ("IG has no record; reviewed"). It is
  auditable and per hour, not an expiry, but it changes D-R2's "no manual override".

## 8. Configuration isolation

Each switch was turned off alone on production code (695cfed + current switches), over this week and last week, on the
same data. Full lists: `evidence/version_comparison_this_week.txt` and `evidence/version_comparison_last_week.txt`.

### 8.1 EMA_PULLBACK_ENTRY_PULLBACK_CANDLE (on since 25 Nov 12:53)

**Purpose (owner, 25 Nov):** enter when a later candle trades beyond the touch candle (above its high for a buy),
instead of 3 pips beyond the last 5 candles' extreme. The aim is an earlier, better-priced entry.

| Data | Switch on (production) | Switch off |
|---|---|---|
| This week | 30 Nov 07:25 SELL −12.0; 1 Dec 09:15 BUY at **13075.4**, −12.0 | 1 Dec 09:15 BUY at **13079.5**, −12.0 |
| Last week | 23 Nov 14:20 +30.0; 24 Nov 12:10 +30.0; 24 Nov 15:20 +8.0; 25 Nov 10:20 −12.0; 25 Nov 11:00 −12.0; 25 Nov 19:10 −4.6 | 23 Nov 14:35 +30.0; 24 Nov 12:40 +21.6; 25 Nov 11:00 −12.0 |

**Correction to the preliminary note:** this switch did **not** create today's EMA BUY. With it off, the same trade
opens 4.1 pips worse and is still stopped.

The switch gives earlier and better-priced entries and more EMA trades, and about the same result on these two weeks.
**The evidence neither supports nor argues against retaining it.**

### 8.2 ANALYSER_TREND_HOLDS_TO_100EMA (on since 25 Nov 12:53)

**Purpose (owner, 25 Nov):** a breakout-led emerging trend is cancelled only by a close back past the 5-minute 100
EMA, not by 2 closes back inside the bands. The aim is to keep a real breakout trend alive (the 25 Nov 07:55 trend,
held to 09:40). The open caveat at build time: 13 of 78 breakouts since 9 Nov started on the wrong side of the 100 EMA.

| Data | Only with the switch on | Only with it off |
|---|---|---|
| This week | 30 Nov 14:55 slow grind SELL −15.0 | – |
| Last week | breakouts 23 Nov 09:00 −6.0, 25 Nov 15:00 −6.0, 27 Nov 10:00 −6.0 | 23 Nov 09:10 session sweep SELL +12.1 |

Every effect it had in these two weeks went against it: 4 losers added and 1 winner lost. But that is 5 trades, all
small, and the trend it was built to hold (25 Nov morning) produced the same trades either way. **The evidence is too
thin to change it.** Watch it on the live demo: it governs the breakout strategy's state.


## 9. Root cause and recommendation

### 9.1 Confirmed defects

- **None in trading.** No software regression; replay fidelity and version equivalence are shown in §4.
- **One confirmed limitation of the undeployed Phase 3 design (§7):** S4(d) inherits permanent lineage uncertainty from
  candles IG cannot supply. It refused today's +20 winner and would refuse valid S6 and S5 trades around 13047–13103
  indefinitely. This is a design consequence of D-14 combined with PD-5/D-R2, not a coding error. It must be resolved
  before any Phase 3 deployment.

### 9.2 Existing design limitations (the actual cause of today's two losers)

- **Trend strategies (slow grind, EMA pullback) have no structural awareness.** Slow grind checks no levels. EMA
  pullback checks only R3/S3. The bot's level map has no weekly levels. Both BUYs entered 0.8 and 1.2 pips (bid)
  under a live STP SELL zone holding the weekly pivot, daily R1 and a former support. The zone held and STP's own
  opportunity completed at its destination.
- **The same weakness existed last week.** Every earlier build opens the 09:00 BUY.

### 9.3 Configuration effects

- `STP_AUTHORISES_ENTRIES` off: no effect on today's losers (§3.3).
- `EMA_PULLBACK_ENTRY_PULLBACK_CANDLE`: entry price only; about neutral (§8.1).
- `ANALYSER_TREND_HOLDS_TO_100EMA`: small, unfavourable in the sample, too thin to act on (§8.2).
- The 23–25 Nov filters (rule 3, the RSI stretch, hourly context, the EMA trend rules) explain why far fewer trades open
  now. On today's data the builds without them add counter-trend bounces that lost.

### 9.4 Changed market conditions

- 1 Dec was a two-way reversal day; 23–24 Nov were strong one-way days.
- The same current code, on last week's data, earns on the one-way days and is flat on the two-way days (§4.3).
- The perceived deterioration is mostly this, plus a small sample: 5 bot trades on 30 Nov–1 Dec, −2.0 pips including
  today's +20.

### 9.5 Smallest evidence-supported improvements (proposals only; nothing implemented)

1. **No production rollback, and no configuration change now.** No regression exists. No earlier build avoids today's
   losses without adding others.
2. **Recover the 1 Dec 06:40 candle** in the next approved maintenance window (Sat 5 Dec), with the existing
   `history_fill gap-plan`/`gap-go`. If IG DEMO holds it, it clears 0000-73's gap and two lineages' 06:00 flags. This
   uses existing tooling only.
3. **Before any Phase 3 deployment, the owner decides how S4(d) treats IG-unrecoverable lineage hours** (§7.5 b or c).
   Without that decision, Phase 3 would refuse valid trades indefinitely across today's range.
4. **Structural admission for the trend strategies:** the strongest evidence (17 trades) supports Phase 3's S4(a)/(b),
   entry inside or past an unresolved opposing zone, as already approved. **No room or approach threshold is
   supported:** 3 trades, 2 of them today's, and a room-versus-target rule would have blocked a +20 winner.
5. **Keep collecting two-sided evidence on the live demo** (from 25 Nov 09:15 on) before considering any room rule. The
   harness and classifier (`harness/room2.py`) can be re-run on more days unchanged.
6. **Keep both 25 Nov switches** pending more live evidence. Watch `ANALYSER_TREND_HOLDS_TO_100EMA`'s breakout
   effect.


## 10. Reproduction

- `harness/make_snapshot.sh`: recreate the data snapshot and verify it against `evidence/inputs/DATA_SNAPSHOT_SHA256SUMS`.
- `harness/mk.py <name> <sha> <env-file> [KEY=val]`: build a sandbox. Only switch keys are read; no secrets.
- `harness/run.py <sandbox> <switches.env> <from> <to> <out.json>`: the engine replay. Set `REGR_STP_RECON=1` to give
  Phase 3 the rebuilt STP snapshots.
- `harness/stpstate.py <time>`: the rebuilt STP state. `harness/sca_point.py` and `harness/sca_refusals.py` run the
  Phase 3 assessments. `harness/room.py` and `harness/room2.py` run the room research.
- Evidence:
  - `evidence/replays/`: every run's trades and logs.
  - `evidence/replay_decisions/`: every run's full decision journal, gzipped.
  - `evidence/switches/`: the switch files used.
  - `evidence/stp_snapshots/`: the rebuilt STP states and their validation.
  - `evidence/inputs/`: the planner journal copies, the snapshot time and the SHA256 manifest.
- Runtime: about 5.5 minutes for 1.5 days and about 18 minutes for a week, single-threaded at nice 19. The production
  host has 2 CPUs and the live bot runs on it: run one replay at a time.
