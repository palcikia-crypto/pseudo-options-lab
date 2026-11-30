#!/usr/bin/env python3
"""Аудит издержек: спред (б.п.), глубина top5 ($), дисбаланс по всем парам.
Источник: Gate.io USDT-фьючерсы (Bybit гео-блокирует раннеры GitHub).
Пишет results/costs.json — панель показывает это как «Цена входа»."""
import json, os, time, urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "https://api.gateio.ws/api/v4"
SYMBOLS = ["BTC_USDT", "ETH_USDT", "SOL_USDT", "XRP_USDT", "DOGE_USDT", "SUI_USDT",
           "AVAX_USDT", "LINK_USDT", "ADA_USDT", "BNB_USDT", "NEAR_USDT", "APT_USDT",
           "ARB_USDT", "OP_USDT", "PEPE_USDT"]
RESULTS = os.path.join(HERE, "results")


def http_json(url, timeout=8):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 pseudo-opt-lab/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def contract_mult(sym):
    d = http_json(f"{BASE}/futures/usdt/contracts/{sym}")
    try:
        return float(d.get("quanto_multiplier") or 0.0)
    except Exception:
        return 0.0


def probe(sym, mult):
    res = http_json(f"{BASE}/futures/usdt/order_book?contract={sym}&limit=5&settle=usdt")
    if not res:
        return None
    try:
        def lv(arr):
            out = []
            for it in arr or []:
                if isinstance(it, dict):
                    out.append((float(it["p"]), float(it.get("s", it.get("a", 0)))))
                else:
                    out.append((float(it[0]), float(it[1])))
            return out
        bids = lv(res.get("bids"))
        asks = lv(res.get("asks"))
        if not bids or not asks:
            return None
        mid = (bids[0][0] + asks[0][0]) / 2
        spread_bps = (asks[0][0] - bids[0][0]) / mid * 1e4
        depth_bid = sum(p * q * mult for p, q in bids)
        depth_ask = sum(p * q * mult for p, q in asks)
        # стоимость прохода всем объёмом top5 (в б.п. от mid) ~ проскальзывание тейкера
        walk_bps = 0.0
        for p, q in asks:
            walk_bps = (p - mid) / mid * 1e4
        return {"spread_bps": round(spread_bps, 3),
                "depth_bid_usd": round(depth_bid, 0),
                "depth_ask_usd": round(depth_ask, 0),
                "walk5_bps": round(walk_bps, 3),
                "obi": round(sum(q for _, q in bids) / max(sum(q for _, q in asks), 1e-9), 3)}
    except Exception:
        return None


def main():
    t0 = time.time()
    BUDGET = 120
    os.makedirs(RESULTS, exist_ok=True)
    out = {"ts": datetime.now(timezone.utc).isoformat(), "symbols": {}}
    for sym in SYMBOLS:
        if time.time() - t0 > BUDGET:
            break
        mult = contract_mult(sym)
        r = probe(sym, mult)
        if r:
            out["symbols"][sym] = r
        time.sleep(0.1)
    with open(os.path.join(RESULTS, "costs.json"), "w") as f:
        json.dump(out, f)
    print(f"costs: {len(out['symbols'])}/{len(SYMBOLS)} pairs, {time.time()-t0:.1f}s")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"costs probe failed: {e}")
