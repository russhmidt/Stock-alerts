import html
import os
import time
from datetime import datetime

import requests
import yfinance as yf
from deep_translator import GoogleTranslator

TICKERS = ["AAPL", "NVDA", "MRVL", "UTI", "ANT", "BE"]
PER_TICKER = 3   # сколько новостей на компанию
HOURS = 24       # за сколько последних часов

translator = GoogleTranslator(source="auto", target="ru")

TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]


def ru(text):
    try:
        return translator.translate(text) or text
    except Exception:
        return text


def parse(item):
    c = item.get("content") or item
    title = c.get("title")
    url = ((c.get("canonicalUrl") or {}).get("url")
           or (c.get("clickThroughUrl") or {}).get("url")
           or item.get("link"))
    ts = item.get("providerPublishTime")
    if ts is None and c.get("pubDate"):
        ts = datetime.fromisoformat(c["pubDate"].replace("Z", "+00:00")).timestamp()
    return title, url, ts


def main():
    since = time.time() - HOURS * 3600
    parts = ["📰 <b>Новости за сутки</b>"]
    for t in TICKERS:
        try:
            items = yf.Ticker(t).news or []
        except Exception:
            items = []
        lines = []
        for it in items:
            title, url, ts = parse(it)
            if not title or not url or (ts and ts < since):
                continue
            lines.append(f'• <a href="{html.escape(url)}">{html.escape(ru(title))}</a>')
            if len(lines) >= PER_TICKER:
                break
        parts.append(f"<b>{t}</b>\n" + ("\n".join(lines) if lines else "— новостей нет"))

    requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                  data={"chat_id": CHAT_ID, "text": "\n\n".join(parts),
                        "parse_mode": "HTML", "disable_web_page_preview": "true"},
                  timeout=15)


if __name__ == "__main__":
    main()
