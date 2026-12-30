import pandas as pd
A=pd.read_pickle('A.pkl');M=pd.read_pickle('M.pkl'); keep=A.index.isin(pd.read_pickle('SPY.pkl').index); A=A[keep]; M=M[keep]
R=A.pct_change(fill_method=None)
for s,d in [('PX','2017-06-13'),('PX','2017-10-06'),('CERN','2010-12-17'),('CERN','2011-06-27'),('CERN','2013-07-01'),('NBL','2013-05-29'),('NBL','2020-10-06'),
            ('DHR','2016-07-05'),('BBT','2019-12-09'),('UTX','2020-04-03'),('ARNC','2020-04-01'),('MYL','2020-11-17')]: R.at[pd.Timestamp(d),s]=0.0
# wrong company behind the symbol
for s in ['EP','RX']: R[s]=float('nan'); M[s]=False
# Silicon Valley Bank: the file ends before holders were wiped out
R.at[pd.Timestamp('2023-03-10'),'SIVB']=-1.0
X=R.where(M.shift(1,fill_value=False)); X=X[X.index>='2010-01-01']
print('member moves over 100%:',int((X>1).sum().sum())); ew=X.mean(axis=1); print('equal-weight members/yr',round(((1+ew).prod()**(252/len(ew))-1)*100,2))
R.to_pickle('R.pkl');M.to_pickle('M2.pkl')
