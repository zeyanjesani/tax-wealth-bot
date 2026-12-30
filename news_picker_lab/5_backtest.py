import pandas as pd,numpy as np,json
R=pd.read_pickle('R.pkl');M=pd.read_pickle('M3.pkl').values;days=R.index;SY=pd.read_pickle('SPY.pkl').reindex(days).ffill()
bad=np.argwhere(~np.isfinite(R.values)&~np.isnan(R.values)); print('infinite returns',[(days[a].date(),R.columns[b]) for a,b in bad if M[a,b]][:5],len(bad))
Rv=np.nan_to_num(np.where(np.isfinite(R.values),R.values,np.nan)); spy=SY.pct_change().values
S=pd.read_pickle('scores.pkl'); COST=.001; ST,LT=.408,.238
from scipy.stats import spearmanr
def weights_equal(sel): return {j:1/len(sel) for j in sel}
def sim(rank,N=50,keepN=100,after_tax=False,first=None):
    """rank: list of (day index, score array). Lots: [value, basis, buy day]."""
    cash,lots,cur=1.0,{},[]; V=[];dd=[]; turn=[]; stg=ltg=0.; carry=0.
    for a,(k,sc) in enumerate(rank):
        ok=np.where(np.isfinite(sc))[0]; o=ok[np.argsort(-sc[ok],kind='stable')]; pos={j:r for r,j in enumerate(o)}
        kept=sorted([j for j in cur if pos.get(j,9999)<keepN],key=lambda j:pos[j])[:N]
        new=kept+[j for j in o if j not in set(kept)][:N-len(kept)]
        tot=cash+sum(l[0] for L in lots.values() for l in L); tgt=tot*(1-COST*0)/len(new); traded=0.
        for j in list(lots):
            v=sum(l[0] for l in lots[j]); sell=v if j not in new else max(0,v-tgt)
            if v<=0:
                for l in lots[j]:
                    g=-l[1]; 
                    if k-l[2]>252: ltg+=g
                    else: stg+=g
                del lots[j]; continue
            traded+=sell; f=sell
            for l in sorted(lots[j],key=lambda l:l[1]/max(l[0],1e-12),reverse=True):   # sell highest-cost lots first
                if f<=1e-15: break
                q=min(f,l[0]); part=q/l[0]; g=q-l[1]*part
                if k-l[2]>252: ltg+=g
                else: stg+=g
                l[0]-=q; l[1]*=1-part; f-=q; cash+=q
            lots[j]=[l for l in lots[j] if l[0]>1e-15]
            if not lots[j]: del lots[j]
        need={j:max(0,tgt-sum(l[0] for l in lots.get(j,[]))) for j in new}; nb=sum(need.values()); cost=COST*(traded+nb); sc_=min(1,(cash-cost)/nb) if nb>0 else 0
        for j,b in need.items():
            if b>0: lots.setdefault(j,[]).append([b*sc_,b*sc_,k])
        cash-=nb*sc_+cost; turn.append((traded+nb)/2/tot); cur=new
        end=rank[a+1][0] if a+1<len(rank) else len(days)-1
        for t in range(k+1,end+1):
            for j,L in lots.items():
                for l in L: l[0]*=1+Rv[t,j]
            if after_tax and (t==len(days)-1 or days[t].year!=days[min(t+1,len(days)-1)].year):
                s_,l_=stg-carry,ltg; 
                if s_<0 and l_>0: x=min(-s_,l_); s_+=x;l_-=x
                elif l_<0 and s_>0: x=min(-l_,s_); l_+=x;s_-=x
                tax=max(0,s_)*ST+max(0,l_)*LT; carry=-(min(0,s_)+min(0,l_)); stg=ltg=0.
                T=cash+sum(l[0] for L in lots.values() for l in L); f=tax/T; cash*=1-f
                for L in lots.values():
                    for l in L: l[0]*=1-f; l[1]*=1-f     # sells a slice; its own small gain is ignored (favors the picker)
            V.append(cash+sum(l[0] for L in lots.values() for l in L)); dd.append(t)
    if after_tax:
        s_=l_=0
        for L in lots.values():
            for l in L:
                g=l[0]-l[1]
                if len(days)-1-l[2]>252: l_+=g
                else: s_+=g
        s_-=carry
        if s_<0<l_: x=min(-s_,l_); s_+=x;l_-=x
        elif l_<0<s_: x=min(-l_,s_); l_+=x;s_-=x
        return V[-1]-max(0,s_)*ST-max(0,l_)*LT
    return pd.Series([1.0]+V,index=days[[rank[0][0]]+dd]),np.mean(turn[1:])
def stats(v):
    r=v.pct_change().dropna(); yrs=len(r)/252
    return dict(cagr=(v.iloc[-1]**(1/yrs)-1)*100,sharpe=r.mean()/r.std()*252**.5,maxdd=((v/v.cummax()).min()-1)*100)
if __name__=='__main__':
    rk=[(k,sc) for k,sc,_ in S if k<len(days)-1]
    ic=[]
    for a,(k,sc) in enumerate(rk):
        e=rk[a+1][0] if a+1<len(rk) else len(days)-1; nr=np.prod(1+Rv[k+1:e+1],axis=0)-1; o=np.isfinite(sc); ic.append(spearmanr(sc[o],nr[o])[0])
    ic=np.array(ic); T=ic.mean()/ic.std(ddof=1)*len(ic)**.5
    k0=rk[0][0]; sv=(SY.iloc[k0:]/SY.iloc[k0]); out={}
    v,tn=sim(rk); out['News picker']={**stats(v),'after_tax':sim(rk,after_tax=True),'turnover_mo':tn*100}
    out['SPY']={**stats(sv),'after_tax':sv.iloc[-1]-(sv.iloc[-1]-1)*LT,'turnover_mo':0}
    ew=[(k,np.where(M[k]&np.isfinite(R.values[k]),0.,np.nan)) for k,_ in rk]; w,tw=sim(ew,N=600,keepN=600); out['Every S&P stock equally']={**stats(w),'turnover_mo':tw*100}
    lo,tl=sim([(k,-sc) for k,sc in rk]); out['50 worst-scored']={**stats(lo),'turnover_mo':tl*100}
    print(pd.DataFrame(out).T.round(3).to_string()); print('months',len(ic),'IC %.4f t %.2f'%(ic.mean(),T))
    Y=lambda x:(x.groupby(x.index.year).last().pct_change()*100).dropna().round(2); print(pd.DataFrame({'news':Y(v),'spy':Y(sv),'equal':Y(w)}).to_string())
    # sanity: a perfect crystal ball must win big, random scores must land near the average
    rng=np.random.default_rng(0); orc=[]
    for a,(k,sc) in enumerate(rk): 
        e=rk[a+1][0] if a+1<len(rk) else len(days)-1; nr=np.prod(1+Rv[k+1:e+1],axis=0)-1; orc.append((k,np.where(np.isfinite(sc),nr,np.nan)))
    print('oracle',round(stats(sim(orc)[0])['cagr'],1)); rn=[stats(sim([(k,np.where(np.isfinite(sc),rng.random(len(sc)),np.nan)) for k,sc in rk])[0])['cagr'] for _ in range(8)]; print('random',np.round(rn,2))
    json.dump({'stats':out,'ic':ic.mean(),'t':T,'months':len(ic)},open('results.json','w'),indent=1,default=float); pd.DataFrame({'news':v,'spy':sv,'equal':w}).to_pickle('paths.pkl')
