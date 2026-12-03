"""
台股盤中報價快照：抓指數＋觀察清單，寫成 quotes.json。
主來源：證交所 MIS API；失敗時改用 Yahoo Finance。
只用 Python 標準函式庫，不需要安裝套件。
"""
import json
import http.cookiejar
import urllib.request
from datetime import datetime, timezone, timedelta

TPE = timezone(timedelta(hours=8))

# 觀察清單：代號 -> 市場（tse 上市 / otc 上櫃）。要增減標的改這裡就好。
WATCHLIST = {
    "2329": "tse",   # 華泰（短線持倉）
    "2330": "tse",   # 台積電
    "2363": "tse",   # 矽統（候選）
    "8110": "tse",   # 華東（候選）
    "6770": "tse",   # 力積電（候選）
    "8131": "tse",   # 福懋科（候選）
    "2367": "tse",   # 燿華
    "2402": "tse",   # 毅嘉
    "1432": "tse",   # 大魯閣
    "2727": "tse",   # 王品
    "8069": "otc",   # 元太
    "0050": "tse",
    "00919": "tse",
    "00407A": "tse",
    "00990A": "tse",
    "00992A": "tse",
}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def num(v):
    try:
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def fetch_twse():
    """證交所 MIS：先開首頁拿 cookie，再查報價。"""
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [("User-Agent", UA),
                         ("Referer", "https://mis.twse.com.tw/stock/index.jsp")]
    opener.open("https://mis.twse.com.tw/stock/index.jsp", timeout=15).read()

    chans = ["tse_t00.tw", "otc_o00.tw"] + [f"{m}_{c}.tw" for c, m in WATCHLIST.items()]
    url = ("https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch="
           + "|".join(chans) + "&json=1&delay=0")
    data = json.loads(opener.open(url, timeout=15).read().decode("utf-8"))

    out = {}
    for r in data.get("msgArray", []):
        code = r.get("c")
        last = num(r.get("z"))
        if last is None:  # 這一刻剛好沒成交，用最佳買價第一檔代替並標註
            bid = (r.get("b") or "").split("_")[0]
            last = num(bid)
            r["_last_is_bid"] = True
        prev = num(r.get("y"))
        out[code] = {
            "name": r.get("n"),
            "price": last,
            "price_is_bid": bool(r.get("_last_is_bid")),
            "prev_close": prev,
            "change_pct": round((last - prev) / prev * 100, 2) if last and prev else None,
            "open": num(r.get("o")),
            "high": num(r.get("h")),
            "low": num(r.get("l")),
            "volume_lots": int(r["v"]) if (r.get("v") or "").isdigit() else None,
            "time": f"{r.get('d', '')} {r.get('t', '')}".strip(),
        }
    return out


def fetch_yahoo():
    """備援：Yahoo Finance chart API（可能延遲數分鐘）。"""
    syms = {"t00": "^TWII", "o00": "^TWOII"}
    for c, m in WATCHLIST.items():
        syms[c] = f"{c}.TW" if m == "tse" else f"{c}.TWO"

    out = {}
    for code, sym in syms.items():
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
               "?interval=1m&range=1d")
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            meta = json.loads(urllib.request.urlopen(req, timeout=15).read())[
                "chart"]["result"][0]["meta"]
        except Exception as e:
            out[code] = {"error": str(e)[:120]}
            continue
        last = num(meta.get("regularMarketPrice"))
        prev = num(meta.get("chartPreviousClose") or meta.get("previousClose"))
        ts = meta.get("regularMarketTime")
        out[code] = {
            "name": sym,
            "price": last,
            "prev_close": prev,
            "change_pct": round((last - prev) / prev * 100, 2) if last and prev else None,
            "high": num(meta.get("regularMarketDayHigh")),
            "low": num(meta.get("regularMarketDayLow")),
            "volume_lots": (int(meta["regularMarketVolume"]) // 1000
                            if meta.get("regularMarketVolume") else None),
            "time": (datetime.fromtimestamp(ts, TPE).strftime("%Y%m%d %H:%M:%S")
                     if ts else None),
        }
    return out


def main():
    result = {"fetched_at": datetime.now(TPE).strftime("%Y-%m-%d %H:%M:%S +08:00")}
    try:
        quotes = fetch_twse()
        if not quotes:
            raise RuntimeError("TWSE 回傳空資料")
        result["source"] = "twse_mis"
    except Exception as e:
        print(f"TWSE 失敗：{e}，改用 Yahoo")
        result["twse_error"] = str(e)[:200]
        quotes = fetch_yahoo()
        result["source"] = "yahoo"
    result["quotes"] = quotes

    with open("quotes.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
