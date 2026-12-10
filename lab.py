import pandas as pd
from engine import evaluate_v21

KEYS=("trend","macro","entry","risk")

def indicators(d):
    d=d.copy()
    c=d.Close
    d["EMA50"]=c.ewm(span=50,adjust=False).mean()
    d["EMA200"]=c.ewm(span=200,adjust=False).mean()
    delta=c.diff()
    gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    d["RSI"]=100-100/(1+gain/loss)
    d["ATR"]=pd.concat([d.High-d.Low,(d.High-c.shift()).abs(),(d.Low-c.shift()).abs()],axis=1).max(axis=1).ewm(alpha=1/14,adjust=False).mean()
    for n in (20,60):
        d[f"H{n}"]=d.High.shift(1).rolling(n).max()
        d[f"L{n}"]=d.Low.shift(1).rolling(n).min()
    return d

def signal(row,direction,strategy,dollar=None,rate=None):
    return evaluate_v21(float(row.Close),float(row.EMA50),float(row.EMA200),float(row.RSI),float(row.ATR),float(row.H20),float(row.L20),float(row.H60),float(row.L60),dollar,rate,direction,strategy,float(row.Low),float(row.High),float(row.Open))

def scan(d,strategy,macro=None):
    rows=[]
    for stamp,row in indicators(d).iloc[200:].iterrows():
        dollar,rate=(None,None) if macro is None else macro.get(stamp,(None,None))
        for direction in ("Long","Short"):
            r=signal(row,direction,strategy,dollar,rate)
            rows.append(dict(time=stamp,direction=direction,**r,technical=all(r[k] is True for k in ("trend","entry","risk")),full=all(r[k] is True for k in KEYS)))
    return pd.DataFrame(rows)

def simulate(d,signals,cost=0.5,max_bars=20,full=False):
    trades=[]
    if signals.empty: return pd.DataFrame()
    eligible=signals[signals["full" if full else "technical"]]
    next_allowed=0
    for _,r in eligible.iterrows():
        i=d.index.get_loc(r.time)+1
        if i<next_allowed or i>=len(d): continue
        s=1 if r.direction=="Long" else -1
        entry=float(d.Open.iloc[i])
        risk=s*(entry-r.stop)
        if risk<=0 or s*(r.target-entry)<2*risk: continue
        end=min(i+max_bars,len(d))
        exit_price=None
        for j in range(i,end):
            bar=d.iloc[j]
            if s*(bar.Open-r.stop)<=0:
                exit_price=float(bar.Open); reason="Stop gap"; break
            if (bar.Low<=r.stop if s==1 else bar.High>=r.stop):
                exit_price=r.stop; reason="Stop"; break
            if (bar.High>=r.target if s==1 else bar.Low<=r.target):
                exit_price=r.target; reason="Doel"; break
        if exit_price is None:
            if end==len(d) and end-i<max_bars: break
            j=end-1; exit_price=float(d.Close.iloc[j]); reason="Time exit"
        trades.append(dict(signal=r.time,entry_time=d.index[i],exit_time=d.index[j],direction=r.direction,entry=entry,exit=exit_price,reason=reason,R=(s*(exit_price-entry)-cost)/risk))
        next_allowed=j+1
    return pd.DataFrame(trades)
