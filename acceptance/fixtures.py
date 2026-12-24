"""The fixed days of the acceptance test (specification v1.15 section 9.1): which recorded market each comes from, and the time
its replay starts and ends (UTC). The live days start at midnight; the archive days when their corrected ticks begin. Every
replay runs past the daily close and the last allowed entry. Chosen on recorded prices, never on a result."""
LIVE, ARCHIVE = "live", "archive"
FIXTURES = {
    "2026-12-15": (LIVE, "00:00"), "2026-12-16": (LIVE, "00:00"), "2026-12-17": (LIVE, "00:00"), "2026-12-21": (LIVE, "00:00"),
    "2026-12-22": (LIVE, "00:00"), "2026-12-23": (LIVE, "00:00"),
    "2025-09-24": (ARCHIVE, "04:00"), "2025-10-08": (ARCHIVE, "04:00"), "2025-12-03": (ARCHIVE, "05:00"),
    "2025-12-17": (ARCHIVE, "05:00"), "2025-12-22": (ARCHIVE, "05:00"),
}
END = "21:00"                                               # after 20:30 UK in winter and in summer time
DAYS = tuple(FIXTURES)
# stored vendor time minus the lag is UTC (tick_correction_manifest.csv; only the archive, once, when the inputs are made)
LAG = {"2025-09-24": -14400, "2025-10-08": -14400, "2025-12-03": -18000, "2025-12-17": -18000, "2025-12-22": -18000}
# the planner's memory at a day's start: the planner itself run from here
MEMORY_FROM = {**{d: "2026-12-09T22:00:00Z" for d in DAYS if d.startswith("2026")},
               "2025-09-24": "2025-09-16T22:00:00Z", "2025-10-08": "2025-09-30T22:00:00Z", "2025-12-03": "2025-11-25T22:00:00Z",
               "2025-12-17": "2025-12-09T22:00:00Z", "2025-12-22": "2025-12-14T22:00:00Z"}


def start(d: str) -> str: return f"{d}T{FIXTURES[d][1]}:00Z"
def end(d: str) -> str: return f"{d}T{END}:00Z"
def root(inputs, d: str): return inputs / FIXTURES[d][0]
def stamp(d: str) -> str: return start(d).replace("-", "").replace(":", "")[:13]     # planner_warm.py's folder name
