# रोज संध्याकाळी शेअर्सचे Telegram alerts
# मोठ्या 50 कंपन्या स्कॅन करतो आणि आजच नवीन तेजी/मंदी संकेत आलेले शेअर्स पाठवतो.
# GitHub Actions हा फाइल चालवतं: python stock_alerts.py
# Telegram token आणि chat id GitHub च्या Secrets मध्ये ठेवा, कोडमध्ये नको.

import html
import os
import time
from datetime import datetime

from options_signals import IST, send_telegram
from stock_logic import (BIG50, SIGNAL_SCORE, analyse, fetch_fund, fetch_many, fund_rating, inr,
                         to_yahoo)

MAX_EACH = 8
RATING = {"strong": "मजबूत 💪", "average": "सरासरी", "weak": "कमकुवत ⚠️"}


def new_signals(data, today, force=False):
    ups, downs, scores = [], [], []
    for sym in BIG50:
        df = data.get(to_yahoo(sym))
        if df is None or len(df) < 60:
            continue
        if not force and df.index[-1].date() != today:
            continue                      # आजचा भाव नाही (सुट्टी किंवा डेटा उशिरा)
        a = analyse(df)
        scores.append(a["score"])
        now, before = int(a["sc"].iloc[-1]), int(a["sc"].iloc[-2])
        row = {"sym": sym, "name": BIG50[sym], "a": a}
        if now >= SIGNAL_SCORE > before:
            ups.append(row)
        elif now <= -SIGNAL_SCORE < before:
            downs.append(row)
    ups.sort(key=lambda r: -r["a"]["score"])
    downs.sort(key=lambda r: r["a"]["score"])
    return ups[:MAX_EACH], downs[:MAX_EACH], scores


def line(r):
    a = r["a"]
    try:
        frate, _, _ = fund_rating(fetch_fund(to_yahoo(r["sym"])))
    except Exception:
        frate = None
    return (f"<b>{html.escape(r['name'])}</b> ({html.escape(r['sym'])})\n"
            f"   भाव {inr(a['price'])} · टार्गेट {inr(a['target'], 0)} · SL {inr(a['stop'], 0)}\n"
            f"   कंपनी: {RATING.get(frate, 'माहिती अपुरी')} · स्कोअर {a['score']:+d}")


def build_message(ups, downs, scores, today):
    app = os.environ.get("APP_URL", "")
    mood = sum(scores) / len(scores) if scores else 0
    mood_txt = "तेजीचा 📈" if mood > 1 else "मंदीचा 📉" if mood < -1 else "मिश्र ↔️"
    parts = [f"📊 <b>बाजार नजर — {today:%d %b %Y}</b>",
             f"मोठ्या 50 कंपन्या · बाजाराचा मूड: {mood_txt}", ""]
    if not ups and not downs:
        parts.append("आज कोणत्याही शेअरवर नवीन संकेत नाही.")
    if ups:
        parts.append("🟢 <b>नवीन तेजी — वर जाऊ शकतात</b>")
        parts += [line(r) for r in ups] + [""]
    if downs:
        parts.append("🔴 <b>नवीन मंदी — खाली जाऊ शकतात</b>")
        parts += [line(r) for r in downs] + [""]
    if app:
        parts.append(f"📱 पूर्ण माहिती: {app}")
    parts.append("⚠️ <i>हा सल्ला नाही. ब्रोकर ॲपमध्ये भाव तपासा, स्टॉप-लॉस ठेवा.</i>")
    return "\n".join(parts)


def main():
    now = datetime.now(IST)
    # FORCE=1 (GitHub वर हाताने "Run workflow") → तारीख/वार न पाहता शेवटच्या उपलब्ध दिवसाचा रिपोर्ट
    # FORCE=0 (cron-job.org रोज संध्याकाळी) → फक्त आजचा डेटा असेल तरच
    force = os.environ.get("FORCE", "0") == "1"
    if now.weekday() >= 5 and not force:
        print("शनिवार/रविवार — काही करत नाही."); return
    data = {}
    for k in range(3):
        try:
            data = fetch_many(tuple(to_yahoo(s) for s in BIG50))
        except Exception as e:
            print("प्रयत्न", k + 1, "अयशस्वी:", e)
        if data:
            break
        time.sleep(30)
    if not data:
        print("Yahoo कडून डेटा मिळाला नाही.")
        send_telegram("⚠️ बाजार नजर: आज Yahoo कडून शेअर्सचा डेटा मिळाला नाही. उद्या पुन्हा प्रयत्न होईल.")
        return
    ups, downs, scores = new_signals(data, now.date(), force)
    if not scores:
        print("आजचा डेटा नाही — बहुधा सुट्टी."); return
    day = max(df.index[-1] for df in data.values())
    msg = build_message(ups, downs, scores, day)
    print(msg)
    send_telegram(msg)


if __name__ == "__main__":
    main()
