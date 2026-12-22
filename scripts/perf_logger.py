#!/usr/bin/env python3
"""Per-second local GPU/model performance logger.

Runs continuously in the background (single instance via a file lock) and
appends one CSV row per second to logs/model-perf-1s-YYYYMMDD.csv:
timestamp, active_profile, serving_port, serving_model, GPU util/mem-util,
VRAM used/free MiB, power W, temperature C, graphics/memory clocks MHz.

Started automatically by local_model_router.py and choose-model.bat; safe to
start multiple times (the lock keeps one sampler running).
"""
from __future__ import annotations

import csv
import http.client
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs"
LOCK_PATH = LOG_DIR / "perf-logger.lock"
ERR_LOG = LOG_DIR / "perf-logger.err.log"
PROBE_PORTS = (18099, 18098, 18097, 18096)
CSV_HEADER = [
    "timestamp", "active_profile", "serving_port", "serving_model",
    "gpu_util_pct", "gpu_mem_util_pct", "vram_used_mib", "vram_free_mib",
    "power_w", "temp_c", "gpu_clock_mhz", "mem_clock_mhz",
]
_LOCK_FILE = None


def acquire_single_instance() -> bool:
    global _LOCK_FILE
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    _LOCK_FILE = open(LOCK_PATH, "a+b")
    try:
        _LOCK_FILE.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(_LOCK_FILE.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(_LOCK_FILE.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except Exception:
        _LOCK_FILE.close()
        _LOCK_FILE = None
        return False


def log_error(msg: str) -> None:
    try:
        with open(ERR_LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().astimezone().isoformat(timespec='seconds')} {msg}\n")
    except Exception:
        pass


def query_models(port: int) -> str:
    conn = None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.4)
        conn.request("GET", "/v1/models", headers={"Authorization": "Bearer local"})
        resp = conn.getresponse()
        raw = resp.read()
        if resp.status == 200:
            data = json.loads(raw.decode("utf-8", "replace"))
            ids = [str(m.get("id", "")) for m in data.get("data", []) if isinstance(m, dict)]
            return ",".join(ids)
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return ""


def router_health() -> dict:
    conn = None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 18095, timeout=0.4)
        conn.request("GET", "/health")
        resp = conn.getresponse()
        raw = resp.read()
        if resp.status == 200:
            return json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return {}


def detect_serving() -> tuple[str, str, str]:
    health = router_health()
    active = str(health.get("active") or "")
    router_port = health.get("backend_port")
    ports: list[int] = []
    if router_port:
        try:
            ports.append(int(router_port))
        except Exception:
            pass
    for p in PROBE_PORTS:
        if p not in ports:
            ports.append(p)
    serving_port = ""
    serving_model = ""
    for port in ports:
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.2)
            s.close()
        except Exception:
            continue
        models = query_models(port)
        if models:
            serving_port = str(port)
            serving_model = models
            break
    return active, serving_port, serving_model


def sample_gpu() -> list[str]:
    props = "utilization.gpu,utilization.memory,memory.used,memory.free,power.draw,temperature.gpu,clocks.current.graphics,clocks.current.memory"
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=" + props, "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=2.5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode != 0:
            return [""] * 8
        line = (res.stdout or "").strip().splitlines()[0]
        vals = [v.strip() for v in line.split(",")]
        while len(vals) < 8:
            vals.append("")
        return vals[:8]
    except Exception:
        return [""] * 8


def write_row(values: list[str]) -> None:
    day = datetime.now().strftime("%Y%m%d")
    path = LOG_DIR / f"model-perf-1s-{day}.csv"
    is_new = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if is_new:
            w.writerow(CSV_HEADER)
        w.writerow(values)
        f.flush()


def main() -> int:
    if not acquire_single_instance():
        return 0
    while True:
        tick_start = time.time()
        ts = datetime.now().astimezone().isoformat(timespec="seconds")
        try:
            active, port, model = detect_serving()
            g = sample_gpu()
            row = [ts, active, port, model, g[0], g[1], g[2], g[3], g[4], g[5], g[6], g[7]]
            write_row(row)
        except Exception as exc:
            log_error(f"sample error: {exc}")
        next_tick = int(tick_start) + 1
        time.sleep(max(0.0, next_tick - time.time()))


if __name__ == "__main__":
    sys.exit(main())
