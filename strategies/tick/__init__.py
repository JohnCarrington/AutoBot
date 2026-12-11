"""The two tick strategies (owner, 11 December 2026: LSR and Momentum into production; integration review
autobot_reports 2f1680c, corrected-clock reproduction 417f1e4).

They recognise on every received tick (never on candles), each with its own trading hours on the UK clock, and manage
their trades on every tick with their own researched exits (no take profit). The pure parts are here:

  * session.py   the UK wall-clock windows of each strategy (summer = BST, winter = GMT), from the settings;
  * lsr.py       LSR recognition (local_swing_reversal_v1_fix) and its trade management (I profile 18/20/10/35);
  * momentum.py  Momentum recognition (tf_momentum R 30, K 60) and its non-latching ratchet (ratchet_30_10_20);
  * replay.py    the research's conventions around them (2-tick entry and exit delay, 0.3 slippage, the busy rule),
                 for the parity proof and for checking logged broker ticks. Never used by live trading.

Each function mirrors the reference port (autobot_reports lsr_momentum_integration_review_20261211_port.py and
tz_audit_d00/port.py) expression for expression, so the same numbers give the same answers, in float (parity) and in
the broker's Decimal points (live).
"""

LSR, MOMENTUM = "LSR", "Momentum"
TICK_STRATEGIES = (LSR, MOMENTUM)
NS = 1_000_000_000
