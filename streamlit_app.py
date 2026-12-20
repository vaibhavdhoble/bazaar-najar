# बाजार नजर — शेअर वर जाईल की खाली, फंडामेंटल आणि टेक्निकल ताकद
# Streamlit Community Cloud वर फुकट चालवता येतं. डेटा: Yahoo Finance (yfinance).
# हा आर्थिक सल्ला नाही. संकेत फक्त ठरवलेल्या नियमांवर आधारित आहेत.

import html
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

import options_signals as opt

st.set_page_config(page_title="बाजार नजर", page_icon="📈", layout="centered")

# ------------------------------------------------------------
# सेटिंग्ज — हवं तर बदला
# ------------------------------------------------------------
BIG50 = {
    "RELIANCE": "Reliance Industries", "TCS": "TCS", "HDFCBANK": "HDFC Bank",
    "ICICIBANK": "ICICI Bank", "INFY": "Infosys", "BHARTIARTL": "Bharti Airtel",
    "SBIN": "SBI", "ITC": "ITC", "LT": "Larsen & Toubro", "HINDUNILVR": "Hindustan Unilever",
    "KOTAKBANK": "Kotak Bank", "AXISBANK": "Axis Bank", "BAJFINANCE": "Bajaj Finance",
    "BAJAJFINSV": "Bajaj Finserv", "BAJAJ-AUTO": "Bajaj Auto", "M&M": "Mahindra & Mahindra",
    "MARUTI": "Maruti Suzuki", "SUNPHARMA": "Sun Pharma", "HCLTECH": "HCL Tech",
    "WIPRO": "Wipro", "TECHM": "Tech Mahindra", "TITAN": "Titan", "ULTRACEMCO": "UltraTech Cement",
    "ASIANPAINT": "Asian Paints", "NESTLEIND": "Nestle India", "NTPC": "NTPC",
    "POWERGRID": "Power Grid", "ONGC": "ONGC", "COALINDIA": "Coal India",
    "TATASTEEL": "Tata Steel", "JSWSTEEL": "JSW Steel", "HINDALCO": "Hindalco",
    "ADANIENT": "Adani Enterprises", "ADANIPORTS": "Adani Ports", "GRASIM": "Grasim",
    "CIPLA": "Cipla", "DRREDDY": "Dr Reddy's", "APOLLOHOSP": "Apollo Hospitals",
    "EICHERMOT": "Eicher Motors", "HEROMOTOCO": "Hero MotoCorp", "BEL": "Bharat Electronics",
    "TRENT": "Trent", "TATACONSUM": "Tata Consumer", "HDFCLIFE": "HDFC Life",
    "SBILIFE": "SBI Life", "SHRIRAMFIN": "Shriram Finance", "INDUSINDBK": "IndusInd Bank",
    "BPCL": "BPCL", "JIOFIN": "Jio Financial", "ETERNAL": "Eternal (Zomato)",
}
DEFAULT_WATCH = ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ITC"]
SIGNAL_SCORE = 4      # इतका स्कोअर (+/-) झाला तरच तेजी/मंदी संकेत
STOP_ATR = 2.0        # स्टॉप-लॉस = भाव ± 2 × ATR
TARGET_ATR = 3.0      # टार्गेट  = भाव ± 3 × ATR
HOLD_DAYS = 20        # टार्गेट/स्टॉपसाठी किती दिवस वाट पाहायची (बॅकटेस्ट)

# ------------------------------------------------------------
# दिसणं
# ------------------------------------------------------------
st.markdown("""
<style>
.block-container{padding-top:1.5rem;max-width:860px}
h1{font-size:2.3rem!important;margin-bottom:0!important}
h1 b{color:#ff4f00}
.pill{display:inline-block;padding:4px 14px;border-radius:999px;font-weight:700;color:#fff;font-size:1rem}
.bull{background:#0a7a3f}.bear{background:#c4122f}.neut{background:#6b6f76}
.meter{border:1px solid rgba(128,128,128,.35);border-radius:12px;padding:10px 12px}
.meter span{font-size:.85rem;opacity:.75}
.meter b{display:block;font-size:1.25rem;margin:2px 0 6px}
.seg{display:grid;grid-template-columns:repeat(3,1fr);gap:4px}
.seg i{height:8px;border-radius:4px;background:rgba(128,128,128,.3)}
.small{font-size:.85rem;opacity:.75}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------
# मदत
# ------------------------------------------------------------
def ok(x):
    return x is not None and not (isinstance(x, float) and (math.isnan(x) or math.isinf(x)))


def inr(x, dec=2):
    """भारतीय पद्धतीने ₹ 1,23,456.78"""
    if not ok(x):
        return "—"
    neg = x < 0
    s = f"{abs(x):.{dec}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts) + "," + tail
    return ("-" if neg else "") + "₹" + whole + ("." + frac if frac else "")


def pct(x, dec=1):
    return "—" if not ok(x) else f"{x:.{dec}f}%"


def to_yahoo(sym):
    s = sym.strip().upper().replace(" ", "")
    if s.endswith(".NS") or s.endswith(".BO") or s.startswith("^"):
        return s
    return s + ".NS"


def name_of(sym):
    base = sym.replace(".NS", "").replace(".BO", "")
    return BIG50.get(base, base)


# ------------------------------------------------------------
# डेटा (Yahoo Finance) — cache मुळे वारंवार डाउनलोड होत नाही
# ------------------------------------------------------------
@st.cache_data(ttl=900, show_spinner=False)
def get_hist(ysym, period="3y"):
    df = yf.Ticker(ysym).history(period=period, interval="1d", auto_adjust=False)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def get_fund(ysym):
    t = yf.Ticker(ysym)
    try:
        info = t.info or {}
    except Exception:
        info = {}
    f = {
        "name": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector") or "",
        "industry": info.get("industry") or "",
        "mcap": info.get("marketCap"),
        "pe": info.get("trailingPE"),
        "pb": info.get("priceToBook"),
        "roe": info.get("returnOnEquity"),
        "de": info.get("debtToEquity"),
        "margin": info.get("profitMargins"),
        "insiders": info.get("heldPercentInsiders"),
        "div": info.get("dividendYield"),
        "rev_cagr": None, "np_cagr": None, "years": None,
    }
    if ok(f["roe"]):
        f["roe"] *= 100
    if ok(f["margin"]):
        f["margin"] *= 100
    if ok(f["insiders"]):
        f["insiders"] *= 100
    if ok(f["de"]):
        f["de"] /= 100          # Yahoo टक्केवारीत देतो (35 = 0.35)
    if ok(f["mcap"]):
        f["mcap"] /= 1e7        # कोटी
    try:
        inc = t.income_stmt
        if inc is not None and not inc.empty:
            def cagr(row):
                if row not in inc.index:
                    return None, None
                v = inc.loc[row].dropna()
                if len(v) < 2:
                    return None, None
                n = min(3, len(v) - 1)
                new, old = float(v.iloc[0]), float(v.iloc[n])
                if old <= 0 or new <= 0:
                    return (None if old <= 0 else -100.0), n
                return ((new / old) ** (1 / n) - 1) * 100, n
            f["rev_cagr"], f["years"] = cagr("Total Revenue")
            f["np_cagr"], n2 = cagr("Net Income")
            f["years"] = f["years"] or n2
    except Exception:
        pass
    return f


@st.cache_data(ttl=1800, show_spinner=False)
def get_many(ysyms):
    data = yf.download(list(ysyms), period="1y", interval="1d", group_by="ticker",
                       auto_adjust=False, threads=True, progress=False)
    out = {}
    if data is None or data.empty:
        return out
    for s in ysyms:
        try:
            df = data[s] if isinstance(data.columns, pd.MultiIndex) else data
            df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
            if len(df) > 60:
                df.index = pd.to_datetime(df.index).tz_localize(None)
                out[s] = df
        except Exception:
            continue
    return out


# ------------------------------------------------------------
# टेक्निकल गणित
# ------------------------------------------------------------
def indicators(df):
    c, h, l, v = df["Close"], df["High"], df["Low"], df["Volume"]
    o = df.copy()
    o["EMA20"] = c.ewm(span=20, adjust=False).mean()
    o["SMA50"] = c.rolling(50).mean()
    o["SMA200"] = c.rolling(200).mean()
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    o["RSI"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    o["MACD"] = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    o["MACDs"] = o["MACD"].ewm(span=9, adjust=False).mean()
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    o["ATR"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    o["VOL20"] = v.rolling(20).mean()
    o["HI20"] = h.rolling(20).max().shift(1)
    o["LO20"] = l.rolling(20).min().shift(1)
    return o


def score_series(o):
    """प्रत्येक दिवसाचा स्कोअर −7 ते +7"""
    c = o["Close"]

    def pm(cond, valid):
        return np.where(valid, np.where(cond, 1, -1), 0)

    s = (pm(c > o["SMA50"], o["SMA50"].notna())
         + pm(c > o["SMA200"], o["SMA200"].notna())
         + pm(o["SMA50"] > o["SMA200"], o["SMA200"].notna())
         + pm(c > o["EMA20"], o["EMA20"].notna())
         + pm(o["MACD"] > o["MACDs"], o["MACDs"].notna()))
    rsi = o["RSI"]
    s = s + np.where((rsi >= 55) & (rsi <= 72), 1, np.where(rsi <= 45, -1, 0))
    s = s + np.where(c > o["HI20"], 1, np.where(c < o["LO20"], -1, 0))
    return pd.Series(s, index=o.index)


def analyse(df):
    o = indicators(df)
    sc = score_series(o)
    last = o.iloc[-1]
    score = int(sc.iloc[-1])
    price, atr = float(last["Close"]), float(last["ATR"])
    prev = float(o["Close"].iloc[-2]) if len(o) > 1 else price
    trend = "bullish" if score >= SIGNAL_SCORE else "bearish" if score <= -SIGNAL_SCORE else "neutral"
    tech = "strong" if score >= 3 else "weak" if score <= -3 else "average"

    if trend == "bullish":
        target, stop = price + TARGET_ATR * atr, price - STOP_ATR * atr
    elif trend == "bearish":
        target, stop = price - TARGET_ATR * atr, price + STOP_ATR * atr
    else:
        target = stop = None

    yr = o.tail(252)
    why, risk = [], []
    if ok(last["SMA200"]):
        (why if price > last["SMA200"] else risk).append(
            "भाव 200 दिवसांच्या सरासरीच्या " + ("वर — मोठा कल वरचा" if price > last["SMA200"] else "खाली — मोठा कल खालचा"))
    if ok(last["SMA50"]):
        (why if price > last["SMA50"] else risk).append(
            "भाव 50 दिवसांच्या सरासरीच्या " + ("वर" if price > last["SMA50"] else "खाली"))
    r = last["RSI"]
    if ok(r):
        if r > 72:
            risk.append(f"RSI {r:.0f} — खूप खरेदी झाली आहे, भाव थोडा खाली येऊ शकतो")
        elif r >= 55:
            why.append(f"RSI {r:.0f} — खरेदीची ताकद चांगली")
        elif r <= 30:
            risk.append(f"RSI {r:.0f} — खूप विक्री झाली आहे, उसळी येऊ शकते")
        elif r <= 45:
            risk.append(f"RSI {r:.0f} — विक्रीचा दबाव")
        else:
            why.append(f"RSI {r:.0f} — तटस्थ")
    (why if last["MACD"] > last["MACDs"] else risk).append(
        "MACD " + ("सिग्नल लाइनच्या वर — गती वाढतेय" if last["MACD"] > last["MACDs"] else "सिग्नल लाइनच्या खाली — गती कमी होतेय"))
    if ok(last["HI20"]) and price > last["HI20"]:
        why.append("मागच्या 20 दिवसांचा उच्चांक तोडला (breakout)")
    if ok(last["LO20"]) and price < last["LO20"]:
        risk.append("मागच्या 20 दिवसांचा नीचांक तोडला (breakdown)")
    if ok(last["VOL20"]) and last["VOL20"] > 0 and last["Volume"] > 1.5 * last["VOL20"]:
        why.append("आज व्हॉल्यूम सरासरीपेक्षा खूप जास्त — मोठी हालचाल")

    return {
        "o": o, "score": score, "trend": trend, "tech": tech, "price": price,
        "chg": (price / prev - 1) * 100 if prev else None, "atr": atr,
        "target": target, "stop": stop, "rsi": float(r) if ok(r) else None,
        "support": float(last["LO20"]) if ok(last["LO20"]) else None,
        "resist": float(last["HI20"]) if ok(last["HI20"]) else None,
        "hi52": float(yr["High"].max()), "lo52": float(yr["Low"].min()),
        "date": o.index[-1], "why": why, "risk": risk, "sc": sc,
    }


def backtest(a):
    """याच नियमांनी मागच्या काळात दिलेले संकेत: टार्गेट आधी की स्टॉप-लॉस आधी?"""
    o, sc = a["o"], a["sc"].values
    c, h, l, atr = o["Close"].values, o["High"].values, o["Low"].values, o["ATR"].values
    sig = np.where(sc >= SIGNAL_SCORE, 1, np.where(sc <= -SIGNAL_SCORE, -1, 0))
    hits = stops = expired = 0
    i = 200
    while i < len(o) - 1:
        if sig[i] != 0 and sig[i] != sig[i - 1]:
            d = sig[i]
            tgt = c[i] + d * TARGET_ATR * atr[i]
            stp = c[i] - d * STOP_ATR * atr[i]
            res, j = "exp", i + 1
            end = min(len(o), i + 1 + HOLD_DAYS)
            while j < end:
                if (d == 1 and l[j] <= stp) or (d == -1 and h[j] >= stp):
                    res = "stop"; break          # एकाच दिवशी दोन्ही लागले तर स्टॉप धरतो
                if (d == 1 and h[j] >= tgt) or (d == -1 and l[j] <= tgt):
                    res = "hit"; break
                j += 1
            if res == "exp" and end == len(o):
                break                            # अजून चालू असलेला संकेत मोजत नाही
            hits += res == "hit"; stops += res == "stop"; expired += res == "exp"
            i = j + 1
        else:
            i += 1
    return hits, stops, expired


# ------------------------------------------------------------
# फंडामेंटल रेटिंग
# ------------------------------------------------------------
def fund_rating(f):
    pts, good, bad, n = 0, [], [], 0
    fin = "Financial" in (f.get("sector") or "")

    def add(cond_good, cond_bad, gtxt, btxt):
        nonlocal pts, n
        n += 1
        if cond_good:
            pts += 1; good.append(gtxt)
        elif cond_bad:
            pts -= 1; bad.append(btxt)

    if ok(f["roe"]):
        add(f["roe"] >= 15, f["roe"] < 8, f"ROE {f['roe']:.0f}% — भांडवलावर चांगला नफा",
            f"ROE {f['roe']:.0f}% — भांडवलावर कमी नफा")
    if ok(f["de"]) and not fin:
        add(f["de"] < 0.5, f["de"] > 1.5, "कर्ज कमी आहे", f"कर्ज जास्त आहे (D/E {f['de']:.1f})")
    if ok(f["np_cagr"]):
        add(f["np_cagr"] >= 10, f["np_cagr"] < 0, f"नफा दरवर्षी {f['np_cagr']:.0f}% वाढला",
            "नफा कमी होत गेला")
    if ok(f["rev_cagr"]):
        add(f["rev_cagr"] >= 10, f["rev_cagr"] < 0, f"विक्री दरवर्षी {f['rev_cagr']:.0f}% वाढली",
            "विक्री कमी होत गेली")
    if ok(f["margin"]):
        add(f["margin"] >= 10, f["margin"] < 0, f"नफ्याचं मार्जिन चांगलं ({f['margin']:.0f}%)",
            "कंपनी तोट्यात आहे")
    if ok(f["pe"]):
        add(0 < f["pe"] <= 25, f["pe"] > 60, f"P/E {f['pe']:.0f} — भाव वाजवी",
            f"P/E {f['pe']:.0f} — शेअर खूप महाग")
    if n < 3:
        return None, good, bad
    rating = "strong" if pts >= 3 else "weak" if pts <= -2 else "average"
    return rating, good, bad


# ------------------------------------------------------------
# UI घटक
# ------------------------------------------------------------
TR = {"bullish": ("तेजी — वर जाऊ शकतो", "bull"), "bearish": ("मंदी — खाली जाऊ शकतो", "bear"),
      "neutral": ("तटस्थ — थांबा", "neut")}
RT = {"strong": ("मजबूत", 3, "#0a7a3f"), "average": ("सरासरी", 2, "#ff4f00"), "weak": ("कमकुवत", 1, "#c4122f")}


def meter(label, r):
    x = RT.get(r)
    segs = "".join(f'<i style="{"background:" + x[2] if x and k <= x[1] else ""}"></i>' for k in (1, 2, 3))
    word = x[0] if x else "माहिती अपुरी"
    color = x[2] if x else "inherit"
    return f'<div class="meter"><span>{label}</span><b style="color:{color}">{word}</b><div class="seg">{segs}</div></div>'


def chart(a):
    o = a["o"].tail(130)
    fig = go.Figure()
    fig.add_trace(go.Candlestick(x=o.index, open=o["Open"], high=o["High"], low=o["Low"], close=o["Close"],
                                 name="भाव", increasing_line_color="#0a7a3f", decreasing_line_color="#c4122f"))
    for col, colr in (("EMA20", "#ff4f00"), ("SMA50", "#3b82f6"), ("SMA200", "#8b5cf6")):
        fig.add_trace(go.Scatter(x=o.index, y=o[col], name=col, line=dict(width=1.5, color=colr)))
    if a["target"]:
        fig.add_hline(y=a["target"], line_dash="dot", line_color="#0a7a3f", annotation_text="टार्गेट")
        fig.add_hline(y=a["stop"], line_dash="dot", line_color="#c4122f", annotation_text="स्टॉप-लॉस")
    fig.update_layout(height=420, margin=dict(l=0, r=0, t=10, b=0), xaxis_rangeslider_visible=False,
                      legend=dict(orientation="h", y=1.08), dragmode=False)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def load_fail():
    st.error("Yahoo Finance कडून डेटा मिळाला नाही. नाव बरोबर आहे का तपासा (उदा. TCS, SBIN), "
             "किंवा एक-दोन मिनिटांनी पुन्हा प्रयत्न करा.")


# ------------------------------------------------------------
# पानं
# ------------------------------------------------------------
def page_check():
    choices = [f"{k} — {v}" for k, v in BIG50.items()]
    cur = st.session_state.get("sym", "RELIANCE")
    col1, col2 = st.columns([3, 2])
    with col1:
        idx = next((i for i, c in enumerate(choices) if c.split(" — ")[0] == cur), 0)
        pick = st.selectbox("मोठ्या कंपन्यांमधून निवडा", choices, index=idx)
    with col2:
        typed = st.text_input("किंवा NSE नाव लिहा", placeholder="उदा. IRCTC", key="typed")
    sym = typed.strip().upper() if typed.strip() else pick.split(" — ")[0]
    st.session_state.sym = sym
    ysym = to_yahoo(sym)

    with st.spinner("डेटा आणत आहे…"):
        try:
            df = get_hist(ysym)
            if df.empty and ysym.endswith(".NS"):
                ysym = ysym[:-3] + ".BO"
                df = get_hist(ysym)
        except Exception:
            df = pd.DataFrame()
    if df.empty or len(df) < 60:
        load_fail(); return

    a = analyse(df)
    try:
        f = get_fund(ysym)
    except Exception:
        f = {k: None for k in ("name", "mcap", "pe", "pb", "roe", "de", "margin", "insiders", "div",
                               "rev_cagr", "np_cagr", "years")}
        f["sector"] = f["industry"] = ""
    frate, fgood, fbad = fund_rating(f)

    title = f.get("name") or name_of(ysym)
    st.subheader(title)
    st.caption(f"{ysym} · {a['date']:%d/%m/%Y} चा बंद भाव · {f.get('sector') or ''}")

    m1, m2 = st.columns(2)
    m1.metric("भाव", inr(a["price"]), None if a["chg"] is None else f"{a['chg']:.2f}%")
    m2.metric("स्कोअर (−7 ते +7)", f"{a['score']:+d}")

    t, cls = TR[a["trend"]]
    st.markdown(f'<span class="pill {cls}">{t}</span>', unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    c1.markdown(meter("फंडामेंटल (कंपनी)", frate), unsafe_allow_html=True)
    c2.markdown(meter("टेक्निकल (चार्ट)", a["tech"]), unsafe_allow_html=True)

    fr = RT.get(frate, ("?",))[0]
    tr_ = RT[a["tech"]][0]
    if frate:
        if frate == "strong" and a["tech"] == "strong":
            msg = "कंपनी आणि चार्ट दोन्ही मजबूत — सगळ्यात चांगली स्थिती."
        elif frate == "strong":
            msg = f"कंपनी मजबूत आहे, पण चार्ट {tr_} — योग्य वेळेची वाट पाहा."
        elif a["tech"] == "strong":
            msg = f"चार्ट मजबूत आहे, पण कंपनी {fr} — फक्त short-term साठी, जपून."
        elif frate == "weak" and a["tech"] == "weak":
            msg = "कंपनी आणि चार्ट दोन्ही कमकुवत — लांब राहिलेलं बरं."
        else:
            msg = f"कंपनी {fr}, चार्ट {tr_} — अजून स्पष्ट संकेत नाही."
        st.markdown(f"**{msg}**")

    if a["target"]:
        l1, l2, l3 = st.columns(3)
        l1.metric("खरेदी भाव" if a["trend"] == "bullish" else "विक्री भाव", inr(a["price"]))
        l2.metric("टार्गेट", inr(a["target"]))
        l3.metric("स्टॉप-लॉस", inr(a["stop"]))
        st.caption(f"साधारण {HOLD_DAYS} ट्रेडिंग दिवसांसाठी. टार्गेट/स्टॉप ATR ({inr(a['atr'])}) वरून काढलं आहे.")
    else:
        st.info("आत्ता स्पष्ट संकेत नाही, त्यामुळे टार्गेट/स्टॉप-लॉस दिलेलं नाही.")

    chart(a)

    s1, s2, s3, s4 = st.columns(4)
    s1.metric("सपोर्ट (20 दिवस)", inr(a["support"], 0))
    s2.metric("रेझिस्टन्स", inr(a["resist"], 0))
    s3.metric("52 आठवडे नीचांक", inr(a["lo52"], 0))
    s4.metric("52 आठवडे उच्चांक", inr(a["hi52"], 0))

    w1, w2 = st.columns(2)
    with w1:
        st.markdown("**चांगल्या गोष्टी**")
        for x in a["why"] or ["—"]:
            st.markdown(f"- {x}")
    with w2:
        st.markdown("**धोके**")
        for x in a["risk"] or ["—"]:
            st.markdown(f"- {x}")

    st.markdown("#### कंपनीचे आकडे")
    yrs = f.get("years") or 3
    rows = [
        ("मार्केट कॅप", "—" if not ok(f.get("mcap")) else inr(f["mcap"], 0) + " कोटी"),
        ("P/E", "—" if not ok(f.get("pe")) else f"{f['pe']:.1f}"),
        ("P/B", "—" if not ok(f.get("pb")) else f"{f['pb']:.1f}"),
        ("ROE", pct(f.get("roe"))),
        ("कर्ज / इक्विटी", "—" if not ok(f.get("de")) else f"{f['de']:.2f}"),
        ("नफा मार्जिन", pct(f.get("margin"))),
        (f"विक्री वाढ ({yrs} वर्षं, दरवर्षी)", pct(f.get("rev_cagr"))),
        (f"नफा वाढ ({yrs} वर्षं, दरवर्षी)", pct(f.get("np_cagr"))),
        ("प्रमोटर/इनसायडर हिस्सा", pct(f.get("insiders"))),
    ]
    g = st.columns(3)
    for i, (k, v) in enumerate(rows):
        g[i % 3].metric(k, v)
    for x in fgood:
        st.markdown(f"- ✅ {x}")
    for x in fbad:
        st.markdown(f"- ⚠️ {x}")
    if "Financial" in (f.get("sector") or ""):
        st.caption("बँक/फायनान्स कंपन्यांसाठी कर्ज/इक्विटी हा आकडा गृहीत धरलेला नाही.")
    if frate is None:
        st.caption("Yahoo कडे पुरेसे आकडे नाहीत, म्हणून फंडामेंटल रेटिंग दिलेलं नाही.")

    st.markdown("#### हे नियम पूर्वी किती बरोबर ठरले?")
    hits, stops, exp = backtest(a)
    done = hits + stops
    if done + exp == 0:
        st.write("मागच्या काळात या शेअरवर या नियमांनी एकही संकेत दिला नाही.")
    else:
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("एकूण संकेत", done + exp)
        b2.metric("टार्गेट लागलं", hits)
        b3.metric("स्टॉप-लॉस लागला", stops)
        b4.metric("अचूकता", "—" if done == 0 else f"{hits / done * 100:.0f}%")
        st.caption(f"मागच्या साधारण 2 वर्षांत याच नियमांनी दिलेले संकेत. {exp} संकेतांमध्ये "
                   f"{HOLD_DAYS} दिवसांत दोन्हीपैकी काहीच लागलं नाही. मागचा निकाल पुढे तसाच येईल याची खात्री नाही.")

    wl = st.session_state.wl
    base = ysym.replace(".NS", "")
    if base not in wl and st.button("⭐ वॉचलिस्टमध्ये जोडा"):
        wl.append(base); save_wl(); st.rerun()


def scan_rows(syms):
    data = get_many(tuple(to_yahoo(s) for s in syms))
    rows = []
    for s in syms:
        df = data.get(to_yahoo(s))
        if df is None:
            continue
        a = analyse(df)
        rows.append({"sym": s, "name": name_of(s), "price": a["price"], "chg": a["chg"], "score": a["score"],
                     "trend": a["trend"], "rsi": a["rsi"], "target": a["target"], "stop": a["stop"]})
    return rows


def open_stock(s):
    st.session_state.sym = s
    st.session_state.typed = "" if s in BIG50 else s
    st.session_state.page = "🔍 स्टॉक तपासा"


def row_card(r, key):
    t, cls = TR[r["trend"]]
    chg = "" if r["chg"] is None else f" ({r['chg']:+.2f}%)"
    with st.container(border=True):
        a, b = st.columns([3, 1])
        a.markdown(f"**{html.escape(r['name'])}** · {html.escape(r['sym'])}  \n"
                   f"{inr(r['price'])}{chg} · स्कोअर {r['score']:+d} · RSI {r['rsi']:.0f}"
                   if r["rsi"] is not None else f"**{html.escape(r['name'])}** · {inr(r['price'])}")
        if r["target"]:
            a.caption(f"टार्गेट {inr(r['target'], 0)} · स्टॉप-लॉस {inr(r['stop'], 0)}")
        a.markdown(f'<span class="pill {cls}" style="font-size:.8rem">{t}</span>', unsafe_allow_html=True)
        b.button("तपासा", key=key, on_click=open_stock, args=(r["sym"],), width="stretch")


def page_ideas():
    st.write("मोठ्या 50 कंपन्यांपैकी आज कोणते शेअर्स वर किंवा खाली जाण्याचे संकेत देतात.")
    with st.spinner("50 शेअर्स स्कॅन करत आहे… (पहिल्यांदा 20–40 सेकंद)"):
        try:
            rows = scan_rows(list(BIG50))
        except Exception:
            rows = []
    if not rows:
        load_fail(); return
    up = sorted([r for r in rows if r["trend"] == "bullish"], key=lambda r: -r["score"])
    dn = sorted([r for r in rows if r["trend"] == "bearish"], key=lambda r: r["score"])
    mood = sum(r["score"] for r in rows) / len(rows)
    st.markdown(f"**बाजाराचा मूड:** {'तेजीचा' if mood > 1 else 'मंदीचा' if mood < -1 else 'मिश्र'} "
                f"(सरासरी स्कोअर {mood:+.1f}) · {len(up)} तेजी, {len(dn)} मंदी, "
                f"{len(rows) - len(up) - len(dn)} तटस्थ")
    st.markdown("### 🟢 वर जाऊ शकणारे")
    if not up:
        st.write("आज एकही मजबूत तेजीचा संकेत नाही.")
    for r in up[:8]:
        row_card(r, "u" + r["sym"])
    st.markdown("### 🔴 खाली जाऊ शकणारे")
    if not dn:
        st.write("आज एकही मजबूत मंदीचा संकेत नाही.")
    for r in dn[:8]:
        row_card(r, "d" + r["sym"])
    st.caption("हे फक्त टेक्निकल संकेत आहेत. कंपनीची ताकद पाहण्यासाठी 'तपासा' दाबा.")



@st.cache_data(ttl=300, show_spinner=False)
def get_index_intraday(ysym):
    return opt.get_intraday(ysym)


def page_options():
    st.write("NIFTY, BANKNIFTY आणि SENSEX साठी 15 मिनिटांच्या कॅंडल्सवर CE / PE संकेत — "
             "जुन्या Telegram बॉटचेच नियम (RSI + EMA 9/21 + MACD + Supertrend).")
    if st.button("🔄 पुन्हा तपासा"):
        get_index_intraday.clear()
    for name, cfg in opt.INDICES.items():
        try:
            df = get_index_intraday(cfg["yf"])
        except Exception:
            df = pd.DataFrame()
        with st.container(border=True):
            if df.empty or len(df) < 40:
                st.markdown(f"**{name}**")
                st.warning("डेटा मिळाला नाही. थोड्या वेळाने पुन्हा प्रयत्न करा.")
                continue
            a = opt.analyse_index(name, df)
            c1, c2 = st.columns([3, 2])
            c1.markdown(f"### {name}")
            c1.caption(f"शेवटची कॅंडल: {a['time']:%d/%m %I:%M %p}")
            c2.metric("भाव", inr(a["price"]), None if a["chg"] is None else f"{a['chg']:.2f}%")
            if a["signal"]:
                cls = "bull" if a["signal"] == "CE" else "bear"
                st.markdown(f'<span class="pill {cls}">BUY {a["signal"]} — {a["strike"]} {a["signal"]}</span> '
                            f'&nbsp; Confidence {a["conf"]}%', unsafe_allow_html=True)
                st.progress(a["conf"] / 100)
                st.markdown("💡 " + " + ".join(a["reasons"]))
                p = opt.PREMIUM_RULES
                st.caption(f"Premium (LTP) वर: T1 ×{p['T1']:.2f} · T2 ×{p['T2']:.2f} · "
                           f"T3 ×{p['T3']:.2f} · SL ×{p['SL']:.2f}. LTP तुमच्या ब्रोकर ॲपमध्ये पाहा.")
            else:
                st.markdown('<span class="pill neut">आत्ता संकेत नाही</span>', unsafe_allow_html=True)
                st.caption(f"CE साठी RSI {opt.CE_RSI} पेक्षा कमी, PE साठी {opt.PE_RSI} पेक्षा जास्त हवा, "
                           "आणि किमान एक पुष्टी.")
            i1, i2, i3, i4 = st.columns(4)
            i1.metric("RSI", "—" if a["rsi"] is None else f"{a['rsi']:.0f}")
            i2.metric("EMA 9/21", "वर" if a["ema_up"] else "खाली")
            i3.metric("MACD", "वर" if a["macd_up"] else "खाली")
            i4.metric("Supertrend", "हिरवा" if a["st"] == 1 else "लाल" if a["st"] == -1 else "—")
            o = a["o"].tail(52)
            fig = go.Figure()
            fig.add_trace(go.Candlestick(x=o.index, open=o["Open"], high=o["High"], low=o["Low"],
                                         close=o["Close"], name=name,
                                         increasing_line_color="#0a7a3f", decreasing_line_color="#c4122f"))
            fig.add_trace(go.Scatter(x=o.index, y=o["EMA9"], name="EMA9", line=dict(width=1.3, color="#ff4f00")))
            fig.add_trace(go.Scatter(x=o.index, y=o["EMA21"], name="EMA21", line=dict(width=1.3, color="#3b82f6")))
            fig.update_layout(height=260, margin=dict(l=0, r=0, t=6, b=0), xaxis_rangeslider_visible=False,
                              showlegend=False, dragmode=False,
                              xaxis=dict(rangebreaks=[dict(bounds=["sat", "mon"]),
                                                      dict(bounds=[15.5, 9.25], pattern="hour")]))
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="ch" + name)
    st.caption("Yahoo चा डेटा साधारण 15 मिनिटं उशिराचा असतो. शेवटची कॅंडल अजून चालू असू शकते, "
               "त्यामुळे संकेत बदलू शकतो. ऑप्शन्समध्ये पैसे लवकर बुडू शकतात — नेहमी स्टॉप-लॉस ठेवा.")


def save_wl():
    st.query_params["w"] = ",".join(st.session_state.wl)


def page_watch():
    wl = st.session_state.wl
    st.write("तुमचे आवडते शेअर्स. ही यादी पानाच्या लिंकमध्ये जतन होते — "
             "लिंक bookmark करा किंवा Home Screen वर जोडा, म्हणजे यादी तशीच राहील.")
    with st.form("add", clear_on_submit=True):
        c1, c2 = st.columns([3, 1])
        new = c1.text_input("स्टॉक जोडा", placeholder="उदा. TATAPOWER", label_visibility="collapsed")
        if c2.form_submit_button("जोडा", width="stretch") and new.strip():
            s = new.strip().upper().replace(".NS", "")
            if s not in wl:
                wl.append(s); save_wl(); st.rerun()
    if not wl:
        st.info("यादी रिकामी आहे."); return
    with st.spinner("भाव आणत आहे…"):
        try:
            rows = {r["sym"]: r for r in scan_rows(wl)}
        except Exception:
            rows = {}
    for s in list(wl):
        r = rows.get(s)
        if r:
            row_card(r, "w" + s)
        else:
            st.warning(f"{s}: डेटा मिळाला नाही (नाव बरोबर आहे का?)")
        if st.button(f"✕ {s} काढा", key="rm" + s):
            wl.remove(s); save_wl(); st.rerun()


# ------------------------------------------------------------
# मुख्य
# ------------------------------------------------------------
if "wl" not in st.session_state:
    q = st.query_params.get("w")
    st.session_state.wl = [x for x in q.split(",") if x] if q else list(DEFAULT_WATCH)

st.markdown("# बाजार <b>नजर</b>", unsafe_allow_html=True)
st.caption("कोणता शेअर वर जाऊ शकतो, कोणता खाली — आणि कंपनी व चार्ट किती मजबूत आहे.")

PAGES = ["🔍 स्टॉक तपासा", "💡 आजच्या कल्पना", "📊 ऑप्शन्स CE/PE", "⭐ वॉचलिस्ट"]
page = st.radio("पान", PAGES, horizontal=True, label_visibility="collapsed", key="page")

if page == PAGES[0]:
    page_check()
elif page == PAGES[1]:
    page_ideas()
elif page == PAGES[2]:
    page_options()
else:
    page_watch()

st.divider()
st.caption("⚠️ हे संकेत ठरवलेल्या technical आणि fundamental नियमांवरून आपोआप काढले जातात. हा SEBI-registered "
           "सल्ला नाही; कोणताही शेअर नक्की वर किंवा खाली जाईल याची खात्री नाही. डेटा Yahoo Finance चा आहे "
           "आणि 15 मिनिटं किंवा जास्त उशिराचा असू शकतो. नेहमी स्टॉप-लॉस ठेवा आणि भाव ब्रोकर ॲपमध्ये तपासा.")
