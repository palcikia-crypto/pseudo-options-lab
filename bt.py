#!/usr/bin/env python3
"""BT - исторический прогон правил ТЗ «псевдо-опционы» по окнам 7d/30d/180d/365d.

Окна 7d и 30d: точный 1m-режим (сигналы 1m, тренд 5m EMA21) как в live-движке.
Окна 180d и 365d: 5m-режим (сигналы 5m, тренд 25m EMA21) - проверка устойчивости
правил на другом темпе; тайм-стоп = 20 баров сигнального ТФ.

Честно НЕ моделируется (учитывать при чтении отчёта):
- OBI-фильтр стакана >= 1.2 (исторических стаканов нет) - в реале часть сигналов отсеется;
- глобальный лимит 4 позиции и дневной стоп-аут -4% (пары считаются независимо);
- исполнение по живому стакану: вход = close сигнального бара (мейкер).

Комиссии как в live: вход мейкер 0.02%, SL тейкер 0.05%, TP/безубыток/тайм-стоп мейкер 0.02%.
Результат в R (риск = 1 SL); в долларах прокси: 1R = 1% баланса = ~10$ при старте $1000.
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
WINDOWS = [("7d", "1m", 7), ("30d", "1m", 30), ("180d", "5m", 180), ("365d", "5m", 365)]
MAKER, TAKER = 0.0002, 0.0005
MIN_ATR_PCT = 0.12
SL_MIN_PCT, SL_MAX_PCT = 0.0015, 0.006
BE_MULT, BE_OFFSET = 1.2, 0.0006
TIME_STOP_BARS = 20
BASE_RR, BASE_VOL, BASE_SL = 2.5, 1.8, 1.5
RR_GRID = [2.0, 2.5, 3.0]
VOL_GRID = [1.5, 1.8, 2.2]
SL_GRID = [1.2, 1.5]
RISK_USD0 = 10.0  # 1R в долларах при балансе $1000 (не компаундируем)


def log(msg):
    print(f"[bt {datetime.now(timezone.utc).strftime('%H:%M:%S')}] {msg}", flush=True)


def http_json(url, retries=3, timeout=20):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 pseudo-opt-bt/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            if i == retries - 1:
                log(f"http FAIL {url[:90]}: {type(e).__name__}: {e}")
            time.sleep(0.6 * (i + 1))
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
        time.sleep(0.04)
    bars = [out[k] for k in sorted(out)]
    try:
        with open(path, "w") as f:
            json.dump(bars, f)
    except Exception:
        pass
    log(f"fetch {symbol} {interval} {days}d: {len(bars)} bars")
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
    """5m бары -> 25m бары (тренд-ТФ для 5m-режима)."""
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
    """Тренд-ТФ: close/EMA21 последнего ЗАКРЫТОГО тренд-бара на момент бара сигнала."""

    def __init__(self, tbars):
        closes = [b["c"] for b in tbars]
        ema = ema_series(closes, 21)
        self.t_end = [b["t"] + (60000 if len(tbars) and False else 0) for b in tbars]
        tf_ms = tbars[1]["t"] - tbars[0]["t"] if len(tbars) > 1 else 300000
        self.t_end = [b["t"] + tf_ms for b in tbars]
        self.c = closes
        self.ema = ema
        self.tf_ms = tf_ms

    def at(self, bar_end_ms):
        """Последний тренд-бар, закрытый к моменту bar_end_ms."""
        lo, hi, ans = 0, len(self.t_end) - 1, None
        while lo <= hi:
            mid = (lo + hi) // 2
            if self.t_end[mid] <= bar_end_ms:
                ans = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if ans is None or self.ema[ans] is None:
            return None, None
        return self.c[ans], self.ema[ans]


def build_signals(bars, trend, vol_mult, sl_mult_unused):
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
                               "R": (raw - fee) / pos["sd"], "reason": reason,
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
        return {"trades": 0, "sum_R": 0.0, "winrate": None, "pf": None, "maxdd_R": 0.0}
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


def main():
    t0 = time.time()
    report = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "windows": {}, "sweep": [], "stability": {}, "by_hour": {}, "notes": [
                  "OBI-фильтр и лимит 4 позиции не смоделированы (см. докстринг)",
                  "180d/365d - сигналы на 5m, тренд 25m (устойчивость правил на другом темпе)",
                  "SL и TP в одной свече = засчитан SL (худший случай), как в live"]}

    bars_30d_1m = {}
    for wname, tf, days in WINDOWS:
        per_pair = {}
        all_trades = []
        for sym in SYMBOLS:
            bars = fetch_bars(sym, tf, days)
            if tf == "1m":
                tbars = fetch_bars(sym, "5m", days)
                if wname == "30d":
                    bars_30d_1m[sym] = bars
            else:
                tbars = aggregate25(bars)
            if len(bars) < 60 or len(tbars) < 30:
                per_pair[sym] = {"trades": 0, "note": "мало истории"}
                continue
            trend = Trend(tbars)
            sigs, atrs = build_signals(bars, trend, BASE_VOL, BASE_SL)
            trades = replay(bars, sigs, atrs, BASE_RR, BASE_SL)
            for t in trades:
                t["symbol"] = sym
            all_trades.extend(trades)
            per_pair[sym] = stats(trades)
        total = stats(all_trades)
        total["usd_proxy"] = round(total["sum_R"] * RISK_USD0, 1)
        report["windows"][wname] = {"tf": tf, "total": total, "pairs": per_pair}
        log(f"window {wname} ({tf}): trades={total.get('trades')} sumR={total.get('sum_R')} wr={total.get('winrate')}")

        by_hour = {}
        for t in all_trades:
            h = datetime.fromtimestamp(t["t"] / 1000, tz=timezone.utc).hour
            d = by_hour.setdefault(h, {"n": 0, "sum_R": 0.0})
            d["n"] += 1
            d["sum_R"] += t["R"]
        report["by_hour"][wname] = {str(h): {"n": d["n"], "sum_R": round(d["sum_R"], 2)}
                                    for h, d in sorted(by_hour.items())}

        if wname == "365d":
            months = {}
            for t in all_trades:
                key = datetime.fromtimestamp(t["t"] / 1000, tz=timezone.utc).strftime("%Y-%m")
                d = months.setdefault(key, {"n": 0, "sum_R": 0.0})
                d["n"] += 1
                d["sum_R"] += t["R"]
            report["months_365d"] = {k: {"n": d["n"], "sum_R": round(d["sum_R"], 2)}
                                     for k, d in sorted(months.items())}

    # устойчивость по парам: в скольких окнах sum_R > 0
    stab = {}
    for sym in SYMBOLS:
        wins = 0
        tot = 0.0
        ntr = 0
        for wname, _, _ in WINDOWS:
            ps = report["windows"][wname]["pairs"].get(sym, {})
            if ps.get("trades"):
                tot += ps["sum_R"]
                ntr += ps["trades"]
                if ps["sum_R"] > 0:
                    wins += 1
        stab[sym] = {"pos_windows": wins, "of": 4, "sum_R": round(tot, 2), "trades": ntr,
                     "verdict": ("GRAIL" if wins == 4 and ntr >= 10 else
                                 ("solid" if wins >= 3 else
                                  ("neutral" if wins == 2 else "KILL")))}
    report["stability"] = stab

    # sweep параметров на 30d (1m), метрики по всем парам вместе
    if bars_30d_1m:
        combos = [(rr, vm, sm) for rr in RR_GRID for vm in VOL_GRID for sm in SL_GRID]
        for rr, vm, sm in combos:
            all_tr = []
            for sym, bars in bars_30d_1m.items():
                tbars = fetch_bars(sym, "5m", 30)
                if len(bars) < 60 or len(tbars) < 30:
                    continue
                trend = Trend(tbars)
                sigs, atrs = build_signals(bars, trend, vm, sm)
                all_tr.extend(replay(bars, sigs, atrs, rr, sm))
            st = stats(all_tr)
            report["sweep"].append({"rr": rr, "vol": vm, "sl_mult": sm,
                                    "trades": st.get("trades", 0), "sum_R": st.get("sum_R"),
                                    "winrate": st.get("winrate"), "maxdd_R": st.get("maxdd_R")})
            log(f"sweep rr={rr} vol={vm} sl={sm}: trades={st.get('trades')} sumR={st.get('sum_R')}")

    # аудит издержек: join с costs.json (walk5, spread) -> кандидаты на исключение
    try:
        with open(os.path.join(RESULTS, "costs.json")) as f:
            costs = json.load(f)
        cj = {}
        for sym in SYMBOLS:
            c = costs.get(sym) if isinstance(costs, dict) else None
            if isinstance(c, dict):
                cj[sym] = {k: c.get(k) for k in ("spread_bps", "walk5_bps", "depth_top5_usd")
                           if c.get(k) is not None}
        if cj:
            report["costs_join"] = cj
    except Exception:
        pass

    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "bt_report.json"), "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    with open(os.path.join(RESULTS, "BT_REPORT.md"), "w") as f:
        f.write(render_md(report))
    log(f"done in {time.time() - t0:.0f}s")


def render_md(r):
    lines = ["# BT: псевдо-опционы, прогон по окнам", "",
             f"Сгенерировано: {r['generated']} UTC. 1R = риск сделки = 1% баланса (~10$ при $1000).", ""]
    lines.append("| Окно | ТФ | Сделок | Сумма R | Winrate | PF | MaxDD(R) | $ прокси |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for w, d in r["windows"].items():
        t = d["total"]
        lines.append(f"| {w} | {d['tf']} | {t.get('trades',0)} | {t.get('sum_R',0)} | "
                     f"{t.get('winrate') or '-'}% | {t.get('pf') or '-'} | {t.get('maxdd_R',0)} | {t.get('usd_proxy',0)}$ |")
    lines.append("")
    lines.append("## Устойчивость по парам (окна 7d/30d/180d/365d)")
    lines.append("")
    lines.append("| Пара | Положит. окон | Сумма R | Сделок | Вердикт |")
    lines.append("|---|---|---|---|---|")
    for sym, s in sorted(r["stability"].items(), key=lambda kv: -kv[1]["sum_R"]):
        lines.append(f"| {sym} | {s['pos_windows']}/{s['of']} | {s['sum_R']} | {s['trades']} | {s['verdict']} |")
    if "months_365d" in r:
        lines.append("")
        lines.append("## Помесячно (365d, все пары)")
        lines.append("")
        lines.append("| Месяц | Сделок | Сумма R |")
        lines.append("|---|---|---|")
        for m, d in r["months_365d"].items():
            lines.append(f"| {m} | {d['n']} | {d['sum_R']} |")
    lines.append("")
    lines.append("## Свип параметров (30d, 1m): rr x vol_mult x sl_mult")
    lines.append("")
    lines.append("| RR | Vol x | SL mult | Сделок | Сумма R | Winrate | MaxDD(R) |")
    lines.append("|---|---|---|---|---|---|---|")
    for s in r["sweep"]:
        lines.append(f"| {s['rr']} | {s['vol']} | {s['sl_mult']} | {s['trades']} | "
                     f"{s['sum_R']} | {s['winrate'] or '-'}% | {s['maxdd_R']} |")
    lines.append("")
    lines.append("Ограничения: OBI-фильтр и лимит 4 позиции не смоделированы; "
                 "180d/365d - сигналы на 5m (устойчивость темпа). Читай как направление, не как гарантию.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
