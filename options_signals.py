# ऑप्शन्स संकेत (CE / PE) — NIFTY, BANKNIFTY, SENSEX
# जुन्या Telegram बॉटचेच नियम: 15 मिनिटांच्या कॅंडल्स, RSI + EMA 9/21 + MACD + Supertrend (7, 3).
#
# दोन प्रकारे वापरला जातो:
#   1) streamlit_app.py हे फंक्शन्स वापरून अ‍ॅपमध्ये संकेत दाखवतं.
#   2) GitHub Actions हा फाइल थेट चालवतं (python options_signals.py) आणि नवीन संकेत Telegram वर पाठवतं.
#      Telegram token आणि chat id कोडमध्ये लिहू नका — ते GitHub च्या Secrets मध्ये ठेवा.

import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

IST = timezone(timedelta(hours=5, minutes=30))

INDICES = {
    "NIFTY":     {"yf": "^NSEI",    "step": 50},
    "BANKNIFTY": {"yf": "^NSEBANK", "step": 100},
    "SENSEX":    {"yf": "^BSESN",   "step": 100},
}

CE_RSI = 45          # RSI यापेक्षा कमी → CE बाजू तपासतो
PE_RSI = 60          # RSI यापेक्षा जास्त → PE बाजू तपासतो
MIN_CONF = 50        # किमान confidence %
PREMIUM_RULES = {"T1": 1.20, "T2": 1.40, "T3": 1.70, "SL": 0.75}


# ------------------------------------------------------------
# डेटा
# ------------------------------------------------------------
def get_intraday(ysym, period="5d", interval="15m", tries=3):
    import time
    import yfinance as yf
    df = None
    for k in range(tries):
        try:
            df = yf.Ticker(ysym).history(period=period, interval=interval, auto_adjust=True)
            if df is not None and not df.empty:
                break
        except Exception as e:
            print(ysym, "प्रयत्न", k + 1, "अयशस्वी:", e)
        time.sleep(15)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
    idx = pd.to_datetime(df.index)
    df.index = idx.tz_convert(IST) if idx.tz is not None else idx.tz_localize("UTC").tz_convert(IST)
    return df


# ------------------------------------------------------------
# इंडिकेटर्स
# ------------------------------------------------------------
def _rma(s, n):
    return s.ewm(alpha=1 / n, adjust=False).mean()


def supertrend_dir(df, period=7, mult=3.0):
    h, l, c = df["High"].values, df["Low"].values, df["Close"].values
    prev_c = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.vstack([h - l, np.abs(h - prev_c), np.abs(l - prev_c)]), axis=0)
    atr = _rma(pd.Series(tr, index=df.index), period).values
    hl2 = (h + l) / 2
    ub, lb = hl2 + mult * atr, hl2 - mult * atr
    d = np.ones(len(c), dtype=int)
    for i in range(1, len(c)):
        if c[i] > ub[i - 1]:
            d[i] = 1
        elif c[i] < lb[i - 1]:
            d[i] = -1
        else:
            d[i] = d[i - 1]
            if d[i] == 1 and lb[i] < lb[i - 1]:
                lb[i] = lb[i - 1]
            if d[i] == -1 and ub[i] > ub[i - 1]:
                ub[i] = ub[i - 1]
    d[:period] = 0
    return pd.Series(d, index=df.index)


def add_indicators(df):
    o = df.copy()
    c = o["Close"]
    d = c.diff()
    up, dn = _rma(d.clip(lower=0), 14), _rma(-d.clip(upper=0), 14)
    o["RSI"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    o["EMA9"] = c.ewm(span=9, adjust=False).mean()
    o["EMA21"] = c.ewm(span=21, adjust=False).mean()
    o["MACD"] = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    o["MACDs"] = o["MACD"].ewm(span=9, adjust=False).mean()
    o["ST"] = supertrend_dir(o)
    return o


# ------------------------------------------------------------
# नियम (जुन्या बॉटसारखेच)
# ------------------------------------------------------------
def signal_at(o, i=-1):
    r = o.iloc[i]
    rsi = float(r["RSI"]) if pd.notna(r["RSI"]) else 50.0
    sig, reasons, conf = None, [], 0
    if rsi < CE_RSI:
        reasons.append(f"RSI कमी ({rsi:.0f})"); conf += 25
        if r["EMA9"] > r["EMA21"]:
            reasons.append("EMA 9 > 21"); conf += 25
        if r["MACD"] > r["MACDs"]:
            reasons.append("MACD वर"); conf += 25
        if r["ST"] == 1:
            reasons.append("Supertrend हिरवा"); conf += 25
        if conf >= MIN_CONF:
            sig = "CE"
    elif rsi > PE_RSI:
        reasons.append(f"RSI जास्त ({rsi:.0f})"); conf += 25
        if r["EMA9"] < r["EMA21"]:
            reasons.append("EMA 9 < 21"); conf += 25
        if r["MACD"] < r["MACDs"]:
            reasons.append("MACD खाली"); conf += 25
        if r["ST"] == -1:
            reasons.append("Supertrend लाल"); conf += 25
        if conf >= MIN_CONF:
            sig = "PE"
    return sig, reasons, conf


def strike_for(price, sig, step):
    atm = round(price / step) * step
    return int(atm + step) if sig == "CE" else int(atm - step)


def analyse_index(name, df):
    o = add_indicators(df)
    last = o.iloc[-1]
    sig, reasons, conf = signal_at(o, -1)
    price = float(last["Close"])
    return {
        "name": name, "o": o, "price": price, "time": o.index[-1],
        "chg": (price / float(o["Close"].iloc[-2]) - 1) * 100 if len(o) > 1 else None,
        "rsi": float(last["RSI"]) if pd.notna(last["RSI"]) else None,
        "ema_up": bool(last["EMA9"] > last["EMA21"]),
        "macd_up": bool(last["MACD"] > last["MACDs"]),
        "st": int(last["ST"]),
        "signal": sig, "reasons": reasons, "conf": conf,
        "strike": strike_for(price, sig, INDICES[name]["step"]) if sig else None,
    }


# ------------------------------------------------------------
# Telegram (GitHub Actions मधून)
# ------------------------------------------------------------
def send_telegram(text):
    import requests
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("CHAT_ID")
    if not token or not chat:
        print("TELEGRAM_TOKEN / CHAT_ID सेट नाहीत — संदेश पाठवला नाही:\n" + text)
        return False
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": text, "parse_mode": "HTML"}, timeout=15)
    print("Telegram:", r.status_code)
    return r.ok


def alert_text(a, sig, reasons, conf, price, when):
    emoji = "🟢" if sig == "CE" else "🔴"
    strike = strike_for(price, sig, INDICES[a]["step"])
    app = os.environ.get("APP_URL", "")
    p = PREMIUM_RULES
    return (
        f"🚨 <b>OPTIONS SIGNAL</b>\n🕐 {when:%d %b %Y %I:%M %p}\n\n"
        f"{emoji} <b>BUY {sig} — {a}</b>\n━━━━━━━━━━━━━━━━━━\n"
        f"💰 Spot : ₹{price:,.2f}\n🎯 Strike : <b>{strike} {sig}</b>\n"
        f"📈 Confidence : {conf}%\n💡 {' + '.join(reasons)}\n\n"
        f"📌 Premium (LTP) वर:\n"
        f"🎯 T1 ×{p['T1']:.2f} · T2 ×{p['T2']:.2f} · T3 ×{p['T3']:.2f}\n🛑 SL ×{p['SL']:.2f}\n\n"
        + (f"📱 {app}\n" if app else "")
        + "⚠️ <i>हा सल्ला नाही. नेहमी स्टॉप-लॉस ठेवा.</i>"
    )


def run_alerts():
    """पूर्ण झालेल्या शेवटच्या 15-मिनिट कॅंडलवर नवीन संकेत आला तरच संदेश पाठवतो."""
    now = datetime.now(IST)
    if now.weekday() >= 5:
        print("शनिवार/रविवार — काही करत नाही."); return
    sent, failed = 0, []
    for name, cfg in INDICES.items():
        try:
            df = get_intraday(cfg["yf"])
        except Exception as e:
            print(name, "डेटा मिळाला नाही:", e); failed.append(name); continue
        if df.empty:
            print(name, "डेटा मिळाला नाही"); failed.append(name); continue
        if len(df) < 40:
            print(name, "पुरेसा डेटा नाही"); continue
        if df.index[-1].date() != now.date():
            print(name, "आजची कॅंडल नाही (सुट्टी?)"); continue
        o = add_indicators(df)
        # आत्ताची कॅंडल अजून चालू असते, म्हणून त्याआधीची पूर्ण झालेली कॅंडल पाहतो
        sig, reasons, conf = signal_at(o, -2)
        prev, _, _ = signal_at(o, -3)
        print(f"{name}: {sig or '-'} ({conf}%), मागील: {prev or '-'}")
        if sig and sig != prev:
            price = float(o["Close"].iloc[-2])
            if send_telegram(alert_text(name, sig, reasons, conf, price, o.index[-2])):
                sent += 1
    print("पाठवलेले संकेत:", sent)
    # सकाळच्या पहिल्या स्कॅनमध्ये डेटाच मिळाला नाही तर एकदा कळवतो (दिवसभर spam नको)
    if failed and now.hour == 9:
        send_telegram("⚠️ बाजार नजर: " + ", ".join(failed) + " चा डेटा Yahoo कडून मिळाला नाही. पुढच्या स्कॅनमध्ये पुन्हा प्रयत्न होईल.")


if __name__ == "__main__":
    if os.environ.get("TEST_TELEGRAM") == "1":
        send_telegram("✅ बाजार नजर: Telegram जोडणी चालू आहे.")
    else:
        run_alerts()
