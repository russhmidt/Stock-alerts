"""
Еженедельный скринер: качественные компании на просадке.
Вселенная: S&P 500 + Nasdaq-100. Результат -> Telegram.
Это фильтр-подсказка, а не рекомендация к покупке.
"""
import html
import os
import time
from io import StringIO

import pandas as pd
import requests
import yfinance as yf

# ===== ФИЛЬТРЫ =====
MIN_MARKET_CAP = 10e9      # капитализация от $10 млрд
MIN_REV_GROWTH = 0.10      # рост выручки от 10% г/г
MAX_DEBT_TO_EQUITY = 100   # долг/капитал до 100%
MAX_FORWARD_PE = 40        # форвардный P/E до 40
MIN_DRAWDOWN = 0.15        # ниже 52-недельного максимума минимум на 15%
TOP_N = 10                 # сколько компаний присылать
# ===================

TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]
UA = {"User-Agent": "Mozilla/5.0"}


def tickers_from_wiki(url, col):
    page = requests.get(url, headers=UA, timeout=30).text
    for t in pd.read_html(StringIO(page)):
        if col in t.columns:
            return [str(s).replace(".", "-") for s in t[col]]
    return []


def universe():
    sp = tickers_from_wiki("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "Symbol")
    nq = tickers_from_wiki("https://en.wikipedia.org/wiki/Nasdaq-100", "Ticker")
    return sorted(set(sp) | set(nq))


def check(t):
    i = yf.Ticker(t).info
    price, high = i.get("currentPrice"), i.get("fiftyTwoWeekHigh")
    cap, growth = i.get("marketCap"), i.get("revenueGrowth")
    margin, fcf = i.get("profitMargins"), i.get("freeCashflow")
    de, pe = i.get("debtToEquity"), i.get("forwardPE")
    if None in (price, high, cap, growth, margin, fcf) or not high:
        return None
    dd = 1 - price / high
    if (cap < MIN_MARKET_CAP or growth < MIN_REV_GROWTH or margin <= 0 or fcf <= 0
            or dd < MIN_DRAWDOWN):
        return None
    if de is not None and de > MAX_DEBT_TO_EQUITY:
        return None
    if pe is not None and (pe <= 0 or pe > MAX_FORWARD_PE):
        return None
    return {"t": t, "name": i.get("shortName", t), "price": price, "dd": dd,
            "growth": growth, "margin": margin, "pe": pe,
            "score": growth + dd}


def main():
    found = []
    for t in universe():
        try:
            r = check(t)
            if r:
                found.append(r)
        except Exception:
            pass
        time.sleep(0.2)

    found.sort(key=lambda r: r["score"], reverse=True)
    lines = ["🔎 <b>Скринер недели</b>: качество на просадке\n"
             f"Найдено: {len(found)}, топ-{min(TOP_N, len(found))}:"]
    for r in found[:TOP_N]:
        pe = f"{r['pe']:.0f}" if r["pe"] else "—"
        lines.append(
            f"<b>{r['t']}</b> · {html.escape(r['name'])}\n"
            f"${r['price']:.2f} · от максимума −{r['dd']*100:.0f}% · "
            f"выручка +{r['growth']*100:.0f}% · маржа {r['margin']*100:.0f}% · P/E {pe}")
    if not found:
        lines.append("На этой неделе под фильтры ничего не попало.")
    lines.append("\n⚠️ Это не рекомендация. Проверьте каждую компанию в Musaffa/Zoya "
                 "и разберитесь, почему акция упала.")

    requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                  data={"chat_id": CHAT_ID, "text": "\n\n".join(lines),
                        "parse_mode": "HTML", "disable_web_page_preview": "true"},
                  timeout=15)


if __name__ == "__main__":
    main()
