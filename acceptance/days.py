"""The four days and what the market did (the owner's answer key: Stage 1 report, approved 22 December 2026; four days only,
the owner, 22 December 2026). Written from prices and release times only. Times UTC (UK time in December).
`names`: AutoBot's EXISTING classifications that should show each condition (Stage 1 report, section 2). None is new."""
PIP_LEG = 18                                                # the turns the day descriptions were written from (Stage 1, A5)
DAYS = ("2026-12-15", "2026-12-16", "2026-12-17", "2026-12-22")
NO_DAY_YET = ("Strong upward trend", "Consolidation", "Slow grind")
UP, DOWN = "up", "down"
CONDITIONS = [
    dict(name="Ranging", day="2026-12-15", window=("07:00", "17:00"), direction=None, box=("12812.8", "12848.5"),
         market="Moved sideways in about 36 pips. Lows 12814.9 (07:00), 12818.5 (09:40), 12812.8 (12:05). Highs 12848.5 (08:25) and 12844.5 (10:09), then back near the top by late afternoon.",
         names={"analyser": ["ranging"], "hourly": ["ranging"], "regime": ["RANGING"], "PMA": ["range rotation"]}, trade="range"),
    dict(name="Failed breakout", day="2026-12-15", window=("17:08", "20:30"), direction=None, failed_at="18:54",
         market="Rose through the day's ceiling (12849.8) at 17:08, reached 12864.0 at 18:11, was back below it at 18:54 and at 12844.5 by 19:07. A mild example: 14 pips beyond, and price hovered near the line until 20:30.",
         names={"hourly event": ["FALSE BREAKOUT", "breakout attempt failed", "failed breakout extreme"], "PMA": ["failed extension"]}, trade="failed breakout"),
    dict(name="Strong downward trend", day="2026-12-16", window=("07:00", "16:25"), direction=DOWN,
         market="Fell from 12812 to 12727.5. Each bounce was sold: high 12787.8 (10:03), then 12777.0 (14:34); low 12763.5 (09:30), 12735.5 (12:21), 12727.5 (16:25). The whole day spanned 115 pips.",
         names={"analyser": ["trend (strong push)"], "hourly": ["established down trend"], "regime": ["TREND"], "PMA": ["dominant trend continuation"]}, trade="enter and hold"),
    dict(name="Breakout", day="2026-12-16", window=("07:00", "12:21"), direction=DOWN,
         market="Fell through the previous day's low (12812.8) for good on the 07:00 inflation release, after slipping just under it from 05:59. Spiked to 12785.2, bounced to 12812.2, was below 12800 by 07:08 and never got back above 12802.4 that day.",
         names={"hourly event": ["breakout confirmed"], "PMA": ["structural break"]}, trade="enter"),
    dict(name="Trend correction", day="2026-12-16", window=("12:21", "16:25"), direction=None,
         market="Within the fall, bounced 41 pips from 12735.5 to 12777.0 (14:34), then turned down and broke the earlier low at 16:22. A pullback, not a reversal.",
         names={"hourly": ["temporary correction"], "regime": ["CORRECTION"], "4-hour": ["CORRECTION_LIKELY", "CORRECTION_ACTIVE"], "PMA": ["temporary correction"]}, trade="no reversal"),
    dict(name="Trend exhaustion", day="2026-12-16", window=("16:25", "20:30"), direction=None,
         market="The fall stopped making progress. After 12727.5 at 16:25, the next push down reached only 12732.4 (18:01), and price edged up to 12756 by 20:28.",
         names={"4-hour": ["EXHAUSTION"], "regime": ["AT BARRIER"], "PMA": ["exhaustion", "failed extension"]}, trade=None),
    dict(name="Trend reversal", day="2026-12-17", window=("12:01", "20:11"), direction=UP,
         market="The fall of 14 and 16 December ended. Low 12713.4 (12:01), then higher lows at 12721.0 (14:46) and 12721.1 (15:41). Passed the 15:14 high at 15:50 and the 13:24 high at 17:03, reaching 12801.4 at 20:11.",
         any_direction=("hourly", "regime"),   # these name the trend at risk, not the new direction
         names={"analyser": ["possible reversal"], "hourly": ["developing reversal"], "regime": ["REVERSAL RISK"], "PMA": ["genuine trend reversal"]}, trade="enter"),
    dict(name="News-driven movement", day="2026-12-17", window=("12:00", "13:24"), direction=None,
         market="UK rate decision at 12:00: held at 4.00 against a forecast of 4.25. Fell from 12784.6 to 12713.4 by 12:01:08, bounced to 12750.5 (12:09), dipped to 12727.3 and was back at 12783.1 by 13:24, erasing the fall.",
         names={}, trade="news"),
    dict(name="Emerging trend", day="2026-12-22", window=("06:50", "13:27"), direction=UP,
         market="Fell overnight to 12742.5, sat between 12744 and 12756 from 07:00 to 08:00, then turned up: above 12767 at 08:05, above the day's opening high at 08:21, 12813.9 by 13:27.",
         names={"analyser": ["emerging trend"], "hourly": ["emerging trend"], "regime": ["EMERGING"], "PMA": ["development of a new trend"]}, trade="enter"),
]
# As deployed these only record, or are off: they cannot be passed. (name, switch attribute or None, why)
NOT_TESTED = [
    ("Published news figure, surprise and price reaction", None, "recording-only (read only for the PROSPECTIVE_RECORD_* records); no switch makes it decide"),
    ("Weekly and daily timeframe readings in the shared assessment", None, "context only by design; no switch"),
    ("Prospective-movement record", "prospective_record_range_trade", "recording-only: the eight PROSPECTIVE_RECORD_* switches"),
    ("Structural opportunity record", "structural_opportunity_record", "recording-only: STRUCTURAL_OPPORTUNITY_RECORD"),
    ("Opportunity context record", "opportunity_recording", "recording-only: OPPORTUNITY_RECORDING"),
    ("Structure recorder", "structure_observe", "recording-only: STRUCTURE_OBSERVE; not run"),
    ("Technical forecast", "planner_observe", "recording-only: runs with PLANNER_OBSERVE; not run"),
    ("Market assessment publication", "market_assessment_publish", "display only: MARKET_ASSESSMENT_PUBLISH"),
]
OFF = [("STP authorising other strategies", "stp_authorises_entries"), ("Bollinger bounce", "bollinger_bounce"), ("Bollinger bounce 5m", "bollinger_bounce_5m"),
       ("Asian range breakout", "asian_range_breakout"), ("Session sweep", "session_sweep"), ("New York open reversal", "new_york_open_reversal")]
BROKER = ("Broker confirmation, refusals, reconciliation and recovery after a restart", "outside the test: paper orders")
STRATEGIES = {"slow grind": "slow_grind", "breakout": "breakout", "EMA pullback": "ema_pullback", "level reversal": "level_reversal",
              "range trade": "range_trade", "LSR": "lsr", "Momentum": "momentum", "STP structural": "stp_structural"}
NEWS_OPENS_EXEMPT = ("slow grind", "EMA pullback", "breakout", "LSR")                      # Stage 1 report, section 3
NEWS_CLOSE_EXEMPT = NEWS_OPENS_EXEMPT + ("Momentum",)
