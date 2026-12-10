from learn_legs import *
fs=sorted(glob.glob(str(DEVELOPMENT_DIR / '*.csv')))
dev,check=fs[:5],fs[5:]
holdout=glob.glob(str(HOLDOUT_DIR / '*minute_bidask.csv'))
march=sorted(glob.glob(str(HOLDOUT_DIR / '2026-03-*.csv')))
X,Y=data(dev)
model=DecisionTreeClassifier(max_depth=3,min_samples_leaf=40,random_state=0).fit(X,Y)
variants={'impulse':lambda r:replay(r,{'impulse'},10),
          'all three events':lambda r:replay(r,{'impulse','breakout','rotation'},10),
          'excursion (8/16)':lambda r:excursion_replay(r,8,16),
          'multi-horizon (10/12)':lambda r:range_filter_replay(r,10,12),
          'decision tree':lambda r:rplay(r,model,.4)}
for group,inputs in [('dev',dev),('early-check',check),('independent 25 Sep',holdout),('March synthetic spread',march)]:
 print('\n'+group)
 valid=[f for f in inputs if len([r for r in read(f) if session(r)])==175]
 totals,coverage,_=diagnostics(valid)
 print('signal outcomes',dict(totals),'coverage',dict(coverage),'days',len(valid))
 for name,fn in variants.items():
  scores=[]
  for f in valid:
   rs=read(f);ts=fn(rs)
   scores.append((Path(f).name[:10],len(ts),round(sum(t[3] if len(t)==5 else t[-1] for t in ts),1),round(oracle([r for r in rs if session(r)])[0],1)))
  print(name,'trades/pips',sum(x[1] for x in scores),round(sum(x[2] for x in scores),1),'daily',scores if group!='March synthetic spread' else '')
 if valid:print('oracle 4 mean',round(st.mean(oracle([r for r in read(f) if session(r)])[0] for f in valid),1))
