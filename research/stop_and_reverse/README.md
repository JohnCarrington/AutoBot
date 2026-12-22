# Stop-and-reverse comparison (research only, 22 December 2026)
Report: `stop_and_reverse_comparison_20261222.md` in autobot_reports. Rules fixed in advance: `PREREGISTRATION.md`.
Needs numpy, scikit-learn and gcc (`~/venvs/research-numpy`); ticks are read from the private copies named in `sar.py`.

    python test_sar.py                      # look-ahead, fills, parity
    python day22.py                         # 22 December, every setting
    python year.py 2024 [07:00 20:30]       # a year or `broker`; show.py prints it
    python freeze.py                        # choice on 2024 -> frozen.json
    python corrections.py 2024              # 1,450 corrected versions; corrshow.py prints them
    python judge.py; python model.py; python pullback.py 2024; python export.py
