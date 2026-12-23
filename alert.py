import json
import math
import os
from datetime import datetime, timedelta, timezone

import requests
import yfinance as yf

# Тикер: шаг в долларах
STEPS = {
    "AAPL": 10.0,
    "NVDA": 3.0,
    "MRVL": 3.0,
    "UTI": 1.0,
    "ANT": 5.0,
    "BE": 5.0,
}
STATE_FILE = "state.json"

# Утренние новости: отправляются один раз в день, начиная с этого часа (Ташкент)
NEWS_HOUR = 9
TASHKENT = timezone(timedelta(hours=5))

TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]


def send(text):
    requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                  data={"chat_id": CHAT_ID, "text": text}, timeout=15)


def get_price(ticker):
    """Последняя цена с учётом пре- и постмаркета."""
    try:
        h = yf.Ticker(ticker).history(period="5d", interval="1m", prepost=True)
        closes = h["Close"].dropna()
        return float(closes.iloc[-1]) if not closes.empty else None
    except Exception:
        return None


def get_prev_close(ticker):
    """Цена закрытия предыдущего торгового дня (основная сессия)."""
    try:
        v = yf.Ticker(ticker).fast_info["previous_close"]
        return None if v is None or math.isnan(v) else float(v)
    except Exception:
        return None


def main():
    state = {}
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)

    messages = []
    for t, step in STEPS.items():
        p = get_price(t)
        if p is None:
            continue

        if t not in state:
            # новая точка отсчёта — цена закрытия предыдущего торгового дня
            base = get_prev_close(t) or p
            level = int((p - base) / step)
            state[t] = {"base": base, "level": level}
            # ближайшие уровни, при пересечении которых придёт сообщение
            if level > 0:
                lo, hi = base + level * step, base + (level + 1) * step
            elif level < 0:
                lo, hi = base + (level - 1) * step, base + level * step
            else:
                lo, hi = base - step, base + step
            messages.append(f"✅ {t}: точка отсчёта {base:.2f}$ (закрытие пред. дня), "
                            f"шаг {step:g}$. Сейчас {p:.2f}$ ({p - base:+.2f}$). "
                            f"Жду {lo:.2f}$ / {hi:.2f}$")
            continue

        base, old = state[t]["base"], state[t]["level"]
        diff = p - base
        level = int(diff / step)
        if level != old:
            arrow = "🟢" if level > old else "🔴"
            note = (f"вернулась в коридор ±{step:g}$" if level == 0
                    else f"пробит уровень {base + (level if abs(level) > abs(old) else old) * step:.2f}$")
            messages.append(f"{arrow} {t} {p:.2f}$ — {note}. "
                            f"От {base:.2f}$: {diff:+.2f}$ ({diff / base * 100:+.2f}%)")
            state[t]["level"] = level

    # Утренние новости — один раз в день после NEWS_HOUR по Ташкенту
    now = datetime.now(TASHKENT)
    today = now.strftime("%Y-%m-%d")
    if now.hour >= NEWS_HOUR and state.get("_news_sent") != today:
        try:
            import news
            news.main()
            state["_news_sent"] = today
        except Exception as e:
            print("Новости не отправлены:", e)

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

    if messages:
        send("\n\n".join(messages))


if __name__ == "__main__":
    main()
