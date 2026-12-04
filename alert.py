import json
import math
import os

import requests
import yfinance as yf

TICKERS = ["AAPL", "MRVL", "UTI", "BE", "ANT"]
STEP = 3.0
STATE_FILE = "state.json"

TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]


def send(text):
    requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                  data={"chat_id": CHAT_ID, "text": text}, timeout=15)


def get_price(ticker):
    try:
        p = yf.Ticker(ticker).fast_info["last_price"]
        return None if p is None or math.isnan(p) else float(p)
    except Exception:
        return None


def main():
    state = {}
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)

    messages = []
    for t in TICKERS:
        p = get_price(t)
        if p is None:
            continue

        if t not in state:
            state[t] = {"base": p, "level": 0}
            messages.append(f"✅ {t}: точка отсчёта {p:.2f}$ "
                            f"(жду {p - STEP:.2f}$ / {p + STEP:.2f}$)")
            continue

        base, old = state[t]["base"], state[t]["level"]
        diff = p - base
        level = int(diff / STEP)
        if level != old:
            arrow = "🟢" if level > old else "🔴"
            note = (f"вернулась в коридор ±{STEP:.0f}$" if level == 0
                    else f"пробит уровень {base + level * STEP:.2f}$")
            messages.append(f"{arrow} {t} {p:.2f}$ — {note}. "
                            f"От {base:.2f}$: {diff:+.2f}$ ({diff / base * 100:+.2f}%)")
            state[t]["level"] = level

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

    if messages:
        send("\n\n".join(messages))


if __name__ == "__main__":
    main()
