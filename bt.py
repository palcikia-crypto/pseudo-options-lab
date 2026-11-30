#!/usr/bin/env python3
"""BT - исторический прогон правил ТЗ «псевдо-опционы».

Запускается из .github/workflows/bt.yml МАТРИЦЕЙ: один job = одно окно
(env BT_WINDOW = "wname,tf,days"). Пишет results/bt_part_{wname}.json
+ артефакт bt-part-{wname}. Финальную сборку делает job merge (bt_merge.py).

Окна 7d/30d: точный 1m-режим (сигналы 1m, тренд 5m EMA21) как в live-движке.
Окна 180d/365d: 5m-режим (сигналы 5m, тренд 25m EMA21) - устойчивость правил
на другом темпе; тайм-стоп = 20 баров сигнального ТФ.

Честно НЕ моделируется:
- OBI-фильтр стакана >= 1.2 (исторических стаканов нет);
- глобальный лимит 4 позиции и дневной стоп-аут -4% (пары независимы);
- вход = close сигнального бара (мейкер), без живого стакана.

Комиссии как в live: вход мейкер 0.02%, SL тейкер 0.05%, TP/безубыток/тайм-стоп мейкер 0.02%.
"""
import json
import os
import time
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = "https://api.gateio.ws/api/v4"
RESULTS = os.path.join(HERE, "results")
CACHE = "/tmp/bt_cache"
SYMBOLS = ["BTC_USDT", "ETH_USDT", "SOL_USDT", "XRP_USDT", "DOGE_USDT", "SUI_USDT",
           "AVAX_USDT", "LINK_USDT", "ADA_USDT", "BNB_USDT", "NEAR_USDT", "APT_USDT",
           "ARB_USDT", "OP_USDT", "PEPE_USDT"]
MAKER, TAKER = 0.0002, 0.0005
MIN_ATR_PCT = 0.12
SL_MIN_PCT, SL_MAX_PCT = 0.0015, 0.006
BE_MULT, BE_OFFSET = 1.2, 0.0006
TIME_STOP_BARS = 20
BASE_RR, BASE_VOL, BASE_SL = 2.5, 1.8, 1.5
RR_GRID = [2.0, 2.5, 3.0]
VOL_GRID = [1.5, 1.8, 2.2]
SL_GRID = [1.2, 1.5]


def log(msg):
    print(f"[bt {datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def http_json(url, retries=3, timeout=15):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 pseudo-opt-bt/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            if i == retries - 1:
                log(f"http FAIL {url[:90]}: {type(e).__name__}: {e}")
            time.sleep(0.5 * (i + 1))
    return None


def fetch_bars(symbol, interval, days):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{symbol}_{interval}_{days}.json")
    if os.path.exists(path):
        try:
            with open(path) as f:
                return json.load(f)
        except Exception:
            pass
    tf = 60 if interval == "1m" else 300
    end = int(time.time()) - tf
    start = end - days * 86400
    out = {}
    cur = start
    while cur <= end:
        to = min(cur + 998 * tf, end)
        res = http_json(f"{BASE}/futures/usdt/candlesticks?contract={symbol}"
                        f"&interval={interval}&from={cur}&to={to}&limit=999")
        if isinstance(res, list):
            for r in res:
                try:
                    t = int(r["t"])
                    if t not in out:
                        out[t] = {"t": t * 1000, "o": float(r["o"]), "h": float(r["h"]),
                                  "l": float(r["l"]), "c": float(r["c"]),
                                  "v": float(r.get("sum") or r.get("v") or 0)}
                except Exception:
                    pass
        cur += 999 * tf
        time.sleep(0.03)
    bars = [out[k] for k in sorted(out)]
    try:
        with open(path, "w") as f:
            json.dump(bars, f)
    except Exception:
        pass
    return bars


def atr_series(highs, lows, closes, n=14):
    m = len(closes)
    out = [None] * m
    if m < n + 1:
        return out
    tr = [0.0] * m
    for i in range(1, m):
        tr[i] = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
    s = sum(tr[1:n + 1])
    out[n] = s / n
    for i in range(n + 1, m):
        s += tr[i] - tr[i - n]
        out[i] = s / n
    return out


def rsi_series(closes, n=14):
    m = len(closes)
    out = [None] * m
    if m < n + 1:
        return out
    gains = [0.0] * m
    losses = [0.0] * m
    for i in range(1, m):
        d = closes[i] - closes[i - 1]
        gains[i] = d if d > 0 else 0.0
        losses[i] = -d if d < 0 else 0.0
    ag = sum(gains[1:n + 1]) / n
    al = sum(losses[1:n + 1]) / n
    out[n] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    for i in range(n + 1, m):
        ag = (ag * (n - 1) + gains[i]) / n
        al = (al * (n - 1) + losses[i]) / n
        out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1.0 + ag / al)
    return out


def bb_series(closes, n=20, mult=2.0):
    m = len(closes)
    up = [None] * m
    dn = [None] * m
    if m < n:
        return up, dn
    ps = [0.0]
    ss = [0.0]
    for v in closes:
        ps.append(ps[-1] + v)
        ss.append(ss[-1] + v * v)
    for i in range(n - 1, m):
        mean = (ps[i + 1] - ps[i + 1 - n]) / n
        var = max((ss[i + 1] - ss[i + 1 - n]) / n - mean * mean, 0.0)
        sd = var ** 0.5
        up[i] = mean + mult * sd
        dn[i] = mean - mult * sd
    return up, dn


def sma_series(vals, n=20):
    m = len(vals)
    out = [None] * m
    ps = [0.0]
    for v in vals:
        ps.append(ps[-1] + v)
    for i in range(n - 1, m):
        out[i] = (ps[i + 1] - ps[i + 1 - n]) / n
    return out


def ema_series(closes, n=21):
    m = len(closes)
    out = [None] * m
    if m < n:
        return out
    k = 2.0 / (n + 1)
    e = sum(closes[:n]) / n
    out[n - 1] = e
    for i in range(n, m):
        e = closes[i] * k + e * (1 - k)
        out[i] = e
    return out


def aggregate25(bars):
    buckets = {}
    for b in bars:
        key = b["t"] // 1500000
        if key not in buckets:
            buckets[key] = {"t": key * 1500000, "o": b["o"], "h": b["h"],
                            "l": b["l"], "c": b["c"], "v": b["v"]}
        else:
            d = buckets[key]
            d["h"] = max(d["h"], b["h"])
            d["l"] = min(d["l"], b["l"])
            d["c"] = b["c"]
            d["v"] += b["v"]
    return [buckets[k] for k in sorted(buckets)]


class Trend:
    def __init__(self, tbars):
        closes = [b["c"] for b in tbars]
        self.t_end = []
        self.c = closes
        self.ema = ema_series(closes, 21)
        tf_ms = tbars[1]["t"] - tbars[0]["t"] if len(tbars) > 1 else 300000
        for b in tbars:
            self.t_end.append(b["t"] + tf_ms)

    def at(self, bar_end_ms):
        lo, hi, ans = 0, len(self.t_end) - 1, None
        while lo <= hi:
            mid = (lo + hi) // 2
            if self.t_end[mid] <= bar_end_ms:
                ans = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if ans is None or ans >= len(self.ema) or self.ema[ans] is None:
            return None, None
        return self.c[ans], self.ema[ans]


def build_signals(bars, trend, vol_mult):
    n = len(bars)
    highs = [b["h"] for b in bars]
    lows = [b["l"] for b in bars]
    closes = [b["c"] for b in bars]
    vols = [b["v"] for b in bars]
    atr = atr_series(highs, lows, closes, 14)
    rsi = rsi_series(closes, 14)
    up, dn = bb_series(closes, 20, 2.0)
    vsm = sma_series(vols, 20)
    sigs = [None] * n
    for i in range(40, n):
        a = atr[i]
        if not a or a / closes[i] * 100 < MIN_ATR_PCT:
            continue
        if up[i] is None or vsm[i] is None or vols[i] < vol_mult * vsm[i]:
            continue
        hi5 = max(highs[i - 5:i])
        lo5 = min(lows[i - 5:i])
        broke_up = closes[i] > up[i] or closes[i] > hi5
        broke_dn = closes[i] < dn[i] or closes[i] < lo5
        if not broke_up and not broke_dn:
            continue
        tc, te = trend.at(bars[i]["t"] + 60000)
        if tc is None:
            continue
        r = rsi[i]
        if r is None:
            continue
        if tc > te and broke_up and 55 <= r <= 78:
            sigs[i] = "long"
        elif tc < te and broke_dn and 22 <= r <= 45:
            sigs[i] = "short"
    return sigs, atr


def replay(bars, sigs, atrs, rr_mult, sl_mult):
    trades = []
    pending = None
    pos = None
    n = len(bars)
    for i in range(40, n):
        b = bars[i]
        if pos is not None:
            fee_out = TAKER
            exit_px = None
            reason = None
            if pos["side"] == "long":
                if b["l"] <= pos["sl"]:
                    exit_px, reason = pos["sl"], "sl"
                elif b["h"] >= pos["tp"]:
                    exit_px, reason, fee_out = pos["tp"], "tp", MAKER
                elif pos["be"] is None and b["h"] - pos["entry"] >= BE_MULT * pos["sd"]:
                    pos["be"] = 1
                    pos["sl"] = pos["entry"] + BE_OFFSET * pos["entry"]
            else:
                if b["h"] >= pos["sl"]:
                    exit_px, reason = pos["sl"], "sl"
                elif b["l"] <= pos["tp"]:
                    exit_px, reason, fee_out = pos["tp"], "tp", MAKER
                elif pos["be"] is None and pos["entry"] - b["l"] >= BE_MULT * pos["sd"]:
                    pos["be"] = 1
                    pos["sl"] = pos["entry"] - BE_OFFSET * pos["entry"]
            if exit_px is None and i - pos["fi"] >= TIME_STOP_BARS:
                exit_px, reason, fee_out = b["c"], "time", MAKER
            if exit_px is not None:
                raw = (exit_px - pos["entry"]) if pos["side"] == "long" else (pos["entry"] - exit_px)
                fee = (pos["entry"] + exit_px) * (MAKER + fee_out)
                trades.append({"i": pos["i0"], "side": pos["side"],
                               "R": round((raw - fee) / pos["sd"], 4), "reason": reason,
                               "hold": i - pos["fi"], "t": bars[pos["i0"]]["t"]})
                pos = None
            continue
        if pending is not None:
            if b["l"] <= pending["px"] <= b["h"]:
                sd = pending["sd"]
                pos = {"side": pending["side"], "entry": pending["px"], "sd": sd,
                       "i0": pending["i0"], "fi": i, "be": None,
                       "sl": pending["px"] - sd if pending["side"] == "long" else pending["px"] + sd,
                       "tp": pending["px"] + rr_mult * sd if pending["side"] == "long" else pending["px"] - rr_mult * sd}
                pending = None
            elif i - pending["i0"] >= 2:
                pending = None
            continue
        s = sigs[i]
        if s and atrs[i]:
            px = b["c"]
            sl_pct = max(SL_MIN_PCT, min(SL_MAX_PCT, sl_mult * atrs[i] / px))
            pending = {"side": s, "px": px, "sd": sl_pct * px, "i0": i}
    return trades


def stats(trades):
    if not trades:
        return {"trades": 0, "sum_R": 0.0, "winrate": None, "pf": None, "maxdd_R": 0.0, "exits": {}}
    wins = [t["R"] for t in trades if t["R"] > 0]
    losses = [-t["R"] for t in trades if t["R"] <= 0]
    cum = peak = mdd = 0.0
    for t in trades:
        cum += t["R"]
        peak = max(peak, cum)
        mdd = max(mdd, peak - cum)
    reasons = {}
    for t in trades:
        reasons[t["reason"]] = reasons.get(t["reason"], 0) + 1
    return {"trades": len(trades), "sum_R": round(sum(t["R"] for t in trades), 2),
            "winrate": round(100.0 * len(wins) / len(trades), 1),
            "pf": round(sum(wins) / sum(losses), 2) if losses and sum(losses) > 0 else None,
            "maxdd_R": round(mdd, 2), "exits": reasons}


def run_window(wname, tf, days):
    t0 = time.time()
    per_pair = {}
    all_trades = []
    bars_1m = {}
    for sym in SYMBOLS:
        bars = fetch_bars(sym, tf, days)
        if tf == "1m":
            tbars = fetch_bars(sym, "5m", days)
            bars_1m[sym] = bars
        else:
            tbars = aggregate25(bars)
        if len(bars) < 60 or len(tbars) < 30:
            per_pair[sym] = {"trades": 0, "note": "мало истории"}
            continue
        trend = Trend(tbars)
        sigs, atrs = build_signals(bars, trend, BASE_VOL)
        trades = replay(bars, sigs, atrs, BASE_RR, BASE_SL)
        for t in trades:
            t["symbol"] = sym
        all_trades.extend(trades)
        per_pair[sym] = stats(trades)
        log(f"{wname} {sym}: {len(trades)} trades, sumR={per_pair[sym].get('sum_R')} ({time.time() - t0:.0f}s)")

    total = stats(all_trades)
    total["usd_proxy"] = round(total["sum_R"] * 10.0, 1)

    by_hour = {}
    for t in all_trades:
        h = datetime.fromtimestamp(t["t"] / 1000, tz=timezone.utc).hour
        d = by_hour.setdefault(str(h), {"n": 0, "sum_R": 0.0})
        d["n"] += 1
        d["sum_R"] = round(d["sum_R"] + t["R"], 2)

    months = {}
    for t in all_trades:
        key = datetime.fromtimestamp(t["t"] / 1000, tz=timezone.utc).strftime("%Y-%m")
        d = months.setdefault(key, {"n": 0, "sum_R": 0.0})
        d["n"] += 1
        d["sum_R"] = round(d["sum_R"] + t["R"], 2)

    sweep = []
    if wname == "30d":
        for rr in [2.0, 2.5, 3.0]:
            for vm in [1.5, 1.8, 2.2]:
                for sm in [1.2, 1.5]:
                    all_tr = []
                    for sym, bars in bars_1m.items():
                        tbars = fetch_bars(sym, "5m", 30)
                        if len(bars) < 60 or len(tbars) < 30:
                            continue
                        trend = Trend(tbars)
                        sigs, atrs = build_signals(bars, trend, vm)
                        all_tr.extend(replay(bars, sigs, atrs, rr, sm))
                    st = stats(all_tr)
                    sweep.append({"rr": rr, "vol": vm, "sl_mult": sm, "trades": st["trades"],
                                  "sum_R": st["sum_R"], "winrate": st["winrate"], "maxdd_R": st["maxdd_R"]})
                    log(f"sweep rr={rr} vol={vm} sl={sm}: n={st['trades']} sumR={st['sum_R']}")

    part = {"window": wname, "tf": tf, "total": total, "pairs": per_pair,
            "by_hour": by_hour, "months": months, "sweep": sweep,
            "generated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, f"bt_part_{wname}.json"), "w") as f:
        json.dump(part, f, ensure_ascii=False)
    log(f"window {wname} done in {time.time() - t0:.0f}s: n={total['trades']} sumR={total['sum_R']} wr={total['winrate']}")


if __name__ == "__main__":
    spec = os.environ.get("BT_WINDOW", "")
    if not spec:
        raise SystemExit("BT_WINDOW env required, e.g. 30d,1m,30")
    wname, tf, days = spec.split(",")
    run_window(wname.strip(), tf.strip(), int(days))
