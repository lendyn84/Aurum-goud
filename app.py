import streamlit as st
import pandas as pd
import yfinance as yf
import requests
from datetime import datetime, timedelta, timezone
from io import StringIO
from html import escape
from engine import evaluate_v21, fresh, safety, candidate
from lab import scan, simulate

st.set_page_config(page_title="AURUM V2.1", layout="wide")
st.markdown("""<style>
.block-container {max-width:1100px;padding-top:2rem}
h1,h2,h3 {color:#b88b43}
[data-testid="stMetric"] {border:1px solid #806538;border-radius:12px;padding:12px}
.aurum-help-row {position:relative;margin:0 0 .45rem}
.aurum-help {display:inline-block;vertical-align:middle}
.aurum-help summary {
    display:inline-flex;align-items:center;justify-content:center;
    width:28px;height:28px;list-style:none;cursor:pointer;color:inherit
}
.aurum-help summary::-webkit-details-marker {display:none}
.aurum-help-icon {
    display:inline-grid;place-items:center;width:18px;height:18px;
    border:1px solid #b88b43;border-radius:50%;font-size:.75rem;font-weight:700
}
.aurum-help summary:focus-visible {outline:2px solid #b88b43;border-radius:50%}
.aurum-help-text {
    display:none;position:absolute;z-index:5;top:100%;left:0;
    width:min(100%, 28rem);padding:.65rem .8rem;box-sizing:border-box;
    background:#272119;color:#fff4df;border:1px solid #b88b43;
    border-radius:8px;font-size:.875rem;overflow-wrap:anywhere
}
.aurum-help[open] + .aurum-help-text,
.aurum-help:has(summary:focus-visible) + .aurum-help-text {display:block}
@media (hover:hover) and (pointer:fine) {
    .aurum-help:hover + .aurum-help-text,
    .aurum-help-text:hover {display:block}
}
@media(max-width:640px){.block-container{padding:1rem}}
</style>""",unsafe_allow_html=True)
st.title("AURUM | V2.1")
st.caption("Gold Trading Intelligence • onderzoek • GC=F goudfutures, geen XAU/USD brokerfeed")
@st.cache_data(ttl=60)
def prices(symbol,period,interval):
    d=yf.Ticker(symbol).history(period=period,interval=interval,auto_adjust=False)
    if d.empty: raise ValueError("Geen koersdata")
    return d.dropna(subset=["Close"])
@st.cache_data(ttl=3600)
def realrate():
    r=requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv",params={"id":"DFII10"},timeout=15)
    r.raise_for_status()
    d=pd.read_csv(StringIO(r.text))
    d["DFII10"]=pd.to_numeric(d["DFII10"],errors="coerce")
    return d.dropna().tail(2)

def help_row(key, label, explanation, prefix="", detail=""):
    tooltip_id = f"aurum-help-{key}"
    st.markdown(
        f'<div class="aurum-help-row">{escape(prefix)}<strong>{escape(label)}</strong> '
        f'<details class="aurum-help"><summary aria-label="Uitleg over {escape(label)}" '
        f'aria-describedby="{tooltip_id}"><span class="aurum-help-icon" aria-hidden="true">?</span>'
        f'</summary></details><span class="aurum-help-text" id="{tooltip_id}">'
        f'{escape(explanation)}</span>{escape(detail)}</div>',
        unsafe_allow_html=True,
    )


CHECK_HELP = {
    "trend": "EMA50 en EMA200 zijn gemiddelden van de slotkoers over 50 en 200 koersbalken. Recente koersen tellen zwaarder mee. Bij long moet de slotkoers boven EMA50 staan en EMA50 boven EMA200. Bij short geldt de omgekeerde volgorde.",
    "macro": "DXY meet de kracht van de Amerikaanse dollar tegenover een mandje valuta. De reële rente is hier de Amerikaanse tienjaarsrente gecorrigeerd voor verwachte inflatie. Voor long moeten beide zijn gedaald ten opzichte van de vorige meting. Voor short moeten beide zijn gestegen. Een wit rondje betekent dat minstens één meting ontbreekt.",
    "entry": "RSI meet momentum. Breakout vereist een uitbraak van de vorige 20 candles; Pullback vereist een EMA50-test en herstel in trendrichting.",
    "risk": "Stopafstand is 1,5 ATR. Doel is een historisch niveau of rangeprojectie. Minimaal 2R vóór kosten.",
}

help_row("timeframe", "Timeframe", "H1 = uur, H4 = vier uur, D1 = dag.")
strategy=st.radio("Strategie",["Breakout","Pullback"],horizontal=True,help="Breakout: uitbraak vorige 20 candles. Pullback: EMA50 aanraken en in trendrichting sluiten.")
tf=st.radio("Timeframe",["H1","H4","D1"],index=1,horizontal=True)
auto=st.toggle("Automatisch verversen (60 seconden)",value=True)
if st.button("Ververs nu"):
    st.cache_data.clear()
with st.expander("Economisch veiligheidsfilter",expanded=True):
    st.markdown("Controleer zelf de kalender voor Fed, CPI, PCE en arbeidsmarktcijfers. Zonder bevestiging blijft het signaal geblokkeerd. Alle tijden in UTC.")
    st.link_button("Officiële Fed-kalender","https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")
    st.link_button("BLS publicatiekalender","https://www.bls.gov/schedule/")
    st.link_button("BEA publicatiekalender","https://www.bea.gov/news/schedule")
    raw=st.text_area("Belangrijke publicaties (UTC, één per regel: YYYY-MM-DD HH:MM)")
    if st.button("Kalender gecontroleerd voor komende 2 uur"):
        try:
            st.session_state.events=[datetime.strptime(x.strip(),"%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc) for x in raw.splitlines() if x.strip()]
            st.session_state.confirmed_until=datetime.now(timezone.utc)+timedelta(hours=2)
            st.session_state.calendar_raw=raw
        except ValueError:
            st.session_state.confirmed_until=None
            st.error("Ongeldige datum of tijd")
    if st.session_state.get("calendar_raw")!=raw:
        st.session_state.confirmed_until=None

@st.fragment(run_every="60s" if auto else None)
def dashboard():
    now=datetime.now(timezone.utc)
    news_ok,news_detail=safety(now,st.session_state.get("events",[]),st.session_state.get("confirmed_until"))
    st.caption("Laatste controle UTC: "+now.strftime("%Y-%m-%d %H:%M:%S"))
    try:
        d=prices("GC=F","60d" if tf!="D1" else "2y","1h" if tf!="D1" else "1d").copy()
        d.index=d.index.tz_convert("UTC")
        if tf=="H4":
            d=d.resample("4h").agg({"Open":"first","High":"max","Low":"min","Close":"last"}).dropna()
        latest=d.index[-1].to_pydatetime()
        hours={"H1":1,"H4":4,"D1":24}[tf]
        data_ok=fresh(latest,now,timedelta(hours=hours+1))
        d=d.iloc[:-1].copy()
        if len(d)<201: raise ValueError("Onvoldoende historie")
        data_ok=data_ok and fresh(d.index[-1].to_pydatetime(),now,timedelta(hours=2*hours+1))
        c=d.Close
        d["EMA50"]=c.ewm(span=50,adjust=False).mean()
        d["EMA200"]=c.ewm(span=200,adjust=False).mean()
        delta=c.diff()
        gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
        loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
        rsi=float((100-100/(1+gain/loss)).iloc[-1])
        atr=float(pd.concat([d.High-d.Low,(d.High-c.shift()).abs(),(d.Low-c.shift()).abs()],axis=1).max(axis=1).ewm(alpha=1/14,adjust=False).mean().iloc[-1])
        p=float(c.iloc[-1])
        dollar=rate=None
        macro_detail="Macrodata onbekend of verouderd"
        try:
            dx=prices("DX-Y.NYB","1mo","1d").iloc[:-1]
            rr=realrate()
            if fresh(dx.index[-1].to_pydatetime(),now,timedelta(days=5)) and fresh(pd.to_datetime(rr.iloc[-1,0],utc=True).to_pydatetime(),now,timedelta(days=5)):
                dollar=float(dx.Close.iloc[-1]-dx.Close.iloc[-2])
                rate=float(rr.DFII10.iloc[-1]-rr.DFII10.iloc[-2])
                macro_detail=f"DXY {dollar:+.2f} ({dx.index[-1].date()}); reële rente {rate:+.2f} pp ({rr.iloc[-1,0]})"
        except Exception:
            pass
        st.metric("Laatste gebruikte slotkoers (USD)",f"{p:,.2f}")
        st.caption(f"Laatste bronbar: {latest} | Signaalbar: {d.index[-1]} | RSI {rsi:.1f} | ATR {atr:.2f}")
        st.line_chart(d[["Close","EMA50","EMA200"]].tail(120))
        if not data_ok: st.error("BLOCK — koersdata verouderd of tijdstempel ongeldig")
        else: st.info("Koersdata binnen ingestelde tijdslimiet; geen garantie op realtime data")
        if not news_ok: st.warning("BLOCK — "+news_detail)
        else: st.info(news_detail)
        cols=st.columns(2)
        for col,direction in zip(cols,["Long","Short"]):
            result=evaluate_v21(p,float(d.EMA50.iloc[-1]),float(d.EMA200.iloc[-1]),rsi,atr,float(d.High.iloc[-21:-1].max()),float(d.Low.iloc[-21:-1].min()),float(d.High.iloc[-61:-1].max()),float(d.Low.iloc[-61:-1].min()),dollar,rate,direction,strategy,float(d.Low.iloc[-1]),float(d.High.iloc[-1]),float(d.Open.iloc[-1]))
            with col:
                st.subheader(direction.upper())
                keys=["trend","macro","entry","risk"]
                st.metric("Voorwaarden",f"{sum(result[k] is True for k in keys)}/4")
                details=[("Trend","Koers en EMA50/200 in dezelfde richting"),("Macro",macro_detail),("Instap",f"RSI {rsi:.1f}; momentum {result['momentum']}; trigger {result['trigger']}"),("Risico/rendement",f"Doel: {result['method']}; stop: 1,5 ATR; minimaal 2R")]
                for k,(label,detail) in zip(keys,details):
                    v=result[k]
                    help_row(f"{direction}-{k}", label, CHECK_HELP[k], prefix=("⚪" if v is None else "✅" if v else "❌")+" ", detail=" — "+detail)
                with st.expander("ⓘ Uitleg en diagnostiek"):
                    st.write(f"EMA50 {d.EMA50.iloc[-1]:.2f}; EMA200 {d.EMA200.iloc[-1]:.2f}. Long vereist koers > EMA50 > EMA200; short omgekeerd.")
                    st.write("DXY meet dollarkracht; reële rente is inflatiegecorrigeerde rente. Beide moeten de richting ondersteunen.")
                    st.write("RSI meet momentum (0–100); ATR meet koersbeweging, niet richting. Breakout vereist een uitbraak; pullback een EMA50-test met herstel.")
                    st.write("Rangeprojectie = uitbraakniveau plus/min de breedte van de vorige 20 candles. Geen voorspelling. R/R vergelijkt afstand tot doel en stop.")
                    st.write(f"Uitbraakgrenzen: {d.Low.iloc[-21:-1].min():.2f} / {d.High.iloc[-21:-1].max():.2f}")
                st.write(f"Stop: {result['stop']:.2f} | Doel: {result['target']:.2f}")
                if result["ratio"] is not None: st.write(f"R/R: {result['ratio']:.2f}")
                if not data_ok or not news_ok: st.error("BLOCK")
                elif candidate(result,data_ok,news_ok): st.success("Onderzoekskandidaat — handmatige controle")
                else: st.warning("WAIT")
        st.caption("Koersdoelen zijn historische niveaus of rangeprojecties, geen voorspellingen. Geen orders, geen bewezen rendement. Controleer brokerkoers, spreads en nieuws.")
    except Exception as e:
        st.error(f"BLOCK — geen betrouwbaar signaal: {e}")
dashboard()

st.divider()
st.header("Strategy Lab")
st.caption("Technische backtest: historische macropublicatietijden en nieuws ontbreken. Geen volledige 4/4-backtest; macro blijft onbekend. Geen live orders.")
lab_tf=st.selectbox("Historisch timeframe",["H1","H4","D1"],index=1)
lab_strategy=st.selectbox("Teststrategie",["Breakout","Pullback"])
cost=st.number_input("Totale geschatte kosten per ounce (USD)",min_value=0.0,value=0.5,step=0.1)
if st.button("Voer historische test uit"):
    try:
        hist=prices("GC=F","2y" if lab_tf=="D1" else "60d","1d" if lab_tf=="D1" else "1h").copy()
        hist.index=hist.index.tz_convert("UTC")
        if lab_tf=="H4":
            hist=hist.resample("4h").agg({"Open":"first","High":"max","Low":"min","Close":"last"}).dropna()
        hist=hist.iloc[:-1]
        sig=scan(hist,lab_strategy)
        if sig.empty: raise ValueError("Onvoldoende historie")
        trades=simulate(hist,sig,cost)
        st.session_state.lab_result=(sig,trades,lab_tf,lab_strategy,cost)
    except Exception as e:
        st.error(f"Backtest mislukt: {e}")
if "lab_result" in st.session_state:
    sig,trades,lt,ls,lc=st.session_state.lab_result
    st.caption(f"Resultaat: {lt} / {ls} / kosten USD {lc:.2f}. Volgende candle-open; maximaal 20 candles; één positie; stop eerst bij dubbel geraakt niveau.")
    st.write(f"Periode: {sig.time.min()} — {sig.time.max()}")
    st.bar_chart(pd.Series({k:100*sig[k].eq(True).mean() for k in ["trend","entry","risk","technical"]},name="Percentage"))
    st.info("Macro: onbekend; volledige signalen niet beoordeelbaar.")
    st.metric("Technische kandidaten",int(sig.technical.sum()))
    st.metric("Afgesloten simulaties",len(trades))
    if not trades.empty:
        st.metric("Netto resultaat (R)",f"{trades.R.sum():.2f}")
        st.metric("Winnende simulaties",f"{100*(trades.R>0).mean():.1f}%")
        st.line_chart(trades.set_index("exit_time").R.cumsum())
        st.dataframe(trades,use_container_width=True)
    st.subheader("Historische signalen")
    st.dataframe(sig.tail(200),use_container_width=True)
    st.download_button("Download volledige signaalhistorie",sig.to_csv(index=False),"aurum-signalen.csv","text/csv")
    st.caption("Historisch gereconstrueerd, niet permanent opgeslagen. Futures-roll, slippage en kalender ontbreken; geen bewijs van rendement.")
