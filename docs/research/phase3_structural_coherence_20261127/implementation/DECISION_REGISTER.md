# Phase 3: implementation decision register (closed)

**Status: all Phase 3 implementation decisions approved by the owner, 28 November 2026. Phase 3 development is
closed. Not deployed; deployment needs the owner's separate approval (see [DEPLOYMENT_AND_ROLLBACK.md](DEPLOYMENT_AND_ROLLBACK.md)).**

The design decisions D-1 to D-17 are recorded in `05_DECISION_REGISTER.md` on branch
`research/phase3-structural-coherence-20261127` at `1964fc2` (revision 2), approved on 28 November 2026. That file
is the design record and is left unchanged. This register records the decisions taken during implementation and
review, and closes them.

## Design decisions

| ID | Decision | Status |
|---|---|---|
| D-1 to D-17 | As in `05_DECISION_REGISTER.md` at `1964fc2`. WP-0 to WP-5 and WP-7 implemented; WP-6 (room to level) excluded, as D-7 decides | **Approved** 28 Nov 2026 (implementation approval). Traced in [TRACEABILITY.md](TRACEABILITY.md) |

## Implementation and review decisions

| ID | Decision | Options | Owner's decision |
|---|---|---|---|
| **D-18** (V-1, review R2) | S5, and S6 from a BROKEN opportunity, are also withheld when STP's catch-up reports *incomplete* evidence (the PD-5 missing-candle reason, or an unrecognised reason), not only when Phase 2 `unreconciled()` is non-empty | A: keep the incomplete-evidence restriction / B: apply the revision 2 text literally | **Option A, approved 28 Nov 2026.** The incomplete-evidence restriction is retained. Evidence: [review_20261128/REVIEW_FINDINGS.md](review_20261128/REVIEW_FINDINGS.md) §R2 |
| **D-19** (V-6, review R4) | The Range strategy's structural interaction (rejection) evidence | A: the pierce candle / B: Range's own red rejection candle / C: either candle / D: both candles | **Option A, approved 28 Nov 2026.** The pierce candle is retained, the same convention as bounce 5m and level reversal. Evidence: REVIEW_FINDINGS.md §R4 |
| **D-20** (review R1) | An agreeing opportunity whose catch-up reports a zone break against the trade on incomplete evidence, with the entry at or past it, is S4(d) *unverifiable* | correction as committed in `f04bf22` | **Accepted** 28 Nov 2026 |
| **D-21** (review R3) | An agreeing opportunity whose catch-up reports a zone break never forms an S5 pair | correction as committed in `f04bf22` | **Accepted** 28 Nov 2026 |
| **D-22** (reviews R2, R4, R5) | Investigation findings and evidence: the publication delay never reaches the check (R2); Range pierce-candle behaviour on the real watcher (R4); real-engine integration, switch off byte-identical to `695cfed` (R5) | accept / reject | **Accepted** 28 Nov 2026 |
| **D-23** (deviations V-2 to V-5, V-7) | As recorded in [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md) §5 | accept / reject | **Approved** 28 Nov 2026 ("all Phase 3 implementation decisions are now approved") |
| **D-24** (previously accepted with no change) | The 27 Nov 16:05 release; Phase 2 withholding the 13:05 BUY republication; the reclassified 13:20–14:23 SELLs; owner closes reported separately; the WP-6 exclusion | — | **Accepted** 28 Nov 2026 (review instruction R1–R5) |

## Closure

- No further implementation changes are required. The accepted runtime code is that of `f04bf22c87955cbfaa4ce70b32257c2c3371dc7e`.
  Commits after it on `structural-coherence` change documentation only.
- `STRUCTURAL_COHERENCE` is off if left out (D-10).
- Production stays on `695cfed` with STP authorisation OFF.
- Deployment waits for:
  1. completion of the Phase 2 Sunday-opening and Monday-rollover validation;
  2. the owner's separate deployment approval.
- Phase 4 and Phase 5 are not started.

## Still outstanding (outside Phase 3)

- **O-1.** IG close evidence for 12 trades, 20–27 Nov.
- **O-2.** The −£23 historical corrections, not applied.
- **O-5.** Re-activating STP authorisation is a separate owner decision.
- **O-6.** How often unverifiable refusals occur on the live demo is unknown. They are counted separately.
