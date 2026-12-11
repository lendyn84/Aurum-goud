import math
from datetime import timedelta

def fresh(timestamp, now, max_age):
    age = now - timestamp
    return timedelta(0) <= age <= max_age

def safety(now, events, confirmed_until, minutes=30):
    if confirmed_until is None or confirmed_until < now + timedelta(minutes=minutes):
        return False, "Kalender niet bevestigd"
    if any(abs((event-now).total_seconds()) <= minutes*60 for event in events):
        return False, "Belangrijk economisch nieuws binnen veiligheidsvenster"
    return True, "Handmatig gecontroleerd nieuwsvenster"

def evaluate(p, ema50, ema200, rsi, atr, high20, low20, high60, low60, dollar, rate, direction):
    s = 1 if direction == "Long" else -1
    trend = s*(p-ema50)>0 and s*(ema50-ema200)>0
    macro = None if dollar is None or rate is None else s*dollar<0 and s*rate<0
    entry = (50<rsi<70 and p>high20) if s==1 else (30<rsi<50 and p<low20)
    stop = p-s*1.5*atr
    target = high60 if s==1 else low60
    ratio = s*(target-p)/(1.5*atr) if atr>0 else None
    risk = ratio is not None and math.isfinite(ratio) and ratio>=2
    return dict(trend=trend, macro=macro, entry=entry, risk=risk, stop=stop, target=target, ratio=ratio)

def candidate(result, data_ok, news_ok):
    return data_ok and news_ok and all(result[k] is True for k in ("trend","macro","entry","risk"))

def evaluate_v21(p, ema50, ema200, rsi, atr, high20, low20, high60, low60, dollar, rate, direction, strategy="Breakout", low=None, high=None, open_price=None):
    r=evaluate(p,ema50,ema200,rsi,atr,high20,low20,high60,low60,dollar,rate,direction)
    s=1 if direction=="Long" else -1
    momentum=50<rsi<70 if s==1 else 30<rsi<50
    trigger=p>high20 if s==1 else p<low20
    if strategy=="Pullback":
        trigger=all(v is not None for v in (low,high,open_price)) and (low<=ema50<p and p>open_price if s==1 else high>=ema50>p and p<open_price)
    r["entry"]=bool(momentum and trigger)
    # Project prior 20-bar range beyond breakout boundary; not a forecast.
    boundary=high20 if s==1 else low20
    projected=boundary+s*(high20-low20)
    historical=high60 if s==1 else low60
    target=historical if s*(historical-p)>0 else projected
    method="Historisch niveau" if s*(historical-p)>0 else "Rangeprojectie"
    if strategy=="Breakout" and s*(projected-p)>s*(target-p):
        target=projected
        method="Rangeprojectie"
    ratio=s*(target-p)/(1.5*atr) if atr>0 else None
    r.update(target=target,ratio=ratio,risk=bool(ratio is not None and math.isfinite(ratio) and ratio>=2),method=method,momentum=bool(momentum),trigger=bool(trigger))
    return r
