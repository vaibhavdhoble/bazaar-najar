# बाजार नजर — शेअर विश्लेषणाचे नियम (अ‍ॅप आणि Telegram alerts दोन्ही हेच वापरतात)
# हा आर्थिक सल्ला नाही. संकेत फक्त ठरवलेल्या नियमांवर आधारित आहेत.

import math

import numpy as np
import pandas as pd
import yfinance as yf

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
def fetch_hist(ysym, period="3y"):
    df = yf.Ticker(ysym).history(period=period, interval="1d", auto_adjust=False)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


def fetch_fund(ysym):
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


def fetch_many(ysyms):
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


