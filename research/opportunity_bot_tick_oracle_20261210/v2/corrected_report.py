"""Produce the corrected trading-result report against the +5h rebuilt cache.

Inputs (already written by the preceding pipeline):
  results/session_classes.csv                (+5h-corrected classification; 170 COMPLETE days in window)
  results/post_entry_paths.parquet           (+5h-corrected frozen signals)
  results/simple_profit_capture_trades.csv   (+5h-corrected trade CSV; produced by simple_profit_capture.py)
  results/simple_profit_capture.pre-5h-20261210_trades.csv (original — for identical-dates comparison)
  results/session_classes.pre-5h-20261210.csv (original — for identical-dates comparison)

No strategy or parameter changes.

Outputs:
  results/corrected_headline.csv       one row per primary config: totals, daily avg/median, win rate, PF, >=100p days
  results/corrected_annual.csv         totals per year per primary config
  results/corrected_monthly.csv        totals per month per primary config
  results/corrected_vs_original.csv    identical-date comparison (162-day intersection)
  results/corrected_new_dates_only.csv results restricted to newly eligible dates

Prints a short human summary.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd

RESULTS = Path("/mnt/volume_lon1_1778405456698/opportunity_bot/repo/research/opportunity_bot_tick_oracle_20261210/results")
PRIMARY = [("ML", "frozen", "20", "NONE"),
           ("ML", "frozen", "15", "NONE"),
           ("ML", "frozen", "30", "20"),
           ("session", "10_london", "30", "NONE"),
           ("session", "14_new_york", "30", "NONE"),
           ("session", "06_grind", "30", "NONE"),
           ("session", "16_reversal", "30", "NONE"),
           ("session", "all_four", "30", "NONE")]


def _cells(trades: pd.DataFrame, dates: list[str], mode: str) -> pd.DataFrame:
    rows = []
    date_set = set(dates)
    for family, label, target, stop in PRIMARY:
        s = trades[(trades.family == family) & (trades.label == label) &
                   (trades.target == target) & (trades["stop"] == stop) &
                   (~trades.end_quote_limited)]
        chosen = []
        for d, g in s.groupby("date"):
            until = -1
            for row in g.sort_values("entry_ns").itertuples(index=False):
                if mode == "one_position" and row.entry_ns < until:
                    continue
                chosen.append(row); until = row.exit_ns
        df = pd.DataFrame(chosen, columns=s.columns)
        df_in = df[df.date.isin(date_set)] if len(df) else df
        daily = df_in.groupby("date").pnl.sum().reindex(sorted(date_set), fill_value=0.0)
        wins = df_in.pnl[df_in.pnl > 0]
        losses = df_in.pnl[df_in.pnl < 0]
        rows.append(dict(family=family, label=label, target=target, stop=stop, mode=mode,
            days=len(dates), trades=len(df_in), wins=len(wins), losses=len(losses),
            gross_win=round(float(wins.sum()), 2),
            gross_loss=round(float(losses.sum()), 2),
            net=round(float(df_in.pnl.sum()), 2),
            net_per_day=round(float(df_in.pnl.sum() / len(dates)), 3) if dates else None,
            median_day_pnl=round(float(daily.median()), 3),
            win_rate=round(len(wins) / len(df_in), 4) if len(df_in) else None,
            profit_factor=round(float(wins.sum() / -losses.sum()), 3) if len(losses) else None,
            days_ge_100=int((daily >= 100).sum())))
    return pd.DataFrame(rows)


def _by_bucket(trades: pd.DataFrame, bucket_fn, mode: str) -> pd.DataFrame:
    rows = []
    trades = trades[~trades.end_quote_limited].copy()
    trades["bucket"] = trades["date"].map(bucket_fn)
    for family, label, target, stop in PRIMARY:
        s = trades[(trades.family == family) & (trades.label == label) &
                   (trades.target == target) & (trades["stop"] == stop)]
        for bk, bg in s.groupby("bucket"):
            chosen = []
            for d, g in bg.groupby("date"):
                until = -1
                for row in g.sort_values("entry_ns").itertuples(index=False):
                    if mode == "one_position" and row.entry_ns < until:
                        continue
                    chosen.append(row); until = row.exit_ns
            df = pd.DataFrame(chosen, columns=bg.columns)
            if df.empty: continue
            daily = df.groupby("date").pnl.sum()
            wins = df.pnl[df.pnl > 0]
            losses = df.pnl[df.pnl < 0]
            rows.append(dict(bucket=bk, family=family, label=label, target=target, stop=stop, mode=mode,
                             days=int(daily.shape[0]), trades=len(df),
                             wins=len(wins), losses=len(losses),
                             gross_win=round(float(wins.sum()), 2),
                             gross_loss=round(float(losses.sum()), 2),
                             net=round(float(df.pnl.sum()), 2),
                             net_per_day=round(float(df.pnl.sum() / daily.shape[0]), 3) if daily.shape[0] else None,
                             median_day_pnl=round(float(daily.median()), 3),
                             win_rate=round(len(wins) / len(df), 4) if len(df) else None,
                             profit_factor=round(float(wins.sum() / -losses.sum()), 3) if len(losses) else None,
                             days_ge_100=int((daily >= 100).sum())))
    return pd.DataFrame(rows)


def main():
    sess_new = pd.read_csv(RESULTS / "session_classes.csv")
    sess_old = pd.read_csv(RESULTS / "session_classes.pre-5h-20261210.csv")
    window = (sess_new.date >= "2025-07-01") & (sess_new.date <= "2026-03-31")
    new_complete = sorted(sess_new.loc[window & (sess_new.session_class == "COMPLETE"), "date"].astype(str).unique())
    old_window = (sess_old.date >= "2025-07-01") & (sess_old.date <= "2026-03-31")
    old_complete = sorted(sess_old.loc[old_window & (sess_old.session_class == "COMPLETE"), "date"].astype(str).unique())

    intersect = sorted(set(new_complete) & set(old_complete))
    new_only  = sorted(set(new_complete) - set(old_complete))
    dropped   = sorted(set(old_complete) - set(new_complete))
    print(f"Universe sizes: new COMPLETE={len(new_complete)}  old COMPLETE={len(old_complete)}  intersect={len(intersect)}  new_only={len(new_only)}  dropped={len(dropped)}")

    tr_new = pd.read_csv(RESULTS / "simple_profit_capture_trades.csv")
    tr_new["entry_ns"] = tr_new["entry_ns"].astype(np.int64)
    tr_new["exit_ns"] = tr_new["exit_ns"].astype(np.int64)
    tr_new["end_quote_limited"] = tr_new["end_quote_limited"].astype(bool)

    tr_old_path = RESULTS / "simple_profit_capture_trades.pre-5h-20261210.csv"
    if tr_old_path.exists():
        tr_old = pd.read_csv(tr_old_path)
        tr_old["entry_ns"] = tr_old["entry_ns"].astype(np.int64)
        tr_old["exit_ns"] = tr_old["exit_ns"].astype(np.int64)
        tr_old["end_quote_limited"] = tr_old["end_quote_limited"].astype(bool)
    else:
        tr_old = None
        print("WARNING: no pre-5h trades CSV; identical-dates comparison will be skipped")

    # Headline on the new full 170-day universe
    head_rows = []
    for mode in ("independent", "one_position"):
        hd = _cells(tr_new, new_complete, mode=mode)
        hd["denom_label"] = f"NEW_FULL_{len(new_complete)}"
        head_rows.append(hd)
    headline = pd.concat(head_rows, ignore_index=True)
    headline.to_csv(RESULTS / "corrected_headline.csv", index=False)

    # Annual + monthly on new universe
    annual = pd.concat([_by_bucket(tr_new[tr_new.date.isin(new_complete)],
                                    lambda d: d[:4], "independent"),
                        _by_bucket(tr_new[tr_new.date.isin(new_complete)],
                                    lambda d: d[:4], "one_position")], ignore_index=True)
    annual.to_csv(RESULTS / "corrected_annual.csv", index=False)
    monthly = pd.concat([_by_bucket(tr_new[tr_new.date.isin(new_complete)],
                                     lambda d: d[:7], "independent"),
                         _by_bucket(tr_new[tr_new.date.isin(new_complete)],
                                     lambda d: d[:7], "one_position")], ignore_index=True)
    monthly.to_csv(RESULTS / "corrected_monthly.csv", index=False)

    # Identical dates comparison
    comparison = None
    if tr_old is not None and intersect:
        cmp_rows = []
        for mode in ("independent", "one_position"):
            new_c = _cells(tr_new, intersect, mode=mode).copy()
            new_c["tag"] = "corrected"
            old_c = _cells(tr_old, intersect, mode=mode).copy()
            old_c["tag"] = "original"
            cmp_rows.append(pd.concat([old_c, new_c], ignore_index=True))
        comparison = pd.concat(cmp_rows, ignore_index=True)
        comparison.to_csv(RESULTS / "corrected_vs_original.csv", index=False)

    # Newly eligible dates only
    new_only_rows = []
    if new_only:
        for mode in ("independent", "one_position"):
            c = _cells(tr_new, new_only, mode=mode).copy()
            c["denom_label"] = f"NEW_ONLY_{len(new_only)}"
            new_only_rows.append(c)
        new_only_table = pd.concat(new_only_rows, ignore_index=True)
        new_only_table.to_csv(RESULTS / "corrected_new_dates_only.csv", index=False)
    else:
        new_only_table = None

    # Summary print
    print()
    print(f"=== HEADLINE ({len(new_complete)} COMPLETE days; eql excluded) ===")
    hd_ind = headline[headline["mode"] == "independent"]
    print(hd_ind[["family", "label", "target", "stop", "days", "trades", "wins", "losses",
                  "gross_win", "gross_loss", "net", "net_per_day", "median_day_pnl",
                  "win_rate", "profit_factor", "days_ge_100"]].to_string(index=False))
    print()
    print("=== ONE-POSITION MODE ===")
    hd_op = headline[headline["mode"] == "one_position"]
    print(hd_op[["family", "label", "target", "stop", "days", "trades",
                  "net", "net_per_day", "win_rate", "profit_factor", "days_ge_100"]].to_string(index=False))

    print()
    print(f"=== ANNUAL (independent, {len(new_complete)}-day corrected universe) ===")
    ai = annual[annual["mode"] == "independent"].sort_values(["family", "label", "bucket"])
    print(ai[["bucket", "family", "label", "target", "stop", "days", "trades", "net", "net_per_day",
              "win_rate", "profit_factor", "days_ge_100"]].to_string(index=False))

    print()
    print(f"=== MONTHLY (independent, {len(new_complete)}-day corrected universe) ===")
    mi = monthly[monthly["mode"] == "independent"].sort_values(["family", "label", "bucket"])
    print(mi[["bucket", "family", "label", "target", "stop", "days", "trades", "net", "net_per_day",
              "win_rate", "profit_factor", "days_ge_100"]].to_string(index=False))

    if comparison is not None:
        print()
        print(f"=== CORRECTED vs ORIGINAL on {len(intersect)} identical dates (independent) ===")
        ci = comparison[comparison["mode"] == "independent"].sort_values(["family", "label", "tag"])
        print(ci[["family", "label", "target", "stop", "tag", "trades", "net", "net_per_day",
                  "win_rate", "profit_factor", "days_ge_100"]].to_string(index=False))

    if new_only_table is not None:
        print()
        print(f"=== NEWLY ELIGIBLE DATES ONLY ({len(new_only)} days; independent) ===")
        print(new_only_table[new_only_table["mode"] == "independent"][
            ["family", "label", "target", "stop", "days", "trades", "net", "net_per_day",
             "win_rate", "profit_factor", "days_ge_100"]].to_string(index=False))

    print()
    print("Written:", ", ".join(sorted(p.name for p in RESULTS.glob("corrected_*.csv"))))


if __name__ == "__main__":
    main()
