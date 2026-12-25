# Owner-requested unmanaged native-strategy diagnostic
GBPUSD, 15–19 December 2025, previously examined week. 397,475 genuine bid/ask ticks in window; full Oct 26–Dec 19 warm history 3,160,026 ticks, manifest-verified archive; UTC winter correction +5 hours. No software production changes. No broker orders.

The owner explicitly removed trade management and all additional admission rules. No SL, targets, lock, spread ceiling, time restriction, news closure/blackout, lifecycle gate, currency filter, position limit, countertrend room, pivot/EMA100 or market-state admission. No forced daily or weekly close. Native EMA B setup/expiry/cancellation remain intact; original hourly confirmation recheck switch on because owner explicitly requires confirmed trend at entry. Native Slow Grind two-candle pause/EMA21/cancel/strict break; the original exporter applies the exact pause rule on the first real tick. No arbitrary delay: next recorded quote after trigger; bid/ask side correct. All native signals recorded as independent open entries (no artificially rejected overlaps; one EMA pair of distinct armed setups triggers on the same tick). Marks are at Friday's last actual quote, not simulated trade closures. No fees/financing in this diagnostic.

ATR uses original C generator, H1 ATR14 x8, original sar.trades hold mode, prevailing direction at window start, reverses only on native events. H1 swing uses actual H1Channel with pre-window warm data; prevailing direction reset to test opening quote for diagnostic mark, only native channel changes execute; no other currencies. Starting direction/initialisation differs from previous shorter warm-up reports. Final quotes are marks, not orders.

| Mechanism | Positions | Realised pips | Open marked pips | Total marked |
|---|---:|---:|---:|---:|
| EMA B | 10 | 0 | -451.5 | -451.5 |
| Slow Grind | 96 | 0 | -935.7 | -935.7 |
| ATR x8 | 4 (3 reversed) | -247.2 | -53.3 | -300.5 |
| H1 swing | 1 | 0 | +6.7 | +6.7 |

EMA B: 10/10 at some point positive on executable side; 8 >=10p, 6 >=20p; largest excursion +62.1p. 9 BUY, 1 SELL, all ten marked negative Friday. SG: 95/96 at some point positive, 85 >=10p, 68 >=20p; largest +110.3p, 30 positive at mark. These are observed favourable excursions, not realised profits or evidence that any particular causal exit captures them. Totals for EMA/SG sum parallel hypothetical entries, not a portfolio return; no risk cap deliberately. One week only, not independent holdout or a safe live profile.

Run in isolated worktree: README.md prepare with genuine Oct–Dec archive plus native SAR source pinned as described there; python -m research.failure_modes.native_unmanaged. All per-trade observed entry, mark, MFE and MAE in native_unmanaged_results.json. No production manager is used by design. No protective stops in this experiment; not a deployable trading configuration.
