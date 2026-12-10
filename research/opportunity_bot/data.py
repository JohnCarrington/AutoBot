"""Standalone offline quote/candle adapter. Prices expressed in GBPUSD pips."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timedelta,time,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from collections import defaultdict
import csv
import numpy as np

UK=ZoneInfo('Europe/London')
@dataclass(frozen=True)
class Session:
    date: str
    stamps: tuple
    bid: np.ndarray
    ask: np.ndarray
    first: int
    minutes: int
    source: str
    @property
    def mid(self):return (self.bid+self.ask)/2
    def __post_init__(self):
        if self.minutes not in (1,5):raise ValueError('supported sample period: 1 or 5 minutes')
        if len(self.bid)!=len(self.ask) or len(self.stamps)!=len(self.bid):raise ValueError('mismatched arrays')
        if not np.isfinite(self.bid).all() or not np.isfinite(self.ask).all() or np.any(self.bid<=0) or np.any(self.ask<self.bid):raise ValueError('invalid quotes')
        if not 0<=self.first<len(self.bid)-1:raise ValueError('invalid session start')
        if any(b-a!=timedelta(minutes=self.minutes) for a,b in zip(self.stamps,self.stamps[1:])):raise ValueError('non-contiguous quote grid')

def candles(folder,minutes=5,side='mid',spread=.9):
    if side not in ('mid','bid') or spread<0:raise ValueError('incorrect candle cost model')
    for file in sorted(Path(folder).glob('*.csv')):
        with file.open() as f:
            for r in csv.DictReader(f):
                t=(datetime.fromisoformat(r['timestamp'])+timedelta(minutes=minutes)).astimezone(UK)
                if 'bid_close' in r:
                    b,a=float(r['bid_close']),float(r['ask_close']);source='recorded bid/ask'
                else:
                    v=float(r['close']);b=v if side=='bid' else v-spread/2;a=b+spread
                    source=f'modelled {side} + {spread:g} pip spread'
                yield t,b,a,source

def ticks(folder,minutes=1):
    ns=minutes*60_000_000_000
    for file in sorted(Path(folder).glob('*.npy')):
        x=np.load(file,mmap_mode='r',allow_pickle=False)
        if x.ndim!=2 or x.shape[1]!=3 or not len(x):raise ValueError(f'invalid tick shape: {file}')
        if not np.isfinite(x).all() or np.any(x[1:,0]<x[:-1,0]) or np.any(x[:,1]<=0) or np.any(x[:,2]<x[:,1]):raise ValueError(f'invalid ticks: {file}')
        buckets=x[:,0].astype(np.int64)//ns
        ends=np.r_[np.flatnonzero(buckets[1:]!=buckets[:-1]),len(x)-1]
        for i in ends:
            t=datetime.fromtimestamp(int(buckets[i]+1)*minutes*60,timezone.utc).astimezone(UK)
            yield t,float(x[i,1]*10000),float(x[i,2]*10000),'recorded tick bid/ask'

def sessions(rows,minutes=5):
    groups=defaultdict(dict)
    for t,b,a,source in rows:
        if t.weekday()>=5 or not time(4)<=t.time()<=time(20,30):continue
        if t in groups[t.date()]:raise ValueError(f'duplicate quote: {t}')
        groups[t.date()][t]=(b,a,source)
    out=[]
    for date,rs in sorted(groups.items()):
        start=datetime.combine(date,time(6),UK); end=datetime.combine(date,time(20,30),UK)
        step=timedelta(minutes=minutes)
        grid=[start+i*step for i in range(int((end-start)/step)+1)]
        if any(t not in rs for t in grid):continue
        # Retain only contiguous warm-up; do not interpolate missing quotes.
        warm=[]
        for i in range(1,120//minutes+1):
            t=start-i*step
            if t not in rs:break
            warm.append(t)
        stamps=tuple(reversed(warm))+tuple(grid)
        vals=[rs[t] for t in stamps]
        sources=sorted(set(v[2] for v in vals))
        out.append(Session(str(date),stamps,np.array([v[0] for v in vals]),np.array([v[1] for v in vals]),len(warm),minutes,'; '.join(sources)))
    return out
