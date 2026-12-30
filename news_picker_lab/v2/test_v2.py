import sys; sys.path.insert(0,'v2'); sys.path.insert(0,'.')
import v2,bt,numpy as np,pandas as pd,glob,json,os
from scipy.stats import spearmanr
R,M,days,Rv=bt.R,bt.M,bt.days,bt.Rv; S=R.shape[1]
d=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(os.path.expanduser('~/Downloads/finsaber/finbert/scores_*.parquet')))])
d=d[d.symbol.isin(R.columns)]; i=days.searchsorted(pd.to_datetime(d.date)); s=R.columns.get_indexer(d.symbol); x=d.score.values
rk=[]
for k,_,_ in bt.S:
    if k>=len(days)-1: continue
    w=(i<=k-1)&(i>=k-63); g=x[w].mean(); tot=np.bincount(s[w],x[w]-g,S); c=np.bincount(s[w],minlength=S)
    rk.append((k,np.where((c>=3)&M[k]&np.isfinite(R.values[k]),tot/(c+3),np.nan)))
print('eligible per month',np.mean([np.isfinite(q).sum() for _,q in rk]))
v=v2.run(rk,sleeve_only=True); mix=v2.run(rk); sv=bt.SY.iloc[rk[0][0]:]/bt.SY.iloc[rk[0][0]]
rng=np.random.default_rng(2026); RN=[v2.run([(k,np.where(np.isfinite(q),rng.random(S),np.nan)) for k,q in rk],sleeve_only=True) for _ in range(100)]
rc=np.array([bt.stats(r)['cagr'] for r in RN]); me=bt.stats(v)
beat=int((rc<me['cagr']).sum()); at_mix=v2.run(rk,tax=True); at_spy=sv.iloc[-1]-(sv.iloc[-1]-1)*.238
print('stock part',me,'\nrandom: mean %.2f, 5-95%% %.2f to %.2f'%(rc.mean(),*np.percentile(rc,[5,95])),'beats',beat,'of 100')
print('80/20 mix',bt.stats(mix),'\nSPY',bt.stats(sv)); print('after tax: mix %.3f vs index %.3f'%(at_mix,at_spy))
Y=lambda x:(x.groupby(x.index.year).last().pct_change()*100).dropna().round(2)
print(pd.DataFrame({'stock part':Y(v),'mix':Y(mix),'spy':Y(sv),'random avg':pd.concat([Y(r) for r in RN],axis=1).mean(axis=1).round(2)}).to_string())
H=253; ic=[]
for k,q in rk:
    if k+H>=len(days): break
    o=np.isfinite(q); ic.append(spearmanr(q[o],np.prod(1+Rv[k+1:k+H],axis=0)[o])[0])
print('1-yr rank IC',np.mean(ic)); ic=[]
for a,(k,q) in enumerate(rk[:-1]):
    o=np.isfinite(q); ic.append(spearmanr(q[o],np.prod(1+Rv[k+1:rk[a+1][0]+1],axis=0)[o])[0])
print('1-mo IC %.4f t %.2f'%(np.mean(ic),np.mean(ic)/np.std(ic,ddof=1)*len(ic)**.5))
json.dump(dict(stock_part=me,random_mean=rc.mean(),beats=beat,mix=bt.stats(mix),spy=bt.stats(sv),after_tax_mix=at_mix,after_tax_spy=at_spy),open('v2/results_v2.json','w'),default=float,indent=1)
pd.DataFrame({'mix':mix,'spy':sv,'stock':v,'lo':pd.concat(RN,axis=1).quantile(.05,axis=1),'hi':pd.concat(RN,axis=1).quantile(.95,axis=1)}).to_pickle('v2/paths.pkl')
