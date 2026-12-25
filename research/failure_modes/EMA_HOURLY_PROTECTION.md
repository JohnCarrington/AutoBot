# EMA Pullback B — hourly structural protection
Short research-only test, same 48 previously exported native B fills from three weeks of authentic GBPUSD bid/ask ticks, same replay quote timestamps and recorded spread. No extra entry gate, trade cap, session/news filter, TP or daily closure. Every entry retained; independent overlapping positions at equal £/pip, not a risk-adjusted portfolio. Week ends marked, not liquidated. Extra financing/slippage not included. No production changes.

## Configurations
- Control from EMA_BLUE_SKY.md: native B fixed 15-pip trailing stop.
- Native v1.3 `trading.movement_campaign.manage` on each completed H1 candle, anchored to H1 only. Original native `ContextAssessment.protections` and `PairAssessment.hour` supply swings; actual causal operational H1 movement states from earlier saved snapshots (Dec1 warm-up Oct26; Dec8/15 warm-up Nov2). Initial stop nearest intact adverse confirmed swing of matching current H1 structure, or latest intact confirmed adverse hourly swing if no matching protected structural level (fallback preserves all 48 fills, not original campaign admission). 20 of 48 used this fallback; this was an experimental adaptation, not previously validated. Zero extra buffer at the confirmed structural reference (experimental choice; no broker minimum/financing modeled). Sell stop adds observed spread, using native executable conversion. Exact original entries never filtered. Native manager only tightens on a more protective confirmed swing known after entry, or exits on a completed H1 break/new confirmed opposite move. Hard stop tested on recorded executable bid/ask quotes, hourly management acted on first recorded quote strictly after candle end.
- Close-only variant is a diagnostic (same management but no intrabar hard stop); not a protected trading configuration.

## Results in pips
| Week | Original 15 trail | Hourly hard stop | H1 close diagnostic |
|---|---:|---:|---:|
| Dec1–5 | -88.2 | +218.8 | +194.7 |
| Dec8–12 | +130.7 | +55.6 | +38.5 |
| Dec15–19 | +30.4 | -93.2 | -83.0 |
| Total | +72.9 | +181.2 | +150.2 |

Hourly hard stop: 45 closed, 20 winners/25 losses, +104.5 realised, +76.7 marked on 3 open; 36 hard-stop exits, 9 opposite-movement exits. Initial stop distance median 76.1, min 22.7, max 173.2 pips. Largest closed loss -68.8; total at same nominal stake, not same risk. Distinct timestamp+direction diagnostic (37 events): hard stop +50.3 total, only +1.8 realised, +48.5 open; control -4.6 total all realised. Close-only +109.9 realised, +40.3 open; distinct +30.7 total, +18.6 closed. These are already examined dates, not holdout evidence. Only the 28 entries with actual same-direction governing protection total -30.4 hard-stop pips; 20 fallback entries +211.6. Not proof of robust profitability.

## Two observed mechanisms
- Dec3 06:15:08.946 buy 13241.0, native fixed 15 trail -3.4; actual H1 initial swing 13179.4 known Dec2 21:00 (61.6 pips risk); ratchet Dec4 09:00 to 13327.3. Actual stop exit Dec4 13:30 +83.8, MFE 122.4, MAE -3.8 (two original setups fired on that quote).
- Dec16 10:36 buy reached +40.5, exited -5.6 after new opposite movement confirmed Dec17 04:00. Seven Dec16 buys closed together at that reversal (-146.0 pips from those seven). Structural exit is too late in that case relative to session movement. This is not proof of which earlier signal would be profitable without hindsight.

Reproduce from project root with the prior EMA_BLUE_SKY inputs and locally generated causal snapshots: `FAILURE_TEST_START=2025-12-08 python -m research.failure_modes.audit`, same for 2025-12-15, and `python -m research.failure_modes.audit_third_fixed`; then `python -m research.failure_modes.ema_hourly_protection`. The attached JSON records all actual entries, initial protection known times, subsequent amendments, MFE/MAE, close status and control pips for each arm. No new production rules or switches.
