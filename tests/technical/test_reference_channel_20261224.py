"""R01 of the multi-currency specification (24 December 2026, section 12): the recovered H1 channel gives, event for event, what
the original research code of 15 December 2026 gave on its own data, with and without the dollar comparison. The file holds that
data's hourly candles, its two comparison series, and the original code's events (Stage 4, rejection control and cross_1d/10d)."""
import gzip
import json
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from market_structure.channel import NAMES, H1Channel

DATA = json.loads(gzip.decompress((Path(__file__).parent / "fixtures/reference_channel_20261215.json.gz").read_bytes()))


@pytest.mark.parametrize("name,column", [("rejection_control", None), ("cross_1d", 4), ("cross_10d", 5)])
def test_every_event_is_the_originals(name, column):
    count = 0
    for seg in DATA["segments"]:
        ch, got = H1Channel(D(1)), []
        for b in seg["bars"]:
            n = datetime.fromtimestamp(b[0], timezone.utc)
            ch.close(n, D(b[1]), D(b[2]), D(b[3]), None if column is None else b[column])
            # the original names an invalidation by the slow side, the port by the side of the break that failed
            got += [[b[0], e.kind, e.direction] for e in ch.events if e.at == n]
        want = [[t, k, NAMES[-s if k == "early_reversal_invalidated" else s]] for t, k, s in seg["events"][name]]
        assert got == want
        count += len(want)
    assert count == {"rejection_control": 94, "cross_1d": count, "cross_10d": count}[name] and count > 30
