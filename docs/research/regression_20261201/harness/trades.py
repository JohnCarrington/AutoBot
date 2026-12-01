import json,sys
rows=[json.loads(l) for l in open('/opt/autobot/data/records/GBPUSD/trades.jsonl')]
T={}
for r in rows:
    ref=r['reference']
    if r['event']=='opened': T.setdefault(ref,{}).update(r)
    elif r['event']=='closed':
        d=T.setdefault(ref,{}); 
        for k,v in r.items():
            if k not in('event',) : d[k]=v
        d['closed']=True
    elif r['event']=='close corrected':
        d=T[ref]; d.update({k:r[k] for k in('close_price','pips','gbp','result','closed_utc') if k in r})
out=[t for t in T.values() if t.get('opened_utc','')>= '2026-11-23']
out.sort(key=lambda t:t['opened_utc'])
json.dump(out,open('trades_2311_0112.json','w'),indent=1)
for t in out:
    print(t['opened_utc'][5:16],t.get('strategy','?')[:18].ljust(18),t['direction'][:4],t.get('entry_price'),t.get('stop_pips'),t.get('take_profit_pips'),'|',(t.get('closed_utc') or '')[5:16],str(t.get('pips')).rjust(6),str(t.get('gbp')).rjust(8),t.get('closed_by'),'|',t.get('how_closed'),'| best',t.get('best_pips'),'|',t.get('market_state'))
