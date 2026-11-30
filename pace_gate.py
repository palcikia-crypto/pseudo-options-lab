#!/usr/bin/env python3
"""Гейт такта: пропускаем прогон, если предыдущий старт движка был меньше ~4 минут назад.
Иначе досыпаем до 5-минутного слота. Пишет go=1/0 в GITHUB_OUTPUT."""
import json
import os
import time

wait = 0.0
try:
    s = json.load(open("results/state.json"))
    wait = 300.0 - (time.time() * 1000 - s.get("last_run_ms", 0)) / 1000.0
except Exception:
    pass
wait = max(0.0, min(wait, 240.0))

go = 1
if wait > 45:
    go = 0
    print(f"cadence covered (next engine slot in {wait:.0f}s), skipping engine", flush=True)
else:
    if wait > 0:
        print(f"pacing: sleep {wait:.0f}s to keep 5-min cadence", flush=True)
        time.sleep(wait)
    print("go", flush=True)

out = os.environ.get("GITHUB_OUTPUT")
if out:
    with open(out, "a") as f:
        f.write(f"go={go}\n")
