import json,csv,glob,collections,datetime as dt
C={}
for f in sorted(glob.glob('snap/data/candles/GBPUSD/5m/2026-11-2*.csv')+glob.glob('snap/data/candles/GBPUSD/5m/2026-11-30.csv')+glob.glob('snap/data/candles/GBPUSD/5m/2026-12-01.csv')):
    for r in csv.DictReader(open(f)): C[r['start_utc']]=r
keys=sorted(C)
def P(x): return dt.datetime.fromisoformat(x.replace('Z','+00:00'))
T=json.load(open('trades_2311_0112.json'))
rows=[]
for t in T:
    if not t.get('closed'): continue
    o,c=P(t['opened_utc']),P(t['closed_utc']); e=float(t.get('open_price') or t['entry_price']); buy=t['direction']=='buy'
    cs=[C[k] for k in keys if P(C[k]['start_utc'])<=c and P(C[k]['end_utc'])>o]
    if not cs: mfe=mae=None; n=0
    else:
        if buy: mfe=max(float(x['sell_high']) for x in cs)-e; mae=e-min(float(x['sell_low']) for x in cs)
        else: mfe=e-min(float(x['buy_low']) for x in cs); mae=max(float(x['buy_high']) for x in cs)-e
        n=len(cs)
    per='23-27 Nov' if t['opened_utc']<'2026-11-28' else '30 Nov-1 Dec'
    rows.append(dict(per=per,who=t['closed_by'],strat=t['strategy'],dir=t['direction'],pips=float(t['pips']),gbp=float(t['gbp']),best=float(t['best_pips']) if t.get('best_pips') not in (None,'') else None,mfe=mfe,mae=mae,n=n,how=t.get('how_closed'),open=t['opened_utc'],state=t.get('market_state'),reason=t.get('close_reason')))
json.dump(rows,open('excursions.json','w'),indent=1)
def agg(rs):
    p=[r['pips'] for r in rs]; w=[x for x in p if x>0]; l=[x for x in p if x<=0]
    mf=[r['mfe'] for r in rs if r['mfe'] is not None]; ma=[r['mae'] for r in rs if r['mae'] is not None]
    hows=collections.Counter(r['how'] for r in rs)
    return f"{len(rs):3d} {len(w):2d}/{len(rs):<2d} {100*len(w)/len(rs):4.0f}% {sum(p):+7.1f} £{sum(r['gbp'] for r in rs):+7.0f}  avgW {(sum(w)/len(w) if w else 0):+5.1f} avgL {(sum(l)/len(l) if l else 0):+6.1f}  MFE avg {sum(mf)/len(mf):5.1f} max {max(mf):5.1f}  MAE avg {sum(ma)/len(ma):5.1f} max {max(ma):5.1f} | {dict(hows)}"
for who in ('bot','owner'):
  for per in ('23-27 Nov','30 Nov-1 Dec'):
    print(f'=== {who} {per}')
    rs=[r for r in rows if r['who']==who and r['per']==per]
    if not rs: continue
    for s in sorted(set(r['strat'] for r in rs)):
        print(f"  {s[:22]:22s}",agg([r for r in rs if r['strat']==s]))
    print(f"  {'ALL':22s}",agg(rs))
