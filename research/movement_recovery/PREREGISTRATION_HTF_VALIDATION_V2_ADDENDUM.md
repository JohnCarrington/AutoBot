# Pre-registration v2: addendum on archive identity

Written 20 Dec 2026 at about 19:05 UTC.

When this addendum was written, the only thing read from the archive was the list of member names. No label, price or provenance file had been opened. The frozen pre-registration (sha256 a72e197eabfdc1ae27e874d0cada970140c12484cecec31416ae2d58addcc755) and the scorer `htf_prereg_v2.py` (ad7c1cc0…) are unchanged.

## The archive

- Path: `/home/autobot/research/inbox/GBPUSD_H4_C3_Combined_Trend_20261219.zip`.
- sha256: **7bb4e2f6f359d1679ca0fa2dd7e35cc6df3c6a2684c16bc40f3015f3b4af1a90**, with 119 entries.
- It was retrieved by the coordinator from AutoBot branch `transfer-htf-c3-20261220`. That branch has not been merged.

## Members the frozen scorer reads

These are the `input/` names that match the frozen pattern. They are read into memory only.

- **Labels:**
  - `development_reference.csv` and `later_reference.csv`;
  - `development_expected_bars.csv` and `later_expected_bars.csv`;
  - `development_expected_events.csv` and `later_expected_events.csv`.
- **Price bars, structural input:** `development_h4.csv`, `later_h4.csv` and `november_mid.csv`.
  - The `*_h4.csv` files are needed for the hash, bar-count and C1 replay checks, and for origin prices.
  - `november_mid.csv` matches the pattern but is not used by any measure.

Every other member is never opened by the scorer. Among them:
- the excluded profitability and trade-management material (equity, monthly, summary, campaigns, guard_decisions, accounting, trial, `*.log`, and every `results*/` folder);
- `reference_labels.json`, `*_opening_times.csv`, `ig_h4.json`, and the `november_buy` and `november_sell` files.

## Added provenance step (the coordinator's order, 20 Dec)

This step runs before verification and scoring, using `htf_prereg_v2_provenance.py`.

1. **Hash check.** For each member the scorer uses, its sha256 is compared with its entry in the archive's `c3_combination/SHA256SUMS` and `c3_combination/frozen_inputs.sha256`, where it is listed there. Entries for any other member are not checked: those members are not used.
2. **Extraction.** The used members are extracted, untracked, to `research/movement_recovery/input_htf_v2/`. The archive and the extracted files are not committed.

If a listed hash does not match, nothing is scored.

The verification in section 2 of the pre-registration and the scoring then run exactly as frozen.
