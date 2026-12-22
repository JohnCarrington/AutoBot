/* Stop-and-reverse mechanisms on ticks (research only). Each run emits the reversals of ONE mechanism.
   Everything used at tick i was known at tick i: a bar is only read at the first tick at or after its end time.
   px = mid price in pips; bars: end time, high, low, close, ATR (known at the bar's end);
   ev: Williams promotions (known time, side +1 high / -1 low, price), already limited to the wanted rank. */
#include <math.h>
#define UP 1
#define DN -1
enum { DC=1, WCONF=2, WBREAK=3, COMBO=4, ATRTRAIL=5, SUPER=6, PSAR=7 };

long run(int mech, double p1, double p2, long n, const double *t, const double *px,
         long nb, const double *bend, const double *bh, const double *bl, const double *bc, const double *atr,
         long ne, const double *et, const int *eside, const double *eprice,
         long cap, long *out_i, int *out_d, double *out_ref)
{
    long b=0,e=0,k=0; int d=0;                       /* d: current direction, 0 until the first signal */
    double hi=px[0], lo=px[0]; int dc=0;              /* directional change state */
    double swh=NAN, swl=NAN;                          /* latest confirmed swing high / low of the wanted rank */
    double th=p1, ref=NAN;                                   /* the level the position is protected by */
    double ex=px[0], a=NAN;                           /* extreme since entry; latest ATR */
    double fu=NAN, fl=NAN, pc=NAN;                    /* Supertrend final bands, previous close */
    double sar=NAN, ep=NAN, af=0, epbar=NAN;          /* Parabolic SAR */
#define FLIP(dir,r) do{ if(k<cap){out_i[k]=i;out_d[k]=(dir);out_ref[k]=(r);} k++; d=(dir); }while(0)
    for(long i=0;i<n;i++){
        double p=px[i], pp=i?px[i-1]:p;
        /* 1. completed bars */
        while(b<nb && bend[b]<=t[i]){
            if(!isnan(atr[b])) a=atr[b];
            if(mech==ATRTRAIL && d && !isnan(a)){
                double s=ex-d*p1*a; if(isnan(ref)||d*(s-ref)>0) ref=s;
            }
            if(mech==SUPER && !isnan(atr[b])){
                double m=(bh[b]+bl[b])/2, u=m+p1*atr[b], l=m-p1*atr[b];
                double nu=(isnan(fu)||u<fu||pc>fu)?u:fu, nl=(isnan(fl)||l>fl||pc<fl)?l:fl;
                if(d!=UP && bc[b]>(isnan(fu)?nu:nu)) FLIP(UP,nu);
                else if(d!=DN && bc[b]<nl) FLIP(DN,nl);
                fu=nu; fl=nl;
            }
            pc=bc[b];
            if(mech==PSAR && b>0){
                if(!d){ if(bc[b]!=bc[b-1]){ int nd=bc[b]>bc[b-1]?UP:DN; ep=nd>0?bh[b]:bl[b]; sar=nd>0?bl[b]:bh[b];
                        af=p1; epbar=ep; FLIP(nd,sar);} }
                else {
                    if(d*(ep-epbar)>0){ af=fmin(af+p1,p2); epbar=ep; }     /* new extreme in the bar just closed */
                    sar+=af*(ep-sar);
                    if(d>0) sar=fmin(sar,fmin(bl[b],bl[b-1])); else sar=fmax(sar,fmax(bh[b],bh[b-1]));
                }
            }
            b++;
        }
        /* 2. swings that have become known */
        while(e<ne && et[e]<=t[i]){
            if(eside[e]>0) swh=eprice[e]; else swl=eprice[e];
            if(mech==WCONF){ int nd=-eside[e]; if(nd!=d) FLIP(nd,eprice[e]); }
            e++;
        }
        /* 3. the tick itself */
        if(mech==DC && nb){ if(isnan(a)) continue; th=p1*a; }        /* threshold scaled by the latest known ATR */
        if(mech==DC||mech==COMBO){
            if(p>hi) hi=p;
            if(p<lo) lo=p;
            if(dc!=DN && hi-p>=th){ dc=DN; lo=p; if(mech==DC&&d!=DN) FLIP(DN,hi); hi=p; }
            else if(dc!=UP && p-lo>=th){ dc=UP; hi=p; if(mech==DC&&d!=UP) FLIP(UP,lo); lo=p; }
            /* while in a state only the state's own extreme matters */
            if(dc==UP) lo=p; else if(dc==DN) hi=p;
        }
        if(mech==COMBO){
            if(d!=DN && dc==DN && p<swl) FLIP(DN,swl);
            else if(d!=UP && dc==UP && p>swh) FLIP(UP,swh);
        }
        if(mech==WBREAK){
            /* a swing protects the position only once price has been on its right side */
            if(!d){ if(pp<=swh && p>swh) FLIP(UP,swh); else if(pp>=swl && p<swl) FLIP(DN,swl); }
            else if(!isnan(ref) && d*(p-ref)<0){ FLIP(-d,ref); ref=NAN; }
            else { double v=d>0?swl:swh; if(!isnan(v) && d*(p-v)>=0) ref=v; }
        }
        if(mech==ATRTRAIL && !isnan(a)){
            if(!d){ if(p>=lo+p1*a){ex=p;ref=p-p1*a;FLIP(UP,ref);} else if(p<=hi-p1*a){ex=p;ref=p+p1*a;FLIP(DN,ref);}
                    if(p>hi)hi=p; if(p<lo)lo=p; }
            else { if(d*(p-ex)>0) ex=p;
                   if(!isnan(ref)&&d*(p-ref)<=0){ double r=ref; ex=p; ref=p+d*p1*a; FLIP(-d,r); } }
        }
        if(mech==PSAR && d){
            if(d*(p-sar)<=0){ double r=sar; sar=ep; ep=p; af=p1; epbar=p; FLIP(-d,r); }
            else if(d*(p-ep)>0) ep=p;
        }
    }
    return k;
}

/* Pullback test. A 30-pip (big) zigzag runs on the mid. Each time price first comes x pips back from the current
   running extreme, record whether it reaches `big` (genuine) or a new extreme (pullback) first. */
long pullbacks(double x, double big, long n, const double *t, const double *px,
               long ne, const double *et, const int *eside, const double *eprice,
               long cap, long *out_i, int *res, double *leg, double *mins, int *broke)
{
    long k=0,e=0,open=-1; int d=0; double hi=px[0],lo=px[0],ex=px[0],org=px[0],tex=t[0],swh=NAN,swl=NAN; int armed=0;
    for(long i=0;i<n;i++){
        double p=px[i];
        while(e<ne&&et[e]<=t[i]){ if(eside[e]>0)swh=eprice[e]; else swl=eprice[e]; e++; }
        if(!d){ if(p>hi)hi=p; if(p<lo)lo=p;
            if(p-lo>=big){d=1;org=lo;ex=p;tex=t[i];armed=1;} else if(hi-p>=big){d=-1;org=hi;ex=p;tex=t[i];armed=1;} continue; }
        if(d*(p-ex)>0){ if(open>=0){res[open]=0;open=-1;} ex=p;tex=t[i];armed=1; continue; }
        double back=d*(ex-p);
        if(armed&&back>=x&&k<cap){ armed=0; open=k; out_i[k]=i; res[k]=-1; leg[k]=d*(ex-org); mins[k]=(t[i]-tex)/60;
            broke[k]= d>0 ? (p<swl) : (p>swh); k++; }
        if(back>=big){ if(open>=0){res[open]=1;open=-1;} org=ex; d=-d; ex=p; tex=t[i]; armed=1; }
    }
    return k;
}

/* Corrections to the swing break. Base = reverse on a break of the latest protective swing (set 1), as WBREAK.
   th   : also needs th pips back from the extreme (0 = off; the DC + Williams rule)
   cap  : also reverse after giving back `cap` pips from the extreme (0 = off)
   mat  : once the movement is `mat` pips long, the finer swing (set 2) protects it too (0 = off)
   fail : 1 = go back to the old direction as soon as price passes the extreme the reversal started from
   All off = identical to WBREAK (tested). */
long run2(double th, double cap_, double mat, int fail, long n, const double *t, const double *px,
          long n1, const double *t1, const int *s1, const double *p1, long n2, const double *t2, const int *s2, const double *p2,
          long cap, long *out_i, int *out_d, double *out_ref, int *why)
{
    long a=0,b=0,k=0; int d=0; double h1=NAN,l1=NAN,h2=NAN,l2=NAN,r1=NAN,r2=NAN,ex=px[0],org=NAN;
    for(long i=0;i<n;i++){
        double p=px[i],pp=i?px[i-1]:p; int nd=0,w=0; double lev=NAN;
        while(a<n1&&t1[a]<=t[i]){ if(s1[a]>0)h1=p1[a]; else l1=p1[a]; a++; }
        while(b<n2&&t2[b]<=t[i]){ if(s2[b]>0)h2=p2[b]; else l2=p2[b]; b++; }
        if(!d){ if(pp<=h1&&p>h1){nd=UP;lev=h1;w=1;} else if(pp>=l1&&p<l1){nd=DN;lev=l1;w=1;} }
        else {
            if(d*(p-ex)>0) ex=p;
            double back=d*(ex-p);
            if(!isnan(r1)&&d*(p-r1)<0&&back>=th){nd=-d;lev=r1;w=1;}
            else if(cap_>0&&back>=cap_){nd=-d;lev=ex;w=2;}
            else if(mat>0&&!isnan(org)&&d*(ex-org)>=mat&&!isnan(r2)&&d*(p-r2)<0){nd=-d;lev=r2;w=3;}
            else if(fail&&!isnan(org)&&d*(p-org)<0){nd=-d;lev=org;w=4;}
        }
        if(nd){ if(k<cap){out_i[k]=i;out_d[k]=nd;out_ref[k]=lev;why[k]=w;} k++; org=d?ex:NAN; ex=p; d=nd; r1=r2=NAN; }
        else if(d){ double v=d>0?l1:h1; if(!isnan(v)&&d*(p-v)>=0)r1=v; v=d>0?l2:h2; if(!isnan(v)&&d*(p-v)>=0)r2=v; }
    }
    return k;
}
/* 07:00 opening move: direction = the side of the 07:00 price on which price first moves `x` pips; reverses at x the other side. */
long opening(double x, long nd_, const long *i0, const long *i1, const double *px, long cap, long *out_i, int *out_d, double *out_ref)
{   long k=0; for(long q=0;q<nd_;q++){ double o=px[i0[q]]; int d=0;
        for(long i=i0[q];i<=i1[q];i++){ int nd=px[i]>=o+x?UP:px[i]<=o-x?DN:0; if(nd&&nd!=d){ if(k<cap){out_i[k]=i;out_d[k]=nd;out_ref[k]=o;} k++; d=nd; } } }
    return k; }
