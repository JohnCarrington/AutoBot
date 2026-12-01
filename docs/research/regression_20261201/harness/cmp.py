import json,sys
def key(t): return (t['strategy'],t['direction'],t['idea_time'][:16],t['entry'])
def load(f): return {key(t):t for t in json.load(open(f))}
base=load(sys.argv[1])
for f in sys.argv[2:]:
    o=load(f)
    both=[k for k in base if k in o]; ob=[k for k in base if k not in o]; oo=[k for k in o if k not in base]
    diffmgmt=[k for k in both if (base[k]['closed'],base[k]['pips'])!=(o[k]['closed'],o[k]['pips'])]
    print(f"== {f}: both {len(both)}, only base {len(ob)}, only this {len(oo)}, same entry but different exit {len(diffmgmt)}")
    for k in ob: print('   only base :',k[2][5:],k[0],k[1],k[3],base[k]['pips'])
    for k in oo: print('   only this :',k[2][5:],k[0],k[1],k[3],o[k]['pips'],o[k]['state'])
    for k in diffmgmt: print('   exit diff :',k[2][5:],k[0],base[k]['closed'][11:16],base[k]['pips'],'vs',(o[k]['closed'] or '')[11:16],o[k]['pips'])
