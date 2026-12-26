# v1.15 original 12-slot replay recovery — 26 December 2026

**Research only. No production change or deployment.** Source baseline is `0676b4c07a4ad608d6dd9f32ab629b7da84435ab`, the direct child of the owner's linked `5f75e72a7a287e3cc084263287024b7003c2f1c8` (10 slots). The only baseline commit difference is 10 → 12 in `config/settings.toml`; this recovery adds only files under `acceptance/replay_recovery_20261226/`. All 298 frozen runtime file Git blob hashes were verified before the original control and after the warm-up correction.

## Proven evidence

* 17 December 2025 control: **+699.25 net pips**, 16 trades (11 wins, 1 loss, 4 flat), 76,697 ticks, peak 11 positions. Complete 16-row control ledger matched the original, including entry/exit timestamps, prices, trade management and individual P&L. Independent paper order journal reconciliation passed.
* 211 of 212 unique original input files recovered byte-for-byte, including all 200 original candle files, nine original tick files, original calendar receipt assumptions and candle metadata repair. Missing original economic event JSON is the only original input not recovered. Both control and new-week reconstructed calendars are explicitly qualified in the evidence; scheduled event receipt-time masking and production news rules remain unchanged.
* First 1–5 Dec attempt is **discarded**: original archive starts 26 Oct and could not establish the production 4h Williams campaign on 1–3 Dec. Interrupted/partial week results are not evidence of strategy profitability. No full corrected weekly result exists yet.
* Recovered additional genuine 20–24 Oct raw archives from the owner's private research-data branch. Their independently audited clock correction is UTC+4h, whereas every already recovered candle and tick input remains byte-identical (including original frozen conversion convention). Added 1356 M5, 113 H1, 29 H4, 5 D1, 1 W1 candles; incomplete earlier parent candle counts retained. No synthetic data, no entry rule or trade-management change. Native production H4 warm-up passes at midnight all five days: 1–3 Dec down, 4–5 Dec up. A full native 1 Dec 00:00–00:05 startup test processed all 500 ticks and confirmed `ready=true`, `waiting_for=[]` (not a profitability test).
* Portable archive preflight tested: assembled 211 frozen union, 209 control and 230 extended week files; verified each against SHA-256; native H4 readings reproduced exactly. `prepare_warmup.py` independently reconstructed all 230 extended input files byte-identically from the original week tree and five raw archives. Control/startup verification routines tested against the existing fresh 17 Dec and 1 Dec native output. The new CLI's full five-day orchestration has not been executed.

## Repository layout and inputs

Private market data and paper order evidence are stored separately: `JohnCarrington/AutoBot_161`, branch `research-data/replay-recovery-20261226`, commit **`e25f3ec47861a2f3e2182f214e0feccb11d97203`**, folder `research/replay_recovery_20261226/`. The 18 private archive parts are checksum-verified Git blobs. The private archive contains 240 unique content-addressed files, the three input-set manifests, and private control paper trade/order journals and tick trace. It contains no live order/credential data. `evidence/private_archive_manifest.json` gives the exact part ordering, byte counts and SHA-256; `evidence/input_manifest.json` gives every individual input checksum. Full market data was deliberately not copied to this public repository.

## Reproduction (paper only)

Install the frozen repository's requirements in an isolated Python 3.12 environment. Check out this research commit and the private archive commit (access required). Set `ARCHIVE` to the retrieved `research/replay_recovery_20261226` folder, and `WORK` to a separate fresh local directory. Run from the AutoBot checkout:

```bash
python acceptance/replay_recovery_20261226/run_recovered.py preflight --archive-dir "$ARCHIVE" --work-dir "$WORK"
python acceptance/replay_recovery_20261226/run_recovered.py control   --archive-dir "$ARCHIVE" --work-dir "$WORK"
python acceptance/replay_recovery_20261226/run_recovered.py startup   --archive-dir "$ARCHIVE" --work-dir "$WORK"
python acceptance/replay_recovery_20261226/run_recovered.py week      --archive-dir "$ARCHIVE" --work-dir "$WORK"
```

`preflight` verifies code, archive, input checksums and all five native H4 warm-up readings. `control` invokes the unchanged native `acceptance/box.py` and `acceptance/replay_strategy_management.py` (not the alternative `acceptance/replay.py`) and fails unless the original exact 16-trade ledger, counts and +699.25 pips reconcile. `startup` runs a five-minute whole-engine check. `week` requires the new control and startup outputs, runs each day separately and sequentially to avoid the memory termination encountered with parallel execution, verifies first M5 readiness, closes all positions, checks tick and candle counts, and independently reconciles paper order and trade journals. Uses original arguments `--fast --light`, `ACCEPTANCE_WORKERS=1`, `ACCEPTANCE_NO_REUSE=market_structure.htf:Live.warmed`, 00:00–21:00 UTC, unchanged end-of-day close at 20:30 UK, and consolidated switches. No production `.env` or live broker use. The launcher will not overwrite a partial replay; move an incomplete run aside before retrying. Separate daily cold starts. `prepare_warmup.py` is the portable version of the exact supplementary candle construction; the ready-to-run week input set is already archived and checksum-pinned.
