from broad_research import *
def main():
    data=dataset(ARCHIVE_DIR)
    values=defaultdict(list);legs=[]
    for d,p,X,y,a,ts in data:
        for k in (1,2,3,4,6,8):values[k].append(oracle(p,k)[0])
        for direction,i,j in ts:
            pnl=direction*(p[j]-p[i])-.9
            if pnl<20:continue
            s=p[i:j+1]*direction
            dd=max(np.maximum.accumulate(s)-s)
            legs.append((d,i,j,pnl,float(s[min(1,len(s)-1)]-s[0]),dd))
    for k,x in values.items():print(k,round(st.mean(x),1),round(st.median(x),1),sum(z>=100 for z in x),sum(z>=199 for z in x))
    print('major legs',len(legs),'median minutes',st.median((j-i)*5 for d,i,j,p,m,dd in legs),
          'first5 <3',sum(m<3 for d,i,j,p,m,dd in legs),
          'drawdown>=8/12/16',*[sum(dd>=t for d,i,j,p,m,dd in legs) for t in [8,12,16]])
if __name__=='__main__':main()
