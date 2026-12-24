"""The pass and fail criteria (the days, the checks, the counting) are frozen: run.py tests nothing if one of these files is not
as it was frozen. usage: criteria.py --freeze   (a deliberate change of the criteria, committed with its reason)"""
import hashlib, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; FILES = ("days.py", "judge.py", "report.py"); KEPT = HERE / "criteria_frozen.json"


def sums() -> dict: return {f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in FILES}
def changed() -> list: return [f for f, h in json.loads(KEPT.read_text()).items() if sums().get(f) != h]


if __name__ == "__main__":
    if "--freeze" in sys.argv: KEPT.write_text(json.dumps(sums(), indent=1) + "\n")
    print(KEPT.read_text(), "changed since:", changed() or "nothing")
