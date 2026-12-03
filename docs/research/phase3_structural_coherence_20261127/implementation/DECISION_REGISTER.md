# Phase 3: implementation decision register (closed)

> **Status update, 3 Dec 2026 (owner).** C2 is retained in production, and Phase 3 is not to be reinstated in its
> entirety. Each decision below is now recorded as either *superseded*, where C2 covers it, or *approved, not
> deployed*. See "Status after C2" at the end. The rest of this record is kept as it stood on 28 Nov.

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

## Status after C2 (owner, 3 Dec 2026)

Production is `7f18c14` = `fc127e1` + C1 (`fadf228`, execution integrity) + C2 (`0d77095`, `stp/alignment.py`, STP
structural alignment). It went live on 2 Dec 2026 at 08:01:11 UTC with STP authorisation (Stage B) on.

On 1 Dec 2026 production was rolled back to `fc127e1`. The owner's brief that day said not to reinstate Phase 2 or
Phase 3. On 3 Dec the owner decided:
- C2 is retained in production;
- Phase 3 is not reinstated in its entirety;
- Phase 3 is recorded as superseded where C2 covers it, and the remaining functionality stays **approved but not
  deployed**.

Not every decision was formally superseded. The reason given was to avoid discarding approved functionality before
establishing whether it could still improve trading performance.

C2 replay, 23 Nov – 1 Dec, against `fc127e1`:

| | `fc127e1` | C2 |
|---|---|---|
| Net | +93.2 pips | +232.6 pips |
| Maximum drawdown | 162.4 | 63.8 (60.7% lower) |

### Superseded

**By C2:**

| Decision | What covers it | Difference that remains |
|---|---|---|
| D-1: one common check for all ten strategies in `Trading._place` | C2 is one check in `_place` for every strategy | C2 runs only while STP authorisation is on. Running independently of Stage B is kept under D-10 below |
| D-2: OD-18 A overruled for an unresolved opposing zone | C2 refuses ungated entries into an unresolved opposing zone | none |
| D-3: zone roles from STP's labels and lifecycle only | C2 uses the same principle | none |
| D-4: at, or past, an unresolved opposing zone, judged per opportunity | C2 refuses each live opposing opportunity whose zone the entry has reached by STP's 3-pip touch rule, or passed | C2's "past" is unbounded: no limit at the zone's own `zone_break_close`. Breaks are caught up by the pre-Phase-2 `_catch_up` |
| D-9 (fail-open part): STP unavailable lets trades through | C2 records "not checked" and refuses nothing | The separate UNKNOWN state is kept below |
| D-11: breakouts follow the same rule | C2 applies to every strategy | none |
| D-16: refuse-only, after the STP gate, before the safety rules | C2 has the same layering | C2 sits before the entry filters, not after them |
| D-17 (barrier part): ended opportunities are never barriers | C2 judges WAITING and ACTIVE opportunities only | The S7 naming is kept below |

### Approved, not deployed

This functionality is not provided by C2, and it stays approved. The 1 Dec 2026 rollback was an operational
decision, not a withdrawal of approved design decisions (owner, 3 Dec 2026).

Any future implementation of these decisions requires all of:
1. reassessment against the current architecture;
2. evidence of trading benefit;
3. testing;
4. the owner's explicit approval.

| Decision | Functionality |
|---|---|
| D-5, with D-19 and D-21 | Contested-zone exemption (S5) for reversal-family strategies on their own rejection candle, judged per opportunity by direct overlap. This includes Range's pierce candle (D-19) and the rule that a broken agreeing zone never pairs (D-21). C2 exempts only ideas Stage B has authorised, which means the three gated strategies |
| D-6 | Opposite open positions recorded with every structure decision, decision-free. Related: the 2 Dec P1 proposal is awaiting the owner |
| D-8 | The approaching state (S3) recorded |
| D-9 (visibility part) | UNKNOWN as its own state in the decision journal, dashboard and daily counts, never shown as neutral |
| D-10 | A dedicated `STRUCTURAL_COHERENCE` switch, off if left out, so the check can run independently of STP authorisation |
| D-13 | The rejection candle emitted by every strategy (WP-2). Production emits it only for bounce 5m and level reversal, and only while STP authorisation is on |
| D-15 (WP-4) | Structure reporting: the `structure` field in trade records, the dashboard view, and the daily summary counts |
| D-17 (naming part) | S7 naming from STP's held breaks |
| D-12 | Build on the reviewed Phase 2 lifecycle (lineage and data-gap records). Production is `fc127e1` + C1 + C2, without Phase 2 |
| D-14 | An unreconciled opportunity stays a barrier and is never resolved on unreconciled or incomplete evidence (S4(d) *unverifiable*). Note: the 1 Dec regression investigation found it producing a lasting S4(d) block after IG-unrecoverable candles on 29–30 Nov |
| D-18 | V-1 Option A: incomplete evidence (PD-5 or an unrecognised reason) never gives S5, or S6 from BROKEN |
| D-20 | R1 correction: an unverifiable agreeing zone break, with the entry at or past the zone, is S4(d) |
| D-7 | No room-to-level rule. Nothing to build, and production complies |
| D-22, D-23, D-24 | Kept as records. V-2 to V-5 and V-7 apply to the Phase 3 code if any of it is used. Under D-24, the WP-6 exclusion holds. The Phase 2 13:05 withholding stays with D-12 |

**Not deployable as built.** The Phase 3 code on this branch (`f04bf22` runtime) descends from `695cfed` and
assumes Phase 2's lineage and data-gap records. Any of the approved functionality would have to be ported onto the
production base `7f18c14`, alongside C2, and then tested and reviewed again. The procedure in
DEPLOYMENT_AND_ROLLBACK.md no longer applies as written.
