#!/usr/bin/env python3
"""Сборка финального отчёта из частей bt_part_*.json (после матрицы окон)."""
import json
import os
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
SYMBOLS = ["BTC_USDT", "ETH_USDT", "SOL_USDT", "XRP_USDT", "DOGE_USDT", "SUI_USDT",
           "AVAX_USDT", "LINK_USDT", "ADA_USDT", "BNB_USDT", "NEAR_USDT", "APT_USDT",
           "ARB_USDT", "OP_USDT", "PEPE_USDT"]
ORDER = ["7d", "30d", "180d", "365d"]


def main():
    parts = {}
    for w in ORDER:
        p = os.path.join(RESULTS, f"bt_part_{w}.json")
        if os.path.exists(p):
            with open(p) as f:
                parts[w] = json.load(f)

    report = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "windows": {}, "stability": {}, "by_hour": {}, "sweep": [], "notes": [
                  "OBI-фильтр и лимит 4 позиции не смоделированы",
                  "180d/365d - сигналы на 5m, тренд 25m (устойчивость правил на другом темпе)",
                  "SL и TP в одной свече = засчитан SL (худший случай), как в live",
                  "1R = 1% баланса (~10$ при $1000, без компаунда)"]}

    for w in ORDER:
        if w in parts:
            report["windows"][w] = parts[w]

    for w, part in parts.items():
        for h, d in part.get("by_hour", {}).items():
            agg = report["by_hour"].setdefault(h, {"n": 0, "sum_R": 0.0})
            agg["n"] += d["n"]
            agg["sum_R"] = round(agg["sum_R"] + d["sum_R"], 2)
        for s in part.get("sweep", []):
            report["sweep"].append(s)

    stab = {}
    for sym in SYMBOLS:
        wins = 0
        tot = 0.0
        ntr = 0
        for w in ORDER:
            ps = parts.get(w, {}).get("pairs", {}).get(sym, {})
            if ps.get("trades"):
                tot += ps.get("sum_R", 0.0)
                ntr += ps["trades"]
                if ps.get("sum_R", 0) > 0:
                    wins += 1
        stab[sym] = {"pos_windows": wins, "of": len([w for w in ORDER if w in parts]),
                     "sum_R": round(tot, 2), "trades": ntr,
                     "verdict": ("GRAIL" if wins == len(parts) and ntr >= 10 else
                                 ("solid" if wins >= max(1, len(parts) - 1) else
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
    print("merged: " + ", ".join(parts.keys()))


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
    lines += ["", "## Свип параметров (30d, 1m)", "", "| RR | Vol x | SL mult | Сделок | Сумма R | Winrate | MaxDD(R) |", "|---|---|---|---|---|---|---|"]
    for s in sorted(r["sweep"], key=lambda s: -(s.get("sum_R") or 0)):
        lines.append(f"| {s['rr']} | {s['vol']} | {s['sl_mult']} | {s['trades']} | "
                     f"{s['sum_R']} | {s['winrate'] or '-'}% | {s['maxdd_R']} |")
    lines += ["", "## По часам UTC (все окна)", "", "| Час | Сделок | Сумма R |", "|---|---|---|"]
    for h, d in sorted(r["by_hour"].items(), key=lambda kv: int(kv[0])):
        lines.append(f"| {h}:00 | {d['n']} | {d['sum_R']} |")
    lines += ["", "Ограничения: OBI-фильтр и лимит 4 позиции не смоделированы; "
              "180d/365d - сигналы на 5m. Читай как направление, не как гарантию.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
