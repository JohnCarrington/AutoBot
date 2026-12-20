import json,glob,os,statistics as S,sys
D=os.path.expanduser("~/worktrees/movement-recovery-20261218/research/movement_recovery/out/earlier")
weeks=sorted(glob.glob(D+"/vendor_*/summary.json"))
data={os.path.basename(os.path.dirname(w))[7:]:json.load(open(w)) for w in weeks}
print("weeks",len(data))
keys=list(next(iter(data.values()))["candidates"].keys())
judged=[k for k in keys if not ("|hold_" in k)]
print("all candidate keys:",keys)
BASE="protected|m5close"
def pooled(k,fr):
    t=sig=use=0; lm=[];lp=[]
    for w,d in data.items():
        c=d["candidates"][k][fr]; t+=c["turns_signalled"]; sig+=c["signals"]; use+=c["already_turned"]
        if c["first_signal_lag_min_median"] is not None: lm.append(c["first_signal_lag_min_median"]); lp.append(c["first_signal_lag_pips_median"])
    return dict(turns=t,signals=sig,share=round(100*use/sig,1) if sig else None,false=sig-use,
        lagm=S.median(lm) if lm else None,lagp=round(S.median(lp),1) if lp else None,nlag=len(lm))
def holds(c,b):
    if c["share"] is None or c["lagm"] is None or b["lagm"] is None: return None
    return c["turns"]>=b["turns"] and c["lagm"]<=b["lagm"] and c["lagp"]<=b["lagp"] and c["share"]>=(b["share"] or 0)
def weekly(k,fr):
    h=w_=0;nev=0
    for w,d in data.items():
        c=d["candidates"][k][fr]; b=d["candidates"][BASE][fr]
        if c["share_useful"] is None or b["share_useful"] is None or c["first_signal_lag_min_median"] is None or b["first_signal_lag_min_median"] is None: nev+=1; continue
        if (c["turns_signalled"]>=b["turns_signalled"] and c["first_signal_lag_min_median"]<=b["first_signal_lag_min_median"] and c["first_signal_lag_pips_median"]<=b["first_signal_lag_pips_median"] and c["share_useful"]>=b["share_useful"]): h+=1
        if (c["turns_signalled"]<b["turns_signalled"] and c["first_signal_lag_min_median"]>b["first_signal_lag_min_median"] and c["first_signal_lag_pips_median"]>b["first_signal_lag_pips_median"] and c["share_useful"]<b["share_useful"]): w_+=1
    return h,w_,nev
for fr in ("5m","1h","4h"):
    b=pooled(BASE,fr); rt=sum(d["reference_turns"][fr] for d in data.values())
    print(f"\n## {fr}  reference turns {rt}")
    print("| candidate | turns caught | signals | after a real turn % | false | median of weekly median delay min | pips | weeks with delay | holds up pooled | weeks holds up | weeks worse on every measure | not evaluable weeks |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for k in judged:
        c=pooled(k,fr); h=holds(c,b) if k!=BASE else "(today's)"; wh=weekly(k,fr) if k!=BASE else ("","","")
        print(f"| {k} | {c['turns']} | {c['signals']} | {c['share']} | {c['false']} | {c['lagm']} | {c['lagp']} | {c['nlag']} | {h} | {wh[0]} | {wh[1]} | {wh[2]} |")
