import html
import os
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

import requests
import yfinance as yf

# Тикер: название компании для поиска в Google News
COMPANIES = {
    "AAPL": "Apple",
    "NVDA": "Nvidia",
    "MRVL": "Marvell Technology",
    "UTI": "Universal Technical Institute",
    "ANT": "Anthropic",
    "BE": "Bloom Energy",
}
PER_TICKER = 4   # сколько новостей на компанию
HOURS = 24       # за сколько последних часов

TOKEN = os.environ["TG_TOKEN"]
CHAT_ID = os.environ["TG_CHAT_ID"]
UA = {"User-Agent": "Mozilla/5.0"}


def _has_cyrillic(lines):
    ok = sum(1 for l in lines if any("а" <= ch.lower() <= "я" for ch in l))
    return ok >= max(1, len(lines) // 2)


def _microsoft(texts):
    """Бесплатный переводчик Microsoft (тот, что встроен в браузер Edge)."""
    token = requests.get("https://edge.microsoft.com/translate/auth",
                         headers=UA, timeout=15).text.strip()
    r = requests.post("https://api-edge.cognitive.microsofttranslator.com/translate",
                      params={"from": "", "to": "ru", "api-version": "3.0"},
                      headers={"Authorization": f"Bearer {token}",
                               "Content-Type": "application/json", **UA},
                      json=[{"Text": t} for t in texts], timeout=20)
    r.raise_for_status()
    return [item["translations"][0]["text"] for item in r.json()]


def _google_batch(texts):
    r = requests.get("https://translate.googleapis.com/translate_a/single",
                     params={"client": "gtx", "sl": "auto", "tl": "ru", "dt": "t",
                             "q": "\n".join(texts)},
                     headers=UA, timeout=20)
    r.raise_for_status()
    out = "".join(part[0] for part in r.json()[0] if part[0])
    lines = [l.strip() for l in out.split("\n")]
    if len(lines) != len(texts):
        raise ValueError("lines mismatch")
    return lines


def _google_clients5(texts):
    out = []
    for t in texts:
        r = requests.get("https://clients5.google.com/translate_a/t",
                         params={"client": "dict-chrome-ex", "sl": "auto", "tl": "ru", "q": t},
                         headers=UA, timeout=15)
        r.raise_for_status()
        data = r.json()
        item = data[0] if isinstance(data, list) else data
        out.append(item[0] if isinstance(item, list) else str(item))
    return out


def _mymemory(texts):
    out = []
    for t in texts:
        r = requests.get("https://api.mymemory.translated.net/get",
                         params={"q": t, "langpair": "en|ru"}, timeout=10)
        data = r.json()
        tr = (data.get("responseData") or {}).get("translatedText") or ""
        # при исчерпании лимита MyMemory возвращает предупреждение вместо перевода
        if data.get("responseStatus") != 200 or "MYMEMORY WARNING" in tr.upper():
            raise ValueError("mymemory limit")
        out.append(tr)
    return out


def translate_all(texts):
    """Пробует несколько бесплатных переводчиков по очереди. Если все недоступны — оригинал."""
    if not texts:
        return []
    for name, fn in [("Microsoft", _microsoft), ("Google", _google_batch),
                     ("Google-2", _google_clients5), ("MyMemory", _mymemory)]:
        try:
            res = fn(texts)
            if len(res) == len(texts) and _has_cyrillic(res):
                print(f"Перевод: {name} — OK")
                return res
            print(f"Перевод: {name} — вернул не русский текст")
        except Exception as e:
            print(f"Перевод: {name} — ошибка: {e}")
    print("Перевод: все переводчики недоступны, отправляю оригинал")
    return texts


def yahoo_news(ticker):
    out = []
    try:
        items = yf.Ticker(ticker).news or []
    except Exception:
        return out
    for it in items:
        c = it.get("content") or it
        title = c.get("title")
        url = ((c.get("canonicalUrl") or {}).get("url")
               or (c.get("clickThroughUrl") or {}).get("url")
               or it.get("link"))
        ts = it.get("providerPublishTime")
        if ts is None and c.get("pubDate"):
            ts = datetime.fromisoformat(c["pubDate"].replace("Z", "+00:00")).timestamp()
        src = (c.get("provider") or {}).get("displayName") or "Yahoo"
        if title and url and ts:
            out.append({"title": title, "url": url, "ts": ts, "src": src})
    return out


def google_news(name):
    out = []
    try:
        r = requests.get("https://news.google.com/rss/search",
                         params={"q": f'"{name}" when:1d', "hl": "en-US",
                                 "gl": "US", "ceid": "US:en"},
                         headers=UA, timeout=15)
        root = ET.fromstring(r.content)
    except Exception:
        return out
    for item in root.iter("item"):
        title = item.findtext("title") or ""
        url = item.findtext("link")
        src = item.findtext("source") or "Google News"
        pub = item.findtext("pubDate")
        if title.endswith(" - " + src):
            title = title[: -len(" - " + src)]
        try:
            ts = parsedate_to_datetime(pub).timestamp()
        except Exception:
            continue
        if title and url:
            out.append({"title": title, "url": url, "ts": ts, "src": src})
    return out


def main():
    since = time.time() - HOURS * 3600
    parts = ["📰 <b>Новости за сутки</b>"]
    sections = []
    for t, name in COMPANIES.items():
        key_words = name.lower().split()[0]
        seen, picked = set(), []
        # сначала Google News (точнее по компании), потом Yahoo
        candidates = google_news(name) + yahoo_news(t)
        candidates.sort(key=lambda n: n["ts"], reverse=True)
        for n in candidates:
            if n["ts"] < since:
                continue
            k = n["title"].lower()[:60]
            if k in seen:
                continue
            # отсекаем заголовки, где компания не упомянута
            if key_words not in n["title"].lower() and t.lower() not in n["title"].lower():
                continue
            seen.add(k)
            picked.append(n)
            if len(picked) >= PER_TICKER:
                break
        sections.append((t, picked))

    titles = [" ".join(n["title"].split()) for _, picked in sections for n in picked]
    ru_titles = iter(translate_all(titles))
    for t, picked in sections:
        lines = [f'• <a href="{html.escape(n["url"])}">{html.escape(next(ru_titles))}</a>'
                 f' <i>({html.escape(n["src"])})</i>' for n in picked]
        parts.append(f"<b>{t}</b>\n" + ("\n".join(lines) if lines else "— новостей нет"))

    # Telegram ограничивает сообщение 4096 символами — режем по разделам
    chunks, cur = [], ""
    for p in parts:
        if cur and len(cur) + len(p) + 2 > 4000:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur}\n\n{p}" if cur else p
    chunks.append(cur)
    for chunk in chunks:
        requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                      data={"chat_id": CHAT_ID, "text": chunk,
                            "parse_mode": "HTML", "disable_web_page_preview": "true"},
                      timeout=15)

if __name__ == "__main__":
    main()
