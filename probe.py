#!/usr/bin/env python3
"""Матрица доступности биржевых API с раннера GitHub Actions.
Пишет results/probe.json — по нему выбираем источник данных."""
import json, os, urllib.request, urllib.error, ssl
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
TARGETS = [
    "https://api.bybit.com/v5/market/time",
    "https://api.bytick.com/v5/market/time",
    "https://api.bybit.nl/v5/market/time",
    "https://api.okx.com/api/v5/public/time",
    "https://aws.api.okx.com/api/v5/public/time",
    "https://api.binance.com/api/v3/time",
    "https://api1.binance.com/api/v3/time",
    "https://api.gateio.ws/api/v4/spot/time",
    "https://api.kucoin.com/api/v1/timestamp",
    "https://fapi.binance.com/fapi/v1/time",
    "https://api.huobi.pro/v1/common/timestamp",
]

def probe(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) pseudo-opt-lab/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            body = r.read(120).decode(errors="replace")
            return {"status": r.status, "body": body}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "err": str(e)}
    except Exception as e:
        return {"status": None, "err": type(e).__name__ + ": " + str(e)[:120]}

def main():
    out = {"ts": datetime.now(timezone.utc).isoformat(), "results": {}}
    for u in TARGETS:
        out["results"][u] = probe(u)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "probe.json"), "w") as f:
        json.dump(out, f, indent=1)
    for u, r in out["results"].items():
        print(("OK  " if r.get("status") == 200 else "FAIL"), u, r.get("status"), r.get("err", ""))

if __name__ == "__main__":
    main()
