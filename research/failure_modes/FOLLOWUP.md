# Failure-mode follow-up — 25 December 2026
Research branch only; no production changes. Previous two-week results in README.md.
 
## Actual code correction
The M5 phase label is a persistent state, not an event. Lifecycle formerly cleared a failure lock on a stale restored/reclaimed phase; a second failed extension carrying the same phase label could be missed. The defining structure event's known timestamp now propagates through pair_assessment to M5Fact; restoration requires evidence known strictly after the stop, and a fresh failure with the same phase label is recognised. Future evidence is rejected. Legacy no-timestamp records infer freshness only on a changed phase/identity, not repeated label. Four focused tests passed, plus eight previous admission tests. Full suite and broker integration not run. Native EMA B source untouched. This correctness fix did not change any of the 79 candidate admission decisions or ledgers in the paired Dec 1–5 replay: identical trades and pips before and after.
 
## Additional diagnostic week (Dec 1–5, 2025)
Real archived bid/ask ticks; additional Oct 26–31 files verified against manifest; 3,160,026 accepted ticks for Oct 26 through Dec 19, 600 completed H1 and 7199 M5 at replay warm-up anchor. H4 structure had no Williams confirmation until Dec 3 (not filled by proxy). 79 native candidates; native H1 confirmation rechecked for EMA. Same exact triggers before/after lifecycle correction, duplicate time/direction prevented. Original research execution simulator, not production parity. Separate GBPUSD strategies, no six-pair context, no overnight charges. Historical sample not unseen out-of-sample.
 
| Strategy | Native | Previously proposed change | Difference |
|---|---:|---:|---:|
| EMA B | +48.0 (3 trades) | +30.0 (1 trade), own lifecycle/Fix B + late veto | -18.0 |
| Slow Grind | +74.6 (26 trades) | +9.7 (1 trade), historical D1 + own lifecycle/Fix B | -64.9 |
| ATR x8 daily | +62.2 | +62.2, news handling | 0.0 |
| Swing | +10.1 marked | +10.1, early-reversal late veto | 0.0 |
 
Additional comparisons: SG historical D1 alone +26.8; D1 + Fix B +41.8; blanket no consolidation +3.3; ATR governing gate no trades; held ATR marked -75.4; slow-only swing marked +29.9. Native EMA/SG costs stressed by another pip per trade yield +45.0/+48.6. Swing carries positions and uses executable mark, initialisation now Oct 26 unlike prior two-week runs.
 
Combined diagnostic windows (not portfolio P&L): native EMA +42.8; late-veto candidate +47.9 (only three trades, +44.9 at extra 1 pip each); native SG +10.5; historical D1 + own lifecycle/Fix B +28.4; ATR day -36.2; ATR day news +46.4. Last two figures compare unchanged original ATR x8 signal algorithm, with and without historical simulator's already-existing news admission/close policy; not an independent proof, a single 86.1 pip trade dominates. ATR original follower has no separate protective stop; not ready for broker deployment. Swing not summed due to changed earlier initialisation anchor.
 
## Management experiment, two previous weeks
The existing movement-exit code was replayed causally on native admissions (original protective stop, take-profit, profit lock retained). EMA total -5.2 to +2.1; the late-veto trial unchanged +17.9. SG -64.1 to -131.7; the D1/lifecycle/Fix B trial +18.7 to +8.2. Do not introduce a universal structural trailing exit on that basis. Earlier source snapshots were reused rather than recomputed with October warm-up.
 
## Decisions and limits
Keep the verified shared lifecycle correction in research. Do not adopt an unconditional late-entry veto or D1 alignment as a mandatory rule; each sacrifices winning trades. The prior EMA pullback research is indeed the actual native B trigger; observed losses can still occur after direction is confirmed (late extension or failed continuation). H1 open-time check found no extra failures on earlier samples. Movement trigger path and native admission are separate: any future integrated replay must preserve native gates rather than use a raw candidate as an order. No new weekly/daily/H4 alignment requirement. No portfolio, live manager, IG execution, or genuine seven-pair replay has been verified here. No strategy is proven profitable.
 
## Reproduce
Use README.md data instructions, adding manifest-checked Oct 26–31 files. Run prepare (long_candles). For paired comparison use the pre-fix lifecycle and pair_assessment from 09e72f336fa255d28f3591b57cee9b2d3a1f767e on an isolated worktree then restore the fixed files. Run FAILURE_PREFIX=third_week_before python -m research.failure_modes.audit_third_fixed and the same prefix with compare_third. Repeat with FAILURE_PREFIX=third_week_fixed. Run trend_third with fixed snapshots and pinned original C source as in README.md. Management replay consumes prior two weeks' original pre-October audit/snapshots as in README.md. Run python -m unittest research.failure_modes.test_lifecycle_provenance research.failure_modes.test_admission.
