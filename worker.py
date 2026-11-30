#!/usr/bin/env python3
"""PseudoOptions Lab — paper-движок ТЗ «псевдо-опционы» (бессрочные USDT-фьючерсы, public REST, без ключей).

Биржа данных: Gate.io (api.gateio.ws). Причина: Bybit/Binance/OKX гео-блокируют
IP раннеров GitHub Actions (403/451) — проверено матрицей probe.py. Логика ТЗ
(импульсный скальпинг 1m/5m, псевдо-опционный «билет») не меняется.

Модель исполнения (paper):
- Вход postOnly по best bid (long) / best ask (short): fill, только если 1m свеча
  коснулась лимитной цены (мейкер при касании). Нет fill за 2 закрытых бара — отмена.
- Если в одной 1m свече касаются и SL, и TP — засчитываем SL (худший случай).
- SL закрывается тейкером (0.05%), TP и безубыток — мейкером (0.02%).
- Такт воркера 5 минут; сопровождение позиций идёт по 1m барам с прошлого прогона,
  поэтому безубыток/тайм-стоп работают с гранулярностью 1 минута.
- Жёсткий бюджет времени на опрос (FETCH_BUDGET_S): при недоступности API движок
  не виснет, а завершается и сохраняет state.json.
"""
import json
import os
import time
import traceback
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "https://api.gateio.ws/api/v4"
ACCOUNT0 = 1000.0            # стартовый paper-баланс
RISK_PCT = 0.01              # «билет» = 1% баланса на сделку
MAX_POS = 4                  # максимум одновременных позиций
MAX_DAILY_LOSS_PCT = 0.04    # дневной стоп-аут -4%
MIN_ATR_PCT = 0.12           # фильтр волатильности ATR%/цена на 1m
SL_ATR_MULT = 1.5            # SL = 1.5 * ATR(1m)
SL_MIN_PCT, SL_MAX_PCT = 0.0015, 0.006   # зажим 0.15%..0.60%
R_MULT = 2.5                 # TP = 2.5 * SL
BE_MULT = 1.2                # безубыток при профите >= 1.2 * SL_dist
BE_OFFSET = 0.0006           # +0.06% к входу
TIME_STOP_MS = 20 * 60_000   # тайм-стоп 20 минут
ENTRY_TIMEOUT_MS = 60_000    # гранулярность ожидания fill (отмена за 2 бара)
MAKER, TAKER = 0.0002, 0.0005
FETCH_BUDGET_S = 240         # жёсткий бюджет на сбор данных по всем парам

SYMBOLS = ["BTC_USDT", "ETH_USDT", "SOL_USDT", "XRP_USDT", "DOGE_USDT", "SUI_USDT",
           "AVAX_USDT", "LINK_USDT", "ADA_USDT", "BNB_USDT", "NEAR_USDT", "APT_USDT",
           "ARB_USDT", "OP_USDT", "PEPE_USDT"]

RESULTS = os.path.join(HERE, "results")
LOG_LINES = []


def log(msg):
    line = f"[{datetime.now(timezone.utc).isoformat(timespec='seconds')}] {msg}"
    LOG_LINES.append(line)
    print(line, flush=True)


def flush_engine_log():
    try:
        os.makedirs(RESULTS, exist_ok=True)
        with open(os.path.join(RESULTS, "engine.log"), "w") as f:
            f.write("\n".join(LOG_LINES) + "\n")
    except Exception:
        pass


def http_json(url, retries=2, timeout=8):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 pseudo-opt-lab/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            log(f"http fail {i+1}: {type(e).__name__}: {e}")
            time.sleep(0.5 * (i + 1))
    return None


def klines(symbol, interval, limit):
    """Gate.io v4 futures candlesticks: t в секундах, объём берём как оборот sum (USDT)."""
    res = http_json(f"{BASE}/futures/usdt/candlesticks?contract={symbol}"
                    f"&interval={interval}&limit={limit}")
    if not res or not isinstance(res, list) or not res:
        return []
    out = []
    for r in res:
        try:
            out.append({"t": int(r["t"]) * 1000, "o": float(r["o"]), "h": float(r["h"]),
                        "l": float(r["l"]), "c": float(r["c"]),
                        "v": float(r.get("sum") or r.get("v") or 0)})
        except Exception:
            continue
    out.sort(key=lambda x: x["t"])  # хронологический порядок
    return out


def _levels(arr):
    """Уровни стакана Gate.io: список объектов {"p":..,"a":..} (или пар)."""
    out = []
    for it in arr or []:
        if isinstance(it, dict):
            q = it.get("s", it.get("a", 0))
            out.append((float(it["p"]), float(q)))
        else:
            out.append((float(it[0]), float(it[1])))
    return out


def orderbook(symbol):
    res = http_json(f"{BASE}/futures/usdt/order_book?contract={symbol}&limit=5&settle=usdt")
    if not res or not isinstance(res, dict):
        return None
    try:
        bids = _levels(res.get("bids"))
        asks = _levels(res.get("asks"))
        if not bids or not asks:
            return None
        return {"bid": bids[0][0], "ask": asks[0][0],
                "bid_v": sum(q for _, q in bids), "ask_v": sum(q for _, q in asks)}
    except Exception as e:
        log(f"ob parse {symbol}: {e}")
        return None


# ---------------- индикаторы (чистый python, без зависимостей) ----------------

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


# ---------------- сигналы ----------------

def candle_side(m1, m5_prev):
    """'long'/'short'/None по последней закрытой 1m свече. Стакан (OBI) проверяется
    отдельно по живому стакану в open_new()."""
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


# ---------------- стейт и выводы ----------------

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
    flush_engine_log()


def close_position(p, px, why, s):
    """Закрытие позиции по цене px с учётом комиссий: SL = тейкер, TP/time = мейкер.
    Вход всегда мейкер (postOnly)."""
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


# ---------------- исполнение и сопровождение ----------------

def fill_pending(s, now_ms, per_sym):
    """Pending postOnly-ордера: fill при касании цены лимитника 1m свечой."""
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
                log(f"cancel {o['symbol']} {o['side']} @ {o['price']} (нет fill за 2 бара)")
            else:
                keep.append(o)
            continue
        d = o["sl_dist"]
        sl = filled - d if o["side"] == "long" else filled + d
        tp = filled + R_MULT * d if o["side"] == "long" else filled - R_MULT * d
        s["positions"].append({
            "symbol": o["symbol"], "side": o["side"], "qty": o["qty"], "entry": filled,
            "entry_t": fill_t + 60_000,  # сопровождение со следующего бара после fill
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
            # безубыток: профит >= 1.2 * SL_dist -> SL на вход + 0.06%
            if p["be"] is None and prof >= BE_MULT * p["sl_dist"]:
                p["be"] = b["t"]
                off = BE_OFFSET * p["entry"]
                p["sl"] = p["entry"] + off if p["side"] == "long" else p["entry"] - off
                log(f"BE {p['symbol']} sl->{p['sl']:.6g}")
        # тайм-стоп 20 минут: закрываем по close последнего 1m бара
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


# ---------------- главный цикл ----------------

def main():
    t0 = time.time()
    log(f"engine start (Gate.io), fetch budget {FETCH_BUDGET_S}s")
    s = load_state()
    now_ms = int(time.time() * 1000)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if today != s["day_key"]:
        s["day_key"] = today
        s["day_start_balance"] = s["balance"]
        s["realized_day"] = 0.0
        log(f"новый UTC день, старт {s['day_start_balance']:.2f}")

    if s["paused_until"] > now_ms:
        log("paused (daily stop-out до 00:00 UTC)")
    else:
        per_sym, obs = {}, {}
        skipped = 0
        for sym in SYMBOLS:
            if time.time() - t0 > FETCH_BUDGET_S:
                log(f"fetch budget exceeded — пропускаем оставшиеся пары (обработано {len(per_sym)}/{len(SYMBOLS)})")
                break
            m1 = klines(sym, "1m", 120)
            m5 = klines(sym, "5m", 100)
            ob = orderbook(sym)
            if len(m1) < 40 or len(m5) < 22 or not ob:
                skipped += 1
                log(f"skip {sym}: мало данных (m1={len(m1)} m5={len(m5)} ob={bool(ob)})")
                continue
            # последняя свеча может быть незакрытой — отрезаем её
            m1_closed = m1[:-1] if now_ms - m1[-1]["t"] < 60_000 else m1
            m5_closed = m5[:-1] if now_ms - m5[-1]["t"] < 300_000 and len(m5) > 21 else m5
            if len(m1_closed) < 40:
                skipped += 1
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
        log(f"fetch done in {time.time()-t0:.1f}s: ok={len(per_sym)} skipped={skipped}")

        fill_pending(s, now_ms, per_sym)
        manage_positions(s, per_sym)

        # дневной стоп-аут ПОСЛЕ сопровождения: позиции закрываем по рынку
        # (последняя цена), PnL реально попадает в баланс
        if s["realized_day"] <= -s["day_start_balance"] * MAX_DAILY_LOSS_PCT:
            log(f"DAILY STOP-OUT: day={s['realized_day']:.2f}, закрываем всё по рынку")
            still_open = []
            for p in list(s["positions"]):
                px = per_sym.get(p["symbol"], {}).get("m1", [{}])[-1].get("c")
                if px:
                    close_position(p, px, "stopout", s)
                else:
                    still_open.append(p)
            s["positions"] = still_open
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
    flush_engine_log()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        crash()
        raise
