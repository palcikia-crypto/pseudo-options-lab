#!/usr/bin/env python3
"""Запуск следующего прогона воркера через dispatch API. Результат в results/chain.log.
Выключатель: results/loop.json enabled=false.
Бонус: если results/bt_report.json ещё нет в репо И нет активного прогона bt - dispatch bt.yml."""
import json
import os
import urllib.request

API = "https://api.github.com/repos/palcikia-crypto/pseudo-options-lab/actions"

def hdr(tok):
    return {"Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "Authorization": "Bearer " + tok,
            "User-Agent": "pseudo-opt-lab-chain"}

enabled = True
try:
    enabled = json.load(open("results/loop.json")).get("enabled", True)
except Exception:
    pass

lines = []
tok = os.environ.get("GH_TOKEN", "")
if not enabled:
    lines.append("chain disabled (loop.json enabled=false)")
elif not tok:
    lines.append("dispatch ERR: no GH_TOKEN in env")
else:
    req = urllib.request.Request(API + "/workflows/worker.yml/dispatches",
        data=json.dumps({"ref": "main"}).encode(), headers=hdr(tok), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            lines.append(f"dispatch worker http={r.status} OK")
    except Exception as e:
        body = ""
        try:
            body = e.read().decode()[:200]
        except Exception:
            pass
        lines.append(f"dispatch worker ERR {type(e).__name__}: {e} {body}")

    if not os.path.exists("results/bt_report.json"):
        busy = False
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    API + "/workflows/bt.yml/runs?per_page=10", headers=hdr(tok)), timeout=30) as r3:
                data = json.loads(r3.read().decode())
            for run in data.get("workflow_runs", []):
                if run.get("status") in ("in_progress", "queued", "waiting"):
                    busy = True
                    break
        except Exception as e:
            lines.append(f"bt status ERR {type(e).__name__}: {e}")
        if busy:
            lines.append("bt already running/queued - skip")
        else:
            req2 = urllib.request.Request(API + "/workflows/bt.yml/dispatches",
                data=json.dumps({"ref": "main"}).encode(), headers=hdr(tok), method="POST")
            try:
                with urllib.request.urlopen(req2, timeout=30) as r2:
                    lines.append(f"dispatch bt http={r2.status} OK")
            except Exception as e:
                body = ""
                try:
                    body = e.read().decode()[:200]
                except Exception:
                    pass
                lines.append(f"dispatch bt ERR {type(e).__name__}: {e} {body}")
    else:
        lines.append("bt report exists - skip")

os.makedirs("results", exist_ok=True)
with open("results/chain.log", "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines), flush=True)
