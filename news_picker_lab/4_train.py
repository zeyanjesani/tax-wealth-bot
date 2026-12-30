import pandas as pd,numpy as np,scipy.sparse as sp,time
from sklearn.linear_model import SGDClassifier
from scipy.stats import spearmanr
from joblib import Parallel,delayed
X=sp.load_npz('X.npz');d=pd.read_pickle('d.pkl');R=pd.read_pickle('R.pkl');M=pd.read_pickle('M3.pkl').values;days=R.index
i,s,y=d.i.values,d.s.values,d.y.values; S=R.shape[1]; Rv=R.values
me=[k for k in range(len(days)-1) if days[k].month!=days[k+1].month]+[len(days)-1]
def model(cut,alpha):
    tr=np.where((i<cut)&(i>=days.searchsorted(pd.Timestamp('2010-01-01')))&np.isfinite(y))[0]
    A=X[tr]; df=np.asarray((A>0).sum(0)).ravel()
    C=sp.csr_matrix((np.ones(len(tr),np.float32),(s[tr],np.arange(len(tr)))),shape=(S,len(tr)))@A
    keep=np.where(((C>0).sum(0).A1>=30)&(df>=60))[0]        # word must appear for 30+ companies
    idf=np.log(len(tr)/df[keep]).astype(np.float32)
    A=A[:,keep]@sp.diags(idf); n=np.sqrt(np.asarray(A.multiply(A).sum(1)).ravel()); n[n==0]=1; A=sp.diags((1/n).astype(np.float32))@A
    key=pd.Series(i[tr]*S+s[tr]); w=1/key.map(key.value_counts()).values; w/=w.mean()   # each company-day counts once
    m=SGDClassifier(loss='log_loss',alpha=alpha,max_iter=4,tol=None,average=True,random_state=0).fit(A,(y[tr]>0).astype(int),sample_weight=w)
    return keep,idf,m
def score(mod,k):
    keep,idf,m=mod; te=np.where((i<=k-1)&(i>=k-21))[0]       # news known by the day BEFORE we trade
    A=X[te][:,keep]@sp.diags(idf); n=np.sqrt(np.asarray(A.multiply(A).sum(1)).ravel()); n[n==0]=1; A=sp.diags(1/n)@A
    f=m.decision_function(A); g=f.mean(); tot=np.bincount(s[te],f-g,S); c=np.bincount(s[te],minlength=S)
    out=np.where((c>0)&M[k]&np.isfinite(Rv[k]),tot/(c+3),np.nan); return out,c
def nextret(k,k2): return np.prod(1+np.nan_to_num(Rv[k+1:k2+1]),axis=0)-1
def run(Y,alpha):
    cut=days.searchsorted(pd.Timestamp(f'{Y-1}-11-01'))-0      # articles through Oct; their returns end about a month before the first trade
    mod=model(cut,alpha); res=[]
    for a in range(len(me)-1):
        k=me[a]
        if (days[k].year==Y-1 and days[k].month==12) or (days[k].year==Y and days[k].month<12):
            sc,c=score(mod,k); nr=nextret(k,me[a+1]); o=np.isfinite(sc); res.append((k,sc,spearmanr(sc[o],nr[o])[0],o.sum()))
    top=None
    v=pd.read_pickle('vocab.pkl').values[mod[0]]; w=mod[2].coef_[0]; q=np.argsort(w); top=(list(v[q[-12:]]),list(v[q[:12]]))
    return Y,res,top,len(mod[0])
if __name__=='__main__':
    t=time.time(); val={a:np.mean([r[2] for r in run(2012,a)[1]]) for a in (1e-6,1e-5,1e-4)}; print('alpha check on 2012 only',val)
    al=max(val,key=val.get); out=Parallel(2)(delayed(run)(Y,al) for Y in range(2013,2026)); print('sec',time.time()-t,'alpha',al)
    for Y,res,top,nv in out: print(Y,'words',nv,'IC %.4f'%np.mean([r[2] for r in res]),'stocks',int(np.mean([r[3] for r in res])))
    print('up',out[-1][2][0]);print('down',out[-1][2][1])
    pd.to_pickle([(r[0],r[1],r[2]) for o in out for r in o[1]],'scores.pkl')
