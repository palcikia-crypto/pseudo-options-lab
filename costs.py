#!/usr/bin/env python3
"""Аудит издержеЪ: спред (б.п.), глубина top5 ($), дисбаланс по всем парам.
Пишет results/costs.json — панель показывает это как «Цена вход.:"""
import json, os, time, urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "https://api.bybit.com"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "SUIUSDT",
           "AVAXUSDT", "LINKUSDT", "ADAUSDT", "BNBUSDT", "NEARUSDT", "APTUSDT",
           "ARBUSDT", "OPUSDT", "PEPEUSDT"]
RESULTS = os.path.join(HERE, "results")


def http_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "pseudo-opt-lab/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.loads(r.read().decode())
    return d.get("result") if d.get("retCode") == 0 else None


def probe(sym):
    res = http_json(f"{BASE}/v5/market/orderbook?category=linear&symbol={sym}&limit=5")
    if not res:
        return None
    try:
        bids = [(float(p), float(q)) for p, q in res["b"]]
        asks = [(float(p), float(q)) for p, q in res["a"]]
        mid = (bids[0][0] + asks[0][0]) / 2
        spread_bps = (asks[0][0] - bids[0][0]) / mid * 1e4
        depth_bid = sum(p * q for p, q in bids)
        depth_ask = sum(p * q for p, q in asks)
        # стоимость полного прохода top5 (в б.п. относительно mid) ~ проскальзывание taker-объёма
        walk_bps = 0.0
        px = 0.0
        for p, q in asks:
            px += p * q
            walk_bps = (p - mid) / mid * 1e4
        return {"spread_bps": round(spread_bps, 3),
                "depth_bid_usd": round(depth_bid, 0),
                "depth_ask_usd": round(depth_ask, 0),
                "walk5_bps": round(walk_bps, 3),
                "obi": round(depth_bid / max(depth_ask, 1e-9), 3)}
    except Exception:
        return None


def main():
    os.makedirs(RESULTS, exist_ok=True)
    out = {"ts": datetime.now(timezone.utc).isoformat(), "symbols": {}}
    for sym in SYMBOLS:
        r = probe(sym)
        if r:
            out["symbols"][sym] = r
        time.sleep(0.15)
    with open(os.path.join(RESULTS, "costs.json"), "w") as f:
        json.dump(out, f)
    print(f"costs: {len(out['symbols'])}/15 pairs")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"costs probe failed: {e}")
