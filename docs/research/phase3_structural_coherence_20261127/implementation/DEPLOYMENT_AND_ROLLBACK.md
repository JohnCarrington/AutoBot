# Phase 3: deployment and rollback procedure (structural coherence)

> **No longer applicable as written (3 Dec 2026).** Production is `7f18c14` (`fc127e1` + C1 + C2), not `695cfed`,
> so the fast-forward step does not apply. Any approved but undeployed Phase 3 functionality would first need to be
> ported onto the production base and reviewed again. See [DECISION_REGISTER.md](DECISION_REGISTER.md), "Status after C2".
> The text below is kept as it stood on 28 Nov.

**Not authorised.** This is the procedure for when the owner separately approves deployment. The independent review
is complete and accepted, and all implementation decisions are approved (28 Nov 2026, [DECISION_REGISTER.md](DECISION_REGISTER.md)).
Nothing here has been carried out.

**Deployment candidate.** The head of `structural-coherence` that carries this closure record. Its runtime code is
identical to `f04bf22c87955cbfaa4ce70b32257c2c3371dc7e`; the commits after `f04bf22` are documentation only. The
procedure was rechecked at closure and still applies: the candidate descends from `695cfed`, and no step changed.

Production stays on `695cfed`, with STP authorisation OFF and `STRUCTURAL_COHERENCE` absent (off).

## 1. Preconditions

1. The independent review of the Phase 3 implementation is complete, and any findings are fixed and re-reviewed.
   **Met, 28 Nov 2026:** review of `f04bf22` accepted; V-1 and V-6 decided (Option A each).
2. The Phase 2 Sunday-opening validation (Phase 2 deployment report §8, 29 Nov from 22:00 UTC) is complete, and the
   Phase 2 session reports nothing outstanding. This includes the Monday rollover validation. **Not yet met.**
2a. The owner has issued a separate deployment approval for Phase 3. **Not yet given.**
3. On the reviewed commit, the full suite and the opt-in full replay (`STP_FULL_REPLAY=1`) are green. They are run
   alone, never alongside another pytest in the shared checkout. **Met for `f04bf22`:** 3140 passed and 9 skipped;
   opt-in 39 passed (`review_20261128/regression_after_review.txt`). Rerun on the candidate on the deployment day.
4. The owner has chosen the deployment time. It must be outside an open trade's life, or the owner accepts the open
   trades. Weekend or after the 20:30 UK last entry is preferred. The deployment needs no IG call, and **no concurrent
   IG session is opened**.
5. `git -C /opt/autobot status` shows no uncommitted bot code from another session.

## 2. Steps (the owner restarts; no sudo here)

1. **Backup** to `/home/autobot/backups/deploy-structural-coherence-<UTC timestamp>/`:
   - `.env` (mode 600) and `config/settings.toml`;
   - a `data-state.tgz` of data/planner, orders, records, trade_manager and trading;
   - a git bundle of `/opt/autobot` and `SHA256SUMS`.

   Verify the backup with `sha256sum -c`.
2. **Rollback tag** on the live commit: `git -C /opt/autobot tag pre-structural-coherence-<YYYYMMDD> 695cfed`, then
   push the tag.
3. **Code.** Fast-forward `/opt/autobot` to the deployment candidate on `structural-coherence`. Then confirm
   `git diff --stat f04bf22 HEAD -- . ':!docs'` is empty. The candidate descends from
   `695cfed`, so `git merge --ff-only` is enough. Confirm with `git log -1`.
4. **Switch.** Add one line to `/opt/autobot/.env`: `STRUCTURAL_COHERENCE=on` (D-10: off if left out). Do not change
   any other switch. In particular `STP_AUTHORISES_ENTRIES` stays `off`; re-activating it is a separate owner
   decision (O-5).
5. **Restart.** The owner stops and starts `autobot-prices`. The dashboard restart (for the WP-4 display) is
   separate and is also the owner's.
6. **Verify at start-up and through the first trading hour.** These are read-only checks:
   - The start-up log is clean, and the dashboard status shows "Structural coherence on".
   - Every idea that reaches `_place` has exactly one structure decision: `structure assessed`, `structure refused`
     or `structure unknown`. A permitted idea's steps carry one `structure:` line.
   - Every `structure refused` is checked by hand against `data/planner/GBPUSD/current.json` as it stood. The refusal
     must name the unresolved opportunity and its form (a, b, c, d). An *unverifiable* refusal must carry Phase 2's
     own reason text.
   - Any `structure unknown` matches one of the gate's unavailability reasons. The dashboard shows it as
     "structure unknown", never as "neutral".
   - The STP gate stays off. No `STP authorised` or `STP refused` lines appear while `STP_AUTHORISES_ENTRIES=off`.
   - The order journal: `structure: watch and wait` refusals write no `sending` row, and rule 11's keys are untouched.

No shadow running, shadow comparison or parallel deployment. Only the live demo decides the effect.

## 3. Rollback (smallest first)

| Level | Action | Effect |
|---|---|---|
| R-1 | Set `STRUCTURAL_COHERENCE=off` in `.env` (or delete the line), then the owner restarts `autobot-prices` | The check is skipped. `_place` behaves exactly as on `695cfed`: no structure decision, no steps line, no `structure` field in new trade records (tested: `test_with_the_switch_off_every_strategy_opens_exactly_as_before`, the full suite with the switch off). WP-2's `rejection_candle` context field stays; it is a context field that no rule reads while STP authorisation is off. |
| R-2 | `git -C /opt/autobot reset --hard pre-structural-coherence-<YYYYMMDD>`, then the owner restarts | The code is back on `695cfed`. Journal lines already written stay as history. Older code ignores the `structure` field of trade records it reads back. |
| R-3 | Restore the backup files | Only if data were touched. The SCA writes only journal lines (decisions.jsonl, and the `structure` field in trades.jsonl), so this is not expected. |

The SCA keeps no state of its own: no file, queue or timer. Rolling back needs no data migration.

## 4. What deployment does not change

- STP's methodology, files or lifecycle.
- The STP gate (off), Phase 2 lineage and duplicate protection.
- The strategies' confirmations, entries, stops and take profits.
- Trade management, the safety rules, broker interaction, market hours and news windows.
