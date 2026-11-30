#!/usr/bin/env python3
"""PseudoOptions Lab â paper-Ð´Ð²Ð¸Ð¶Ð¾Ðº Ð¢Ð Â«Ð¿ÑÐµÐ²Ð´Ð¾-Ð¾Ð¿ÑÐ¸Ð¾Ð½ÑÂ» (ÑÑÑÑÐµÑÑÑ Bybit, public REST, Ð±ÐµÐ· ÐºÐ»ÑÑÐµÐ¹).

ÐÐ¾Ð´ÐµÐ»Ñ Ð¸ÑÐ¿Ð¾Ð»Ð½ÐµÐ½Ð¸Ñ (paper):
- ÐÑÐ¾Ð´ postOnly Ð¿Ð¾ best bid (long) / best ask (short): fill, ÑÐ¾Ð»ÑÐºÐ¾ ÐµÑÐ»Ð¸ 1m ÑÐ²ÐµÑÐ°
  ÐºÐ¾ÑÐ½ÑÐ»Ð°ÑÑ Ð»Ð¸Ð¼Ð¸ÑÐ½Ð¾Ð¹ ÑÐµÐ½Ñ (Ð¼ÐµÐ¹ÐºÐµÑ Ð¿ÑÐ¸ ÐºÐ°ÑÐ°Ð½Ð¸Ð¸). ÐÐµ fill Ð·Ð° 1 Ð·Ð°ÐºÑÑÑÑÐ¹ Ð±Ð°Ñ â Ð¾ÑÐ¼ÐµÐ½Ð°.
- ÐÑÐ»Ð¸ Ð² Ð¾Ð´Ð½Ð¾Ð¹ 1m ÑÐ²ÐµÑÐµ ÐºÐ°ÑÐ°ÑÑÑÑ Ð¸ SL, Ð¸ TP â Ð·Ð°ÑÑÐ¸ÑÑÐ²Ð°ÐµÐ¼ SL (ÑÑÐ´ÑÐ¸Ð¹ ÑÐ»ÑÑÐ°Ð¹).
- SL Ð·Ð°ÐºÑÑÐ²Ð°ÐµÑÑÑ ÑÐµÐ¹ÐºÐµÑÐ¾Ð¼ (0.055%), TP Ð¸ Ð±ÐµÐ·ÑÐ±ÑÑÐ¾Ðº â Ð¼ÐµÐ¹ÐºÐµÑÐ¾Ð¼ (0.02%).
- Ð¢Ð°ÐºÑ Ð²Ð¾ÑÐºÐµÑÐ° 5 Ð¼Ð¸Ð½ÑÑ; ÑÐ¾Ð¿ÑÐ¾Ð²Ð¾Ð¶Ð´ÐµÐ½Ð¸Ðµ Ð¿Ð¾Ð·Ð¸ÑÐ¸Ð¹ Ð¸Ð´ÑÑ Ð¿Ð¾ 1m Ð±Ð°ÑÐ°Ð¼ Ñ Ð¿ÑÐ¾ÑÐ»Ð¾Ð³Ð¾ Ð¿ÑÐ¾Ð³Ð¾Ð½Ð°,
  Ð¿Ð¾ÑÑÐ¾Ð¼Ñ Ð±ÐµÐ·ÑÐ±ÑÑÐ¾Ðº/ÑÐ°Ð¹Ð¼-ÑÑÐ¾Ð§ ÑÐ°Ð±Ð¾ÑÐ°ÑÑ Ñ Ð³ÑÐ°Ð½ÑÐ»ÑÑÐ½Ð¾ÑÑÑÑ 1 Ð¼Ð¸Ð½ÑÑÐ°.
"""
import json
import os
import time
import traceback
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "https://api.bybit.com"
ACCOUNT0 = 1000.0            # ÑÑÐ°ÑÑÐ¾Ð²ÑÐ¹ paper-Ð±Ð°Ð»Ð°Ð½Ñ
RISK_PCT = 0.01              # Â«Ð±Ð¸Ð»ÐµÑÂ» = 1% Ð±Ð°Ð»Ð°Ð½ÑÐ° Ð½Ð° ÑÐ´ÐµÐ»ÐºÑ
MAX_POS = 4                  # Ð¼Ð°ÐºÑÐ¸Ð¼ÑÐ¼ Ð¾Ð´Ð½Ð¾Ð²ÑÐµÐ¼ÐµÐ½Ð½ÑÑ Ð¿Ð¾Ð·Ð¸ÑÐ¸Ð¹
MAX_DAILY_LOSS_PCT = 0.04    # Ð´Ð½ÐµÐ²Ð½Ð¾Ð¹ ÑÑÐ¾Ð¿-Ð°ÑÑ -4%
MIN_ATR_PCT = 0.12           # ÑÐ¸Ð»ÑÑÑ Ð²Ð¾Ð»Ð°ÑÐ¸Ð»ÑÐ½Ð¾ÑÑÐ¸ ATR%/ÑÐµÐ½Ð° Ð½Ð° 1m
SL_ATR_MULT = 1.5            # SL = 1.5 * ATR(1m)
SL_MIN_PCT, SL_MAX_PCT = 0.0015, 0.006   # Ð·Ð°Ð¶Ð¸Ð¼ 0.15%..0.60%
R_MULT = 2.5                 # TP = 2.5 * SL
BE_MULT = 1.2                # Ð±ÐµÐ·ÑÐ±ÑÑÐ¾Ðº Ð¿ÑÐ¸ Ð¿ÑÐ¾ÑÐ¸ÑÐµ >= 1.2 * SL_dist
BE_OFFSET = 0.0006           # +0.06% Ðº Ð²ÑÐ¾Ð´Ñ
TIME_STOP_MS = 20 * 60_000   # ÑÐ°Ð¹Ð¼-ÑÑÐ¾Ð¿ 20 Ð¼Ð¸Ð½ÑÑ
ENTRY_TIMEOUT_MS = 60_000    # Ð¾ÑÐ¼ÐµÐ½Ð° Ð½Ðµ-fill Ð»Ð¸Ð¼Ð¸ÑÐ½Ð¸ÐºÐ°
MAKER, TAKER = 0.0002, 0.00055

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "SUIUSDT",
           "AVAXUSDT", "LINKUSDT", "ADAUSDT", "BNBUSDT", "NEARUSDT", "APTUSDT",
           "ARBUSDT", "OPUSDT", "PEPEUSDT"]

RESULTS = os.path.join(HERE, "results")


def log(msg):
    print(f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {msg}", flush=True)


def http_json(url, retries=3):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "pseudo-opt-lab/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode())
            if data.get("retCode") == 0:
                return data.get("result")
            log(f"bybit retCode={data.get('retCode')} {data.get('retMsg')}")
        except Exception as e:
            log(f"http fail {i+1}: {e}")
        time.sleep(1.0 + i)
    return None


def klines(symbol, interval, limit):
    res = http_json(f"{BASE}/v5/market/kline?category=linear&symbol={symbol}"
                    f"&interval={interval}&limit={limit}")
    if not res or not res.get("list"):
        return []
    out = []
    for r in reversed(res["list"]):  # Ð¾Ñ ÑÐ²ÐµÐ¶Ð¸Ñ Ðº ÑÑÐ°ÑÑÐ¼ -> ÑÑÐ¾Ð½Ð¾Ð»Ð¾Ð³Ð¸ÑÐµÑÐºÐ¸Ð¹ Ð¿Ð¾ÑÑÐ´Ð¾Ðº
        out.append({"t": int(r[0]), "o": float(r[1]), "h": float(r[2]),
                    "l": float(r[3]), "c": float(r[4]), "v": float(r[5])})
    return out


def orderbook(symbol):
    res = http_json(f"{BASE}/v5/market/orderbook?category=linear&symbol={symbol}&limit=5")
    if not res:
        return None
    try:
        bids = [(float(p), float(q)) for p, q in res["b"]]
        asks = [(float(p), float(q)) for p, q in res["a"]]
        return {"bid": bids[0][0], "ask": asks[0][0],
                "bid_v": sum(q for _, q in bids), "ask_v": sum(q for _, q in asks)}
    except Exception as e:
        log(f"ob parse {symbol}: {e}")
        return None


# ---------------- Ð¸Ð½Ð´Ð¸ÐºÐ°ÑÐ¾ÑÑ (ÑÐ¸ÑÑÑÐ¹ python, Ð±ÐµÐ· Ð·Ð°Ð²ð¸Ð¸ÑÐ¸Ð¼Ð¾ÑÑÐµÐ¹) ----------------

def ema(vals, n):
    if len(vals) < n:
        return None
    k = 2.0 / (n + 1)
    e = sum(vals[:n]) / n
    for v in vals[n:]:
        e = v * k + e * (1 - k)
    return e


def sma(vals, n):
    if len(vals) < n:
        return None
    return sum(vals[-n:]) / n


def atr(candles, n=14):
    if len(candles) < n + 1:
        return None
    trs = [max(c["h"] - c["l"], abs(c["h"] - p["c"]), abs(c["l"] - p["c"]))
           for c, p in zip(candles[1:], candles[:-1])]
    return sum(trs[-n:]) / n


def rsi(closes, n=14):
    if len(closes) < n + 1:
        return None
    gains, losses = [], []
    for p, c in zip(closes[:-1], closes[1:]):
        d = c - p
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for g, l in zip(gains[n:], losses[n:]):
        ag = (ag * (n - 1) + g) / n
        al = (al * (n - 1) + l) / n
    if al == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + ag / al)


def bollinger(closes, n=20, mult=2.0):
    if len(closes) < n:
        return None, None
    mid = sum(closes[-n:]) / n
    sd = (sum((c - mid) ** 2 for c in closes[-n:]) / n) ** 0.5
    return mid + mult * sd, mid - mult * sd


# ---------------- ÑÐ¸Ð³Ð½Ð°Ð»Ñ ----------------

def candle_side(m1, m5_prev):
    ""'long'/'short'/None Ð¿Ð¾ Ð¿Ð¾ÑÐ»ÐµÐ´Ð½ÐµÐ¹ ÐÐ§ÐÐÐ ÐÐ¢ÐÐ 1m ÑÐ²ÐµÑÐµ. Ð¡ÑÐ°ÐºÐ°Ð´ (OBI) Ð¿ÑÐ¾Ð²ÐµÑÑÑÑÑÑ
    ÐÐ¾ÑÐ´ÐµÐ»ÑÐ½Ð¾ Ð¿Ð¾ Ð¶Ð¸Ð²Ð¾Ð¼Ñ ÑÑÐ°ÐºÐ°Ð½Ñ Ð² open_new()."""
    if len(m1) < 40 or m5_prev["ema21"] is None:
        return None
    c = m1[-1]
    closes = [x["c"] for x in m1]
    a = atr(m1, 14)
    if not a or (a / closes[-1]) * 100 < MIN_ATR_PCT:
        return None
    bb_u, bb_l = bollinger(closes, 20, 2.0)
    if bb_u is None or bb_l is None:
        return None
    r = rsi(closes, 14)
    if r is None:
        return None
    vsma = sma([x["v"] for x in m1], 20)
    if not vsma or c["v"] < 1.8 * vsma:
        return None
    if len(m1) < 6:
        return None
    hi5 = max(x["h"] for x in m1[-6:-1])
    lo5 = min(x["l"] for x in m1[-6:-1])
    broke_up = c["c"] > bb_u or c["c"] > hi5
    broke_dn = c["c"] < bb_l or c["c"] < lo5
    if m5_prev["c"] > m5_prev["ema21"] and broke_up and 55 <= r <= 78:
        return "long"
    if m5_prev["c"] < m5_prev["ema21"] and broke_dn and 22 <= r <= 45:
        return "short"
    return None


# ---------------- ÑÑÐµÐ¹Ñ Ð¸ Ð²ÑÐ²Ð¾Ð´Ñ ----------------

def load_state():
    p = os.path.join(RESULTS, "state.json")
    if os.path.exists(p):
        with open(p) as f:
            s = json.load(f)
        s.setdefault("pending", [])
        s.setdefault("positions", [])
        return s
    return {"balance": ACCOUNT0, "day_key": "", "day_start_balance": ACCOUNT0,
            "realized_day": 0.0, "paused_until": 0, "last_run_ms": 0,
            "positions": [], "pending": []}


def save_state(s):
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "state.json"), "w") as f:
        json.dump(s, f, indent=1)


def append_line(fname, text):
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, fname), "a") as f:
        f.write(text + "\n")


def crash():
    append_line("crash.log",
                datetime.now(timezone.utc).isoformat() + "\n" + traceback.format_exc())


def close_position(p, px, why, s):
    """ÐÐ°ÐºÑÑÑÐ¸Ðµ Ð¿Ð¾Ð·Ð¸ÑÐ¸Ð¸ Ð¿Ð¾ ÑÐµÐ½Ðµ px Ñ ÑÑÑÑÐ¾Ð¼ ÐºÐ¾Ð¼Ð¸ÑÑÐ¸Ð¹: SL = ÑÐµÐ¹ÐºÐµÑ, TP/time = Ð¼ÐµÐ¹ÐºÐµÑ.
    ÐÑÐ¾Ð´ Ð²ÑÐµÐ³Ð´Ð° Ð¼ÐµÐ¹ÐºÐµÑ (postOnly)."""
    fee_out = TAKER if why in ("sl", "stopout") else MAKER
    if p["side"] == "long":
        pnl = (px - p["entry"]) * p["qty"]
    else:
        pnl = (p["entry"] - px) * p["qty"]
    pnl -= (p["entry"] + px) * p["qty"] * (MAKER + fee_out)
    s["balance"] += pnl
    s["realized_day"] += pnl
    append_line("trades.jsonl", json.dumps({
        "t_close": datetime.now(timezone.utc).isoformat(),
        "symbol": p["symbol"], "side": p["side"], "entry": p["entry"],
        "exit": px, "qty": p["qty"], "reason": why, "pnl": round(pnl, 4),
        "balance": round(s["balance"], 2), "be": p["be"] is not None,
        "rr": R_MULT, "rsi": p["rsi"], "atr_pct": p["atr_pct"],
        "vol_mult": p["vol_mult"], "obi": p["obi"]}))
    log(f"close {p['symbol']} {why} pnl={pnl:.2f} bal={s['balance']:.2f}")


# ---------------- Ð¸ÑÐ¿Ð¾Ð»Ð½ÐµÐ½Ð¸Ðµ Ð¸ ÑÐ¾Ð¿ÑÐ¾Ð²Ð¾Ð¶Ð´ÐµÐ½Ð¸Ðµ ----------------

def fill_pending(s, now_ms, per_sym):
    """Pending postOnly-Ð¾ÑÐ´ÐµÑÐ°: fill Ð¿ÑÐ¸ ÐºÐ°ÑÐ°Ð½Ð¸Ð¸ ÑÐµÐ½Ñ Ð»Ð¸Ð¼Ð¸ÑÐ½Ð¸ÐºÐ° 1m ÑÐ²ÐµÑÐ¾Ð¹."""
    keep = []
    for o in s["pending"]:
        bars = [b for b in per_sym.get(o["symbol"], {}).get("m1", []) if b["t"] >= o["t"]]
        filled = None
        fill_t = None
        for b in bars:
            if b["l"] <= o["price"] <= b["h"]:
                filled = o["price"]
                fill_t = b["t"]
                break
    if filled is None:
        if now_ms - o["t"] >= 2 * ENTRY_TIMEOUT_MS:
            log(f"cancel {o['symbol']} {o['side']} @ {o['price']} (Ð½ÐµÑ fill Ð·Ð° 1 Ð±Ð°Ñ)")
        else:
            keep.append(o)
        continue
        d = o["sl_dist"]
        sl = filled - d if o["side"] == "long" else filled + d
        tp = filled + R_MULT * d if o["side"] == "long" else filled - R_MULT * d
        s["positions"].append({
            "symbol": o["symbol"], "side": o["side"], "qty": o["qty"], "entry": filled,
            "entry_t": fill_t + 60_000,  # ÑÐ¾Ð¿ÑÐ¾Ð²Ð¾Ð¶Ð´ÐµÐ½Ð¸Ðµ ÑÐ¾ ÑÐ»ÐµÐ´ÑÑÑÐµÐ³Ð¾ Ð±Ð°ÑÐ° Ð¿Ð¾ÑÐ»Ðµ fill
            "sl": sl, "tp": tp, "sl_dist": d, "be": None,
            "rsi": o["rsi"], "atr_pct": o["atr_pct"],
            "vol_mult": o["vol_mult"], "obi": o["obi"]})
        log(f"FILL {o['symbol']} {o['side']} @ {filled} qty={o['qty']} sl={sl:.6g} tp={tp:.6g}")
    s["pending"] = keep


def manage_positions(s, per_sym):
    keep = []
    for p in s["positions"]:
        bars = [b for b in per_sym.get(p["symbol"], {}).get("m1", [])
                if b["t"] > p["entry_t"]]
        done = False
        for b in bars:
            if p["side"] == "long":
                if b["l"] <= p["sl"]:
                    close_position(p, p["sl"], "sl", s)
                    done = True
                    break
                if b["h"] >= p["tp"]:
                    close_position(p, p["tp"], "tp", s)
                    done = True
                    break
                prof = b["h"] - p["entry"]
            else:
                if b["h"] >= p["sl"]:
                    close_position(p, p["sl"], "sl", s)
                    done = True
                    break
                if b["l"] <= p["tp"]:
                    close_position(p, p["tp"], "tp", s)
                    done = True
                    break
                prof = p["entry"] - b["l"]
            # Ð±ÐµÐ·ÑÐ±ÑÑÐ¾Ðº: Ð¿ÑÐ¾ÑÐ¸Ñ >= 1.2 * SL_dist -> SL Ð½Ð° Ð²ÑÐ¾Ð´ + 0.06%
            if p["be"] is None and prof >= BE_MULT * p["sl_dist"]:
                p["be"] = b["t"]
                off = BE_OFFSET * p["entry"]
                p["sl"] = p["entry"] + off if p["side"] == "long" else p["entry"] - off
                log(f"BE {p['symbol']} sl->{p['sl']:.6g}")
        # ÑÐ°Ð¹Ð¼-ÑÑÐ¾Ð¿ 20 Ð¼Ð¸Ð½ÑÑ: Ð·Ð°ÐºÑÑÐ²Ð°ÐµÐ¼ Ð¿Ð¾ close Ð¿Ð¾ÑÐ»ÐµÐ´Ð½ÐµÐ³Ð¾ 1m Ð±Ð°ÑÐ°
        if not done and bars and bars[-1]["t"] - p["entry_t"] >= TIME_STOP_MS:
            close_position(p, bars[-1]["c"], "time", s)
            done = True
        if not done:
            keep.append(p)
    s["positions"] = keep


def open_new(s, now_ms, obs, per_sym):
    for sym in SYMBOLS:
        d = per_sym.get(sym)
        if not d or not d["signal"]:
            continue
        ob = obs.get(sym)
        if not ob:
            continue
        if any(p["symbol"] == sym for p in s["positions"]) \
                or any(o["symbol"] == sym for o in s["pending"]):
            continue
        if len(s["positions"]) >= MAX_POS:
            break
        sig = d["signal"]
        if sig == "long" and ob["bid_v"] < 1.2 * ob["ask_v"]:
            continue
        if sig == "short" and ob["ask_v"] < 1.2 * ob["bid_v"]:
            continue
        ep = ob["bid"] if sig == "long" else ob["ask"]
        a1 = d["atr1"]
        if not a1 or not ep:
            continue
        sl_pct = max(SL_MIN_PCT, min(SL_MAX_PCT, SL_ATR_MULT * a1 / ep))
        sl_dist = sl_pct * ep
        ticket = s["balance"] * RISK_PCT
        qty = round(ticket / sl_dist, 6)
        if qty <= 0:
            continue
        s["pending"].append({
            "symbol": sym, "side": sig, "qty": qty, "price": ep, "t": now_ms,
            "sl_dist": sl_dist, "rsi": d["rsi"], "atr_pct": d["atr_pct"],
            "vol_mult": d["vol_mult"],
            "obi": round(ob["bid_v"] / max(ob["ask_v"], 1e-12), 3)})
        log(f"signal POST-ONLY {sym} {sig} @ {ep} qty={qty} ticket={ticket:.2f}")


# ---------------- Ð³Ð»Ð°Ð²Ð½ÑÐ¹ ÑÐ¸ÐºÐ» ----------------

def main():
    s = load_state()
    now_ms = int(time.time() * 1000)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if today != s["day_key"]:
        s["day_key"] = today
        s["day_start_balance"] = s["balance"]
        s["realized_day"] = 0.0
        log(f"Ð½Ð¾Ð²ÑÐ¹ UTC Ð´ÐµÐ½Ñ, ÑÑÐ°ÑÑ {s['day_start_balance']:.2f}")

    if s["paused_until"] > now_ms:
        log("paused (daily stop-out Ð´Ð¾ 00:00 UTC)")
    else:
        per_sym, obs = {}, {}
        for sym in SYMBOLS:
            m1 = klines(sym, "1", 120)
            m5 = klines(sym, "5", 100)
            ob = orderbook(sym)
            if len(m1) < 40 or len(m5) < 22 or not ob:
                log(f"skip {sym}: Ð¼Ð°Ð»Ð¾ Ð´Ð°Ð½Ð½ÑÑ")
                continue
            # Ð¿Ð¾ÑÐ»ÐµÐ´Ð½ÑÑ ÑÐ²ÐµÑÐ° Ð² Ð²ÑÐ´Ð°ÑÐµ Bybit Ð¼Ð¾Ð¶ÐµÑ Ð±ÑÑÑ Ð½ÐµÐ·Ð°ÐºÑÑÑÐ¾Ð¹ â Ð¾ÑÑÐµÐ·Ð°ÐµÐ¼ ÐµÑ
            m1_closed = m1[:-1] if now_ms - m1[-1]["t"] < 60_000 else m1
            m5_closed = m5[:-1] if now_ms - m5[-1]["t"] < 300_000 and len(m5) > 21 else m5
            if len(m1_closed) < 40:
                continue
            m5_prev = {"c": m5_closed[-1]["c"],
                       "ema21": ema([x["c"] for x in m5_closed], 21)}
            a1 = atr(m1_closed, 14)
            vsma = sma([x["v"] for x in m1_closed], 20)
            per_sym[sym] = {
                "m1": m1_closed,
                "signal": candle_side(m1_closed, m5_prev),
                "atr1": a1,
                "rsi": rsi([x["c"] for x in m1_closed], 14),
                "atr_pct": round(a1 / m1_closed[-1]["c"] * 100, 4) if a1 else None,
                "vol_mult": round(m1_closed[-1]["v"] / vsma, 2) if vsma else None}
            obs[sym] = {"bid": ob["bid"], "ask": ob["ask"],
                        "bid_v": ob["bid_v"], "ask_v": ob["ask_v"]}

        fill_pending(s, now_ms, per_sym)
        manage_positions(s, per_sym)

        # Ð´Ð½ÐµÐ²Ð½Ð¾Ð¹ ÑÑÐ¾Ð¿-Ð°ÑÑ ÐÐÐ¡ÐÐ ÑÐ¾Ð¿ÑÐ¾Ð²Ð¾Ð¶Ð´ÐµÐ½Ð¸Ñ: Ð¿Ð¾Ð·Ð¸ÑÐ¸Ð¸ Ð·Ð°ÐºÑÑÐ²Ð°ÐµÐ¼ Ð¿Ð¾ ÑÑÐ½ÐºÑ
        # (Ð¿Ð¾ÑÐ»ÐµÐ´Ð½ÑÑ ÑÐµÐ½Ð°), PnL ÑÐµÐ°Ð»ÑÐ½Ð¾ Ð¿Ð¾Ð¿Ð°Ð´Ð°ÐµÑ Ð² Ð±Ð°Ð»Ð°Ð½Ñ
        if s["realized_day"] <= -s["day_start_balance"] * MAX_DAILY_LOSS_PCT:
            log(f"DAILY STOP-OUT: day={s['realized_day']:.2f}, Ð·Ð°ÐºÑÑÐ²Ð°ÐµÐ¼ Ð²ÑÑ Ð¿Ð¾ ÑÑÐ½ÐºÑ")
            for p in list(s["positions"]):
                px = per_sym.get(p["symbol"], {}).get("m1", [{}])[-1].get("c")
                if px:
                    close_position(p, px, "stopout", s)
            s["positions"] = []
            s["pending"] = []
            s["paused_until"] = now_ms + 24 * 3600 * 1000
        else:
            open_new(s, now_ms, obs, per_sym)

    s["last_run_ms"] = now_ms
    save_state(s)
    append_line("equity.csv",
                f"{datetime.now(timezone.utc).isoformat()},"
                f"{s['balance']:.2f},{len(s['positions'])}|{len(s['pending'])}")
    log(f"pos={len(s['positions'])} pending={len(s['pending'])} "
        f"bal={s['balance']:.2f} day={s['realized_day']:.2f}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        crash()
        raisÿÿÿ