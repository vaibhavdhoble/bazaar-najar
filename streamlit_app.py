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
from stock_logic import *  # noqa: F401,F403  (BIG50, analyse, fund_rating, inr ...)
from stock_logic import fetch_fund, fetch_hist, fetch_many

get_hist = st.cache_data(ttl=900, show_spinner=False)(fetch_hist)
get_fund = st.cache_data(ttl=6 * 3600, show_spinner=False)(fetch_fund)
get_many = st.cache_data(ttl=1800, show_spinner=False)(fetch_many)

st.set_page_config(page_title="बाजार नजर", page_icon="📈", layout="centered")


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
