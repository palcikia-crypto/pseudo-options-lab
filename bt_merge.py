#!/usr/bin/env python3
"""Сборка финального отчёта из частей bt_part_*.json (после матрицы)."""
import json
import os
import glob
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
ART = os.path.join(HERE, "artifacts")
SYMBOLS = ["BTC_USDT", "ETH_USDT", "SOL_USDT", "XRP_USDT", "DOGE_USDT", "SUI_USDT",
           "AVAX_USDT", "LINK_USDT", "ADA_USDT", "BNB_USDT", "NEAR_USDT", "APT_USDT",
           "ARB_USDT", "OP_USDT", "PEPE_USDT"]
ORDER = ["7d", "30d", "180d", "365d"]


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


def load_parts():
    parts = []
    for d in (RESULTS, ART):
        for fp in glob.glob(os.path.join(d, "**", "bt_part_*.json"), recursive=True):
            try:
                with open(fp) as f:
                    parts.append(json.load(f))
            except Exception:
                pass
    parts.sort(key=lambda p: (p.get("window", ""), p.get("sub", 0)))
    return parts


def main():
    parts = load_parts()
    if not parts:
        raise SystemExit("no bt_part files found")

    windows = {}
    for p in parts:
        w = p["window"]
        windows.setdefault(w, []).append(p)

    report = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "windows": {}, "stability": {}, "by_hour": {}, "sweep": [], "notes": [
                  "OBI-фильтр и лимит 4 позиции не смоделированы",
                  "180d/365d - сигналы на 5m, тренд 25m (устойчивость правил на другом темпе)",
                  "SL и TP в одной свече = засчитан SL (худший случай), как в live",
                  "окна собираются из независимых под-отрезков (небольшой пограничный эффект)",
                  "1R = 1% баланса (~10$ при $1000, без компаунда)"]}

    per_window_trades = {}
    for w in ORDER:
        if w not in windows:
            continue
        plist = windows[w]
        tf = plist[0].get("tf")
        all_trades = []
        for p in plist:
            for sym, side, R, reason, t in p.get("trades", []):
                all_trades.append({"symbol": sym, "side": side, "R": R, "reason": reason, "t": t})
        per_window_trades[w] = all_trades
        total = stats(all_trades)
        total["usd_proxy"] = round(total["sum_R"] * 10.0, 1)
        pairs = {}
        for sym in SYMBOLS:
            pt = [t for t in all_trades if t["symbol"] == sym]
            if pt:
                pairs[sym] = stats(pt)
        months = {}
        for t in all_trades:
            key = datetime.fromtimestamp(t["t"] / 1000, tz=timezone.utc).strftime("%Y-%m")
            d = months.setdefault(key, {"n": 0, "sum_R": 0.0})
            d["n"] += 1
            d["sum_R"] = round(d["sum_R"] + t["R"], 2)
        report["windows"][w] = {"tf": tf, "parts": len(plist), "total": total,
                                "pairs": pairs, "months": months}
        for p in plist:
            report["sweep"].extend(p.get("sweep", []))

    by_hour = {}
    for w, trades in per_window_trades.items():
        for t in trades:
            h = datetime.fromtimestamp(t["t"] / 1000, tz=timezone.utc).hour
            d = by_hour.setdefault(str(h), {"n": 0, "sum_R": 0.0})
            d["n"] += 1
            d["sum_R"] = round(d["sum_R"] + t["R"], 2)
    report["by_hour"] = by_hour

    stab = {}
    for sym in SYMBOLS:
        wins = 0
        tot = 0.0
        ntr = 0
        for w in ORDER:
            ps = report["windows"].get(w, {}).get("pairs", {}).get(sym)
            if ps and ps.get("trades"):
                tot += ps["sum_R"]
                ntr += ps["trades"]
                if ps["sum_R"] > 0:
                    wins += 1
        nwin = len(report["windows"])
        stab[sym] = {"pos_windows": wins, "of": nwin, "sum_R": round(tot, 2), "trades": ntr,
                     "verdict": ("GRAIL" if nwin >= 3 and wins == nwin and ntr >= 10 else
                                 ("solid" if wins >= max(1, nwin - 1) else
                                  ("neutral" if wins >= 2 else "KILL")))}
    report["stability"] = stab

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

    with open(os.path.join(RESULTS, "bt_report.json"), "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    with open(os.path.join(RESULTS, "BT_REPORT.md"), "w") as f:
        f.write(render_md(report))
    print("merged windows: " + ", ".join(report["windows"].keys()))


def render_md(r):
    lines = ["# BT: псевдо-опционы, прогон по окнам", "",
             f"Сгенерировано: {r['generated']} UTC", "",
             "| Окно | ТФ | Сделок | Сумма R | Winrate | PF | MaxDD(R) | $ прокси |",
             "|---|---|---|---|---|---|---|---|"]
    for w, d in r["windows"].items():
        t = d.get("total", {})
        lines.append(f"| {w} | {d.get('tf')} | {t.get('trades',0)} | {t.get('sum_R',0)} | "
                     f"{t.get('winrate') or '-'}% | {t.get('pf') or '-'} | {t.get('maxdd_R',0)} | "
                     f"{t.get('usd_proxy',0)}$ |")
    lines += ["", "## Помесячно (365d)", "", "| Месяц | Сделок | Сумма R |", "|---|---|---|"]
    for m, d in sorted(r["windows"].get("365d", {}).get("months", {}).items()):
        lines.append(f"| {m} | {d['n']} | {d['sum_R']} |")
    lines += ["", "## Устойчивость по парам", "", "| Пара | Положит. окон | Сумма R | Сделок | Вердикт |", "|---|---|---|---|---|"]
    for sym, s in sorted(r["stability"].items(), key=lambda kv: -kv[1]["sum_R"]):
        lines.append(f"| {sym} | {s['pos_windows']}/{s['of']} | {s['sum_R']} | {s['trades']} | {s['verdict']} |")
    lines += ["", "## Свип параметров (30d, 1m), отсортировано по сумме R", "", "| RR | Vol x | SL mult | Сделок | Сумма R | Winrate | MaxDD(R) |", "|---|---|---|---|---|---|---|"]
    for s in sorted(r["sweep"], key=lambda s: -(s.get("sum_R") or 0)):
        lines.append(f"| {s['rr']} | {s['vol']} | {s['sl_mult']} | {s['trades']} | "
                     f"{s['sum_R']} | {s['winrate'] or '-'}% | {s['maxdd_R']} |")
    lines += ["", "## По часам UTC (все окна)", "", "| Час | Сделок | Сумма R |", "|---|---|---|"]
    for h, d in sorted(r["by_hour"].items(), key=lambda kv: int(kv[0])):
        lines.append(f"| {h}:00 | {d['n']} | {d['sum_R']} |")
    lines += ["", "Ограничения: " + "; ".join(r["notes"]), ""]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
