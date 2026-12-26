"""Verify recovered inputs, reproduce the original control, verify warm-up, and optionally run the new week."""
from __future__ import annotations
import argparse, hashlib, json, os, re, subprocess, sys, time, zipfile
from decimal import Decimal
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EVIDENCE = HERE/'evidence'
SHA = lambda b: hashlib.sha256(b).hexdigest()
BASE = '0676b4c07a4ad608d6dd9f32ab629b7da84435ab'


def verify_source(repo):
    manifest = json.loads((EVIDENCE/'source_blob_manifest.json').read_text())
    for r in manifest:
        data = (repo/r['path']).read_bytes()
        if hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest() != r['sha']:
            raise ValueError('frozen runtime file differs: '+r['path'])
    print(f'Frozen runtime files verified: {len(manifest)}/{len(manifest)} (base {BASE})', flush=True)


def materialize(parts_dir, work):
    pack = json.loads((EVIDENCE/'private_archive_manifest.json').read_text())
    manifest = json.loads((EVIDENCE/'input_manifest.json').read_text())
    parts = parts_dir/'parts' if (parts_dir/'parts').is_dir() else parts_dir
    work.mkdir(parents=True, exist_ok=True)
    archive = work/'replay_input_objects.zip'
    tmp = work/'replay_input_objects.zip.tmp'
    with tmp.open('wb') as f:
        for r in pack['parts']:
            data = (parts/r['filename']).read_bytes()
            if len(data) != r['bytes'] or SHA(data) != r['sha256']: raise ValueError('archive part differs: '+r['filename'])
            f.write(data)
    if tmp.stat().st_size != pack['zip_size'] or SHA(tmp.read_bytes()) != pack['zip_sha256']: raise ValueError('archive SHA-256 mismatch')
    tmp.replace(archive)
    with zipfile.ZipFile(archive) as z:
        if SHA(z.read('manifest.json')) != pack['manifest_sha256'] or json.loads(z.read('manifest.json')) != manifest: raise ValueError('input manifest differs')
        for label, paths in manifest['input_sets'].items():
            dest = work/'inputs'/label
            for relative, sha in paths.items():
                rel = PurePosixPath(relative)
                if rel.is_absolute() or '..' in rel.parts: raise ValueError('unsafe input path')
                data = z.read('objects/'+sha)
                if SHA(data) != sha: raise ValueError('object hash mismatch '+relative)
                path = dest/relative; path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists() and path.read_bytes() != data: raise ValueError('existing input differs '+str(path))
                if not path.exists(): path.write_bytes(data)
            if {p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()} != set(paths): raise ValueError('unexpected input files in '+label)
    print('All input files verified: '+str(pack['sets']), flush=True)


def verify_h4(repo, work):
    sys.path.insert(0, str(repo))
    from config.settings_loader import load_settings
    from prices.store import CandleStore
    from prices.calendar import MarketHours
    from market_structure.h4_direction import H4Direction, four_hours
    from datetime import datetime, timezone
    s = load_settings(repo/'config/settings.toml', switches_from=repo/'deploy/v115-consolidated.env.example').for_pair('GBPUSD')
    assert s.limits.max_open_trades == 12 and not s.switches.trading
    st = CandleStore(work/'inputs/week/data/candles/GBPUSD', 10**6); hours = MarketHours(s.market_hours)
    actual = []
    for day in range(1, 6):
        now = datetime(2025, 12, day, tzinfo=timezone.utc)
        cs = [c for date in st.days('1h') for c in st.read_day('1h', date) if c.end <= now]
        h = H4Direction('sell'); h.feed(four_hours(cs, 'sell', hours.open_slots, now))
        actual.append({'date': now.date().isoformat(), 'hourly_candles': len(cs), **h.reading()})
    expected = json.loads((EVIDENCE/'warmup_readiness.json').read_text())['production_H4_warmup_at_midnight']
    if actual != expected or not all(x['ready'] for x in actual): raise ValueError('production H4 preflight did not reproduce')
    (work/'h4_preflight.json').write_text(json.dumps(actual, indent=2)+'\n')
    print('Production H4 warm-up reproduced: all five days ready', flush=True)


def verify_control(out):
    reference = json.loads((EVIDENCE/'original_control_day.json').read_text())
    actual = json.loads((out/'matched_entries.json').read_text()); peak = json.loads((out/'peak.json').read_text())
    expected = reference['candidate_ledger']; wanted_peak = {k: reference[k] for k in ('peak','ticks','closed','opened')}
    numeric = {'fill','stop_pips','take_profit_pips','half_at_pips','baseline','exit_price','best'}
    def normalized(x):
        return {k: Decimal(v) if k in numeric and v is not None else v for k,v in x.items()}
    if peak != wanted_peak or len(actual) != len(expected) or any(normalized(a)!=normalized(b) for a,b in zip(actual,expected)):
        raise ValueError('original control trade ledger differs')
    net = sum((Decimal(x['baseline']) for x in actual), Decimal(0))
    if net != Decimal('699.25'): raise ValueError('original control net pips differ')
    reconcile_journal(out, actual)
    print('Control PASS: 16 full trade rows; 76,697 ticks; peak 11; +699.25 pips', flush=True)


def verify_startup(out):
    r = json.loads((out/'readings.jsonl').read_text().splitlines()[0]); movement = r['movement']
    expected = json.loads((EVIDENCE/'full_engine_startup_ready.json').read_text())
    if not movement['ready'] or movement['waiting_for'] or r['t'] != expected['timestamp'] or movement != expected['movement']:
        raise ValueError('full engine startup differs: '+str(movement))
    print('Full engine startup PASS: ready=true, waiting_for=[]', flush=True)


def replay(repo, work, input_set, label, day, end, require_first_ready=False):
    dest = work/'runs'/label; out = dest/'out'; box = dest/'box'
    if (out/'result.txt').is_file():
        print('Existing completed run: '+label, flush=True); return out
    if dest.exists(): raise ValueError('incomplete run exists; move it aside before restarting: '+str(dest))
    dest.mkdir(parents=True)
    inputs = work/'inputs'/input_set
    env = os.environ.copy(); env.update({'PYTHONPATH':str(repo)+os.pathsep+env.get('PYTHONPATH',''), 'ACCEPTANCE_INPUTS':str(inputs), 'ACCEPTANCE_CALENDAR':str(inputs/'data/news/calendar.json'), 'ACCEPTANCE_SWITCHES':str(repo/'deploy/v115-consolidated.env.example'), 'ACCEPTANCE_WORKERS':'1', 'ACCEPTANCE_NO_REUSE':'market_structure.htf:Live.warmed', 'PYTHONDONTWRITEBYTECODE':'1'})
    start = day+'T00:00:00Z'; finish = day+'T'+end+':00Z'
    with (dest/'launcher.log').open('w') as log:
        subprocess.run([sys.executable,str(repo/'acceptance/box.py'),str(box),start], cwd=repo, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        cmd = [sys.executable,'-u',str(repo/'acceptance/replay_strategy_management.py'),str(box),start,finish,str(out),'--fast','--light']
        print('Starting '+label, flush=True)
        proc = subprocess.Popen(cmd, cwd=repo, env=env, stdout=log, stderr=subprocess.STDOUT)
        ready = not require_first_ready
        try:
            while proc.poll() is None:
                if not ready:
                    p = out/'readings.jsonl'
                    if p.is_file():
                        first = p.open().readline()
                        if first.endswith('\n'):
                            reading = json.loads(first)['movement']
                            if not reading['ready'] or reading['waiting_for']:
                                proc.terminate(); proc.wait(); raise ValueError('first assessment not ready: '+str(reading))
                            ready = True
                time.sleep(0.25)
            if proc.returncode: raise subprocess.CalledProcessError(proc.returncode,cmd)
        except BaseException:
            if proc.poll() is None: proc.terminate();proc.wait()
            raise
        assert (out/'result.txt').is_file()
    if require_first_ready:
        r = json.loads((out/'readings.jsonl').read_text().splitlines()[0])['movement']; assert r['ready'] and not r['waiting_for'], r
    print((out/'result.txt').read_text().splitlines()[0], flush=True); return out


def reconcile_journal(out, trades):
    """Independent bid/offer fill and partial-exit pips reconstruction from the native paper journals."""
    data = out.parent/'box/data'
    def read(p): return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []
    records = read(data/'records/GBPUSD/paper/trades.jsonl'); orders = read(data/'orders/GBPUSD/paper_orders.jsonl')
    assert all(r.get('paper') is True for r in records+orders)
    opens = {r['reference']:r for r in orders if r['event']=='opened'}
    closes = {r['reference']:r for r in orders if r['event'] in ('closed','closed at IG')}
    closed = {r['reference']:r for r in records if r['event']=='closed'}
    assert len(opens)==len(closes)==len(closed)==len(trades)
    D=Decimal
    for t in trades:
        ref=t['reference'];o=opens[ref];c=closes[ref];r=closed[ref]
        assert o['strategy']==r['strategy']==t['strategy'] and o['direction']==r['direction']==t['direction']
        assert D(o['level'])==D(r['open_price'])==D(t['fill']) and D(r['close_price'])==D(c['level'])
        direction=D(1 if r['direction']=='buy' else -1)
        def pips(p):return direction*(D(p)-D(o['level']))
        parts=r.get('parts') or []
        if parts:
            partorders=[x for x in orders if x.get('reference')==ref and x['event']=='part closed']
            assert len(parts)==len(partorders),ref
            for x,y in zip(parts,partorders):
                assert D(x['price'])==D(y['level']) and D(x['share'])==D(y['part_share']) and D(x['pips'])==pips(x['price']),ref
            rest=D(r['rest']['share']);assert sum(D(x['share']) for x in parts)+rest==1
            calculated=sum(D(x['share'])*pips(x['price']) for x in parts)+rest*pips(c['level'])
        elif r.get('half_close'):
            partorders=[x for x in orders if x.get('reference')==ref and ('half' in x['event'] or 'part closed'==x['event']) and 'level' in x]
            assert len(partorders)==1,ref
            x=partorders[0];assert D(r['half_close']['price'])==D(x['level']);share=D(x['size'])/D(o['size'])
            calculated=share*pips(x['level'])+(1-share)*pips(c['level'])
        else:calculated=pips(c['level'])
        assert calculated==D(r['pips'])==D(t['baseline']),(ref,calculated,r['pips'],t['baseline'])
    return len(trades)


def summarize_week(work):
    data = json.loads((EVIDENCE/'week_input_preflight.json').read_text())
    results = []
    for x in data['ticks']:
        day=x['date'];
        if day<'2025-12-01': continue
        out=work/'runs'/day/'out'; peak=json.loads((out/'peak.json').read_text()); ledger=json.loads((out/'matched_entries.json').read_text())
        m=re.search(r'ticks given (\d+) of (\d+), 5-minute candles (\d+)',(out/'result.txt').read_text().splitlines()[0])
        assert m and int(m[1])==int(m[2])==x['replay_ticks']==peak['ticks'] and int(m[3])==252
        assert peak['opened']==peak['closed']==len(ledger) and peak['peak']<=12
        reconciled=reconcile_journal(out,ledger)
        pips=[Decimal(t['baseline']) for t in ledger]; results.append({'date':day,**peak,'reconciled_order_journal_trades':reconciled,'net_pips':str(sum(pips,Decimal(0))),'wins':sum(p>0 for p in pips),'losses':sum(p<0 for p in pips),'flat':sum(p==0 for p in pips)})
    assert len(results)==5
    summary={'status':'complete native replay; independently reconciled paper order journals','days':results,'net_pips':str(sum((Decimal(d['net_pips']) for d in results),Decimal(0)))}
    (work/'week_summary.json').write_text(json.dumps(summary,indent=2)+'\n'); print(json.dumps(summary,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['preflight','control','startup','week']);p.add_argument('--archive-dir',type=Path,required=True);p.add_argument('--work-dir',type=Path,required=True);p.add_argument('--repo',type=Path,default=ROOT)
    a=p.parse_args(); repo=a.repo.resolve();work=a.work_dir.resolve()
    if work == repo or repo.is_relative_to(work): raise ValueError('work directory must not contain the source checkout')
    verify_source(repo);materialize(a.archive_dir.resolve(),work);verify_h4(repo,work)
    if a.mode=='control': verify_control(replay(repo,work,'control','control_17','2025-12-17','21:00'))
    elif a.mode=='startup':verify_startup(replay(repo,work,'week','startup_01','2025-12-01','00:05',True))
    elif a.mode=='week':
        verify_control(work/'runs/control_17/out');verify_startup(work/'runs/startup_01/out')
        for d in range(1,6):
            day=f'2025-12-{d:02d}';replay(repo,work,'week',day,day,'21:00',True)
        summarize_week(work)


if __name__=='__main__':main()
