#!/usr/bin/env python3
"""Выдержка такта и выключатель цепочки самозапуска.
exit 0  - цепочка продолжается (делаем dispatch)
exit 3  - loop.json enabled=false, цепочка останавливается."""
import json
import sys
import time

wait = 0.0
try:
    s = json.load(open("results/state.json"))
    wait = 300.0 - (time.time() * 1000 - s.get("last_run_ms", 0)) / 1000.0
except Exception:
    pass
wait = max(0.0, min(wait, 240.0))
print(f"pacing: sleep {wait:.0f}s to keep 5-min cadence", flush=True)
time.sleep(wait)

enabled = True
try:
    enabled = json.load(open("results/loop.json")).get("enabled", True)
except Exception:
    pass
print("LOOP_ENABLED" if enabled else "LOOP_DISABLED")
sys.exit(0 if enabled else 3)
