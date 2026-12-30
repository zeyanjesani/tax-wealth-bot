import pandas as pd, numpy as np, glob
import os; DATA=os.path.expanduser('~/Downloads/finsaber')
P=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(''+DATA+'/prices_*.parquet'))])
P['date']=pd.to_datetime(P.date); P=P[P.adjusted_close>0]
H=pd.read_csv('sp500/S&P 500 Historical Components.csv'); H['date']=pd.to_datetime(H.date)
days=pd.DatetimeIndex(sorted(P.date.unique()))
A=P.pivot(index='date',columns='symbol',values='adjusted_close'); C=P.pivot(index='date',columns='symbol',values='close')
# membership
M=pd.DataFrame(False,index=days,columns=A.columns); miss={}
hist=[(d,set(t.split(','))) for d,t in zip(H.date,H.tickers)]
j=0; ends=[h[0] for h in hist]
cov=[]
for i,d in enumerate(days):
    k=np.searchsorted(ends,d,side='right')-1; s=hist[k][1]; ok=[x for x in s if x in A.columns]
    M.iloc[i,M.columns.get_indexer(ok)]=True
    if i%252==0:
        have=[x for x in ok if not np.isnan(A.at[d,x])]; cov.append((d.date(),len(s),len(ok),len(have),sorted(s-set(have))[:14]))

R=A.pct_change(fill_method=None); RC=C.pct_change(fill_method=None)
big=R.where((R.abs()>.4)&M.shift(1,fill_value=False)).stack().dropna(); print('big member moves',len(big))
print(pd.DataFrame({'adj':big,'raw':[RC.at[i] for i in big.index]}).to_string())
gap=[]
for s in A: 
    a=A[s].dropna()
    if a.index[-1]<pd.Timestamp('2025-12-20') and M[s].any():
        lm=M.index[M[s]][-1]; gap.append((s,a.index[-1].date(),lm.date(),round(a.iloc[-1]/a.iloc[-21]-1,2) if len(a)>21 else None))
g=pd.DataFrame(gap,columns=['s','lastprice','lastmember','ret20']); g=g[pd.to_datetime(g.lastprice)<=pd.to_datetime(g.lastmember)+pd.Timedelta(days=10)]
print(len(g)); print(g[g.ret20<-.2].to_string())
A.to_pickle('A.pkl');M.to_pickle('M.pkl')
