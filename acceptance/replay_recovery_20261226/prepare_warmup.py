"""Add the exact verified 20–24 October 2025 candle prehistory; no trading rules are changed."""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, shutil, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from config.settings_loader import load_settings
from prices.model import Candle, BUILT, build_from
from prices.calendar import Boundaries, MarketHours
from prices.store import CandleStore
from market_structure.h4_direction import four_hours, H4Direction


def extend(source: Path, raw_dir: Path, destination: Path, repo: Path = ROOT) -> dict:
    source, raw_dir, destination = map(Path.resolve, (source, raw_dir, destination))
    if destination.exists() or destination.is_relative_to(source) or source.is_relative_to(destination):
        raise ValueError('destination must be a new separate tree')
    evidence = json.loads((HERE/'evidence/warmup_readiness.json').read_text())
    s = load_settings(repo/'config/settings.toml', switches_from=repo/'deploy/v115-consolidated.env.example').for_pair('GBPUSD')
    assert s.limits.max_open_trades == 12 and not s.switches.trading
    hours = MarketHours(s.market_hours); b = Boundaries(s.candles, hours)
    buckets = {}
    for row in evidence['added_raw_archives']:
        p = raw_dir/row['source']
        assert hashlib.sha256(p.read_bytes()).hexdigest() == row['sha256'], p
        n = 0
        with gzip.open(p, 'rt') as f:
            for r in csv.DictReader(f):
                t = datetime.fromisoformat(r['timestamp']).replace(tzinfo=timezone.utc) - timedelta(seconds=row['verified_lag_seconds']); n += 1
                k = t.replace(minute=t.minute//5*5, second=0, microsecond=0)
                if not hours.is_open(k): continue
                bid = Decimal(r['bid'])*10000; offer = Decimal(r['ask'])*10000
                assert offer >= bid > 0
                if k not in buckets: buckets[k] = [offer]*4 + [bid]*4
                else:
                    q = buckets[k]; q[1] = max(q[1], offer); q[2] = min(q[2], offer); q[3] = offer
                    q[5] = max(q[5], bid); q[6] = min(q[6], bid); q[7] = bid
        assert n == row['raw_ticks']
    cs = [Candle('5m', t, t+timedelta(minutes=5), *v) for t, v in sorted(buckets.items())]
    shutil.copytree(source, destination)
    st = CandleStore(destination/'data/candles/GBPUSD', 10**6)
    def append(tf, candles):
        by = defaultdict(list)
        for c in candles: by[c.start.date()].append(c)
        for d, rows in sorted(by.items()):
            assert not (st.folder/tf/f'{d}.csv').exists(), (tf, d)
            st._write_day(tf, d, rows)
    append('5m', cs); counts = {'5m': len(cs)}
    for tf in BUILT:
        groups = defaultdict(list)
        for c in cs: groups[b.bucket(tf, c.start)].append(c)
        out = []
        for (a, e), v in sorted(groups.items()):
            expected = b.expected_parts(a, e); assert 0 < len(v) <= expected
            out.append(build_from(tf, a, e, v, expected))
        append(tf, out); counts[tf] = len(out)
    original = 0
    for p in source.rglob('*'):
        if p.is_file():
            assert (destination/p.relative_to(source)).read_bytes() == p.read_bytes(), p
            original += 1
    results = []
    for day in range(1, 6):
        now = datetime(2025, 12, day, tzinfo=timezone.utc)
        hs = [c for d in st.days('1h') for c in st.read_day('1h', d) if c.end <= now]
        h = H4Direction('sell'); h.feed(four_hours(hs, 'sell', hours.open_slots, now))
        results.append({'date': now.date().isoformat(), 'hourly_candles': len(hs), **h.reading()})
        assert h.ready, results[-1]
    assert counts == evidence['new_candles'] and results == evidence['production_H4_warmup_at_midnight']
    return {'unchanged_existing_input_files': original, 'new_candles': counts, 'production_H4_warmup_at_midnight': results}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path); p.add_argument('raw_dir', type=Path); p.add_argument('destination', type=Path)
    p.add_argument('--repo', type=Path, default=ROOT, help='checkout of the frozen source commit')
    a = p.parse_args(); sys.path.insert(0, str(a.repo.resolve()))
    print(json.dumps(extend(a.source, a.raw_dir, a.destination, a.repo.resolve()), indent=2))
