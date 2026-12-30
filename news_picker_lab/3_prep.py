import pandas as pd,numpy as np,glob,scipy.sparse as sp,time,re
import os; DATA=os.path.expanduser('~/Downloads/finsaber')
from sklearn.feature_extraction.text import CountVectorizer
from joblib import Parallel,delayed
t0=time.time()
R=pd.read_pickle('R.pkl');M=pd.read_pickle('M2.pkl')
H=pd.read_csv('sp500/S&P 500 Historical Components.csv');E=pd.DatetimeIndex(pd.to_datetime(H.date))
for a,b in [('BF.B','BF-B'),('BRK.B','BRK-B')]:
    has=np.array([a in t.split(',') for t in H.tickers]); M[b]=has[E.searchsorted(M.index,side='right')-1]
M.to_pickle('M3.pkl')
days=R.index
# forward return: enter at close of d+1, leave at close of d+22, minus the average member
lr=np.log1p(R.fillna(0).clip(lower=-.9999)).cumsum().values
n=len(days); F=np.full(lr.shape,np.nan); F[:n-22]=np.exp(lr[22:]-lr[1:n-21])-1
F=np.where(M.values&R.notna().values,F,np.nan); F=F-np.nanmean(F,axis=1,keepdims=True) if True else F
out=[]
for f in sorted(glob.glob(''+DATA+'/news_*.parquet')):
    d=pd.read_parquet(f,columns=['date','symbol','news_text']); d['t']=d.pop('news_text').fillna('').str.slice(0,150); d['date']=pd.to_datetime(d.date)
    d=d.drop_duplicates(['date','symbol','t']); d=d[d.symbol.isin(R.columns)]
    d['i']=days.searchsorted(d.date,side='left')           # weekend news belongs to the next trading day
    d=d[d.i<n]; d['s']=R.columns.get_indexer(d.symbol); d=d[M.values[d.i,d.s]]; d['y']=F[d.i,d.s]
    out.append(d[['i','s','y','t']])
d=pd.concat(out,ignore_index=True); print(len(d),'articles',time.time()-t0)
pat=r"(?u)\b[a-z][a-z']+\b"
cv=CountVectorizer(ngram_range=(1,2),token_pattern=pat,min_df=60,max_features=120000,binary=True,dtype=np.float32)
cv.fit(d.t.sample(600000,random_state=0)); print('vocab',len(cv.vocabulary_),time.time()-t0)
tf=CountVectorizer(ngram_range=(1,2),token_pattern=pat,vocabulary=cv.vocabulary_,binary=True,dtype=np.float32)
ch=np.array_split(np.arange(len(d)),24)
X=sp.vstack(Parallel(2)(delayed(tf.transform)(d.t.values[c]) for c in ch)).tocsr(); print(X.shape,X.nnz,time.time()-t0)
sp.save_npz('X.npz',X,compressed=False); d[['i','s','y']].to_pickle('d.pkl'); pd.Series(cv.get_feature_names_out()).to_pickle('vocab.pkl')
