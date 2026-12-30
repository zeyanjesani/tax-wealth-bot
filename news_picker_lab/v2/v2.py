"""Version 2: 80% index fund + 20% good-news stocks, each held 13 months (long-term tax rate)."""
import sys;sys.path.insert(0,'..')
# Run from the news_picker_lab folder, after renaming 5_backtest.py to bt.py
import numpy as np,pandas as pd,bt
Rv,spy,days=bt.Rv,np.nan_to_num(bt.spy),bt.days; COST,LT=.001,.238; CORE,PICKS,HOLD=.80,4,13
def run(rank,tax=False,sleeve_only=False,core=CORE):
    """rank: monthly (day, scores). Money not yet in stocks waits in the index fund."""
    c=0. if sleeve_only else core; core_v=core_b=c; idle=idle_b=1-c; T=[];carry=0.;V=[1.];D=[rank[0][0]]
    for a,(k,sc) in enumerate(rank):
        slots=HOLD
        if len(T)==slots:                                   # the oldest group is over a year old: sell it
            j,v,b=T.pop(0); p=v.sum(); g=p-b-COST*p
            if tax: g+=carry; carry=min(0,g); p-=max(0,g)*LT
            cash=p*(1-COST)
        else:
            cash=idle/(slots-len(T)); f=cash/idle if idle>0 else 0
            if tax: g=(idle-idle_b)*f+carry; carry=min(0,g); 
            idle_b*=1-f; idle-=cash
            if tax: cash-=max(0,g)*LT
            cash*=1-COST
        held={x for t in T for x in t[0]}; ok=np.where(np.isfinite(sc))[0]; o=[x for x in ok[np.argsort(-sc[ok],kind='stable')] if x not in held][:PICKS]
        T.append((np.array(o),np.full(len(o),cash*(1-COST)/len(o)),cash))
        e=rank[a+1][0] if a+1<len(rank) else len(days)-1
        for t in range(k+1,e+1):
            core_v*=1+spy[t]; idle*=1+spy[t]
            for g_ in T: g_[1][:]*=1+Rv[t,g_[0]]
            V.append(core_v+idle+sum(x[1].sum() for x in T)); D.append(t)
    if tax:
        g=(core_v-core_b)+(idle-idle_b)+sum(x[1].sum()-x[2] for x in T)+carry; return V[-1]-max(0,g)*LT
    return pd.Series(V,index=days[D])
if __name__=='__main__':
    rk=[(k,s) for k,s,_ in bt.S if k<len(days)-1]; sv=(bt.SY.iloc[rk[0][0]:]/bt.SY.iloc[rk[0][0]])
    # code checks only: with no stock sleeve it must equal the index; a crystal ball must win; random must sit near the average
    print('core=1 vs SPY',round(run(rk,core=1.0).iloc[-1],4),round(sv.iloc[-1],4))
    fut=[(k,np.where(np.isfinite(s),np.prod(1+Rv[k+1:min(k+253,len(days))],axis=0),np.nan)) for k,s in rk]; print('crystal ball sleeve',bt.stats(run(fut,sleeve_only=True)))
    rng=np.random.default_rng(1); print('random sleeves',[round(bt.stats(run([(k,np.where(np.isfinite(s),rng.random(len(s)),np.nan)) for k,s in rk],sleeve_only=True))['cagr'],2) for _ in range(6)])
