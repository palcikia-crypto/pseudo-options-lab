#!/usr/bin/env python3
"""Выдержка 5-минутного такта + самозапуск следующего прогона через dispatch API.
Результат пишет в results/chain.log (видно в репо). Выключатель: results/loop.json enabled=false."""
import json
import os
import time
import urllib.request

# 1) выдержка такта относительно последнего старта движка
wait = 0.0
try:
    s = json.load(open("results/state.json"))
    wait = 300.0 - (time.time() * 1000 - s.get("last_run_ms", 0)) / 1000.0
except Exception:
    pass
wait = max(0.0, min(wait, 240.0))
print(f"pacing: sleep {wait:.0f}s to keep 5-min cadence", flush=True)
time.sleep(wait)

# 2) выключатель
enabled = True
try:
    enabled = json.load(open("results/loop.json")).get("enabled", True)
except Exception:
    pass

line = ""
if not enabled:
    line = "chain disabled (loop.json enabled=false)"
else:
    tok = os.environ.get("GH_TOKEN", "")
    if not tok:
        line = "dispatch ERR: no GH_TOKEN in env"
    else:
        req = urllib.request.Request(
            "https://api.github.com/repos/palcikia-crypto/pseudo-options-lab/actions/workflows/worker.yml/dispatches",
            data=json.dumps({"ref": "main"}).encode(),
            headers={"Accept": "application/vnd.github+json",
                     "Content-Type": "application/json",
                     "Authorization": "Bearer " + tok,
                     "User-Agent": "pseudo-opt-lab-chain"},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                line = f"dispatch http={r.status} OK"
        except Exception as e:
            body = ""
            try:
                body = e.read().decode()[:200]
            except Exception:
                pass
            line = f"dispatch ERR {type(e).__name__}: {e} {body}"

os.makedirs("results", exist_ok=True)
with open("results/chain.log", "w") as f:
    f.write(line + "\n")
print(line, flush=True)
