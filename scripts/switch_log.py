#!/usr/bin/env python3
"""Unified switch/action log for local models (choose-model.bat + router).

Appends human-readable lines to logs/model-switch.log:
  BEGIN ... serving_before=[port:model,...]
  END   ... exit=0 status=ok duration_s=... serving_after=[port:model,...]

CLI:
  switch_log.py begin --source bat --option 1
  switch_log.py end   --source bat --option 1 --exit-code 0
The router imports begin()/end() directly with source='router'.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs"
LOG_PATH = LOG_DIR / "model-switch.log"
ACTIVE_STATE_PATH = LOG_DIR / "active-model.json"
LOCK_DIR = LOG_DIR / ".model-switch.lock"

OPTIONS = {
    1: ("Swift IQ3_S + MTP 262K", "strata-qwen4/qwen4-swift-iq3s-262k"),
    2: ("Swift IQ3_S + MTP 524K", "strata-qwen4/qwen4-swift-iq3s-524k"),
    3: ("UD-IQ4_XS + DFlash2 262K", "strata-qwen4/qwen4-iq4xs-262k"),
    4: ("GSQ-RCO Q4_K_S + DFlash2 262K", "strata-qwen4/qwen4-gsq4ks-262k"),
    5: ("UD-Q4_K_XL + DFlash2 262K", "strata-qwen4/qwen4-q4kxl-262k"),
    6: ("Basalt v0.3.12 RadixArk NVFP4 262K", "basalt-qwen4/qwen4-basalt-coding"),
    7: ("Muse chat-fast Q4_K_XL 32K", "strata-muse/muse-q4kxl-32k"),
    8: ("Muse coding-fast Q4_K_XL 32K DFlash", "strata-muse/muse-q4kxl-32k"),
    9: ("Muse quality-q5 Q5_K_XL 32K", "strata-muse/muse-q5kxl-32k"),
    10: ("Muse long-context-q4 Q4_K_XL 262K", "strata-muse/muse-q4kxl-262k"),
    11: ("Muse long-context-q5 Q5_K_XL 131K", "strata-muse/muse-q5kxl-131k"),
    12: ("Muse q5-dflash-experimental 32K", "strata-muse/muse-q5kxl-32k"),
    24: ("Muse Strata chat Q4_K_XL 262K CPU vision", "strata-muse/muse-strata-q4kxl-262k"),
    25: ("Muse Strata vision Q4_K_XL 262K GPU vision", "strata-muse/muse-strata-q4kxl-vision-262k"),
    26: ("Muse Strata fast Q4_K_XL 64K GPU vision", "strata-muse/muse-strata-q4kxl-64k"),
    27: ("Muse Strata GSQ-RCO IQ3_S 262K GPU vision", "strata-muse/muse-strata-gsq-iq3s-262k"),
    13: ("NemoChonk Compact 128K + DMTP-5", "strata-nemochonk/nemochonk-compact-128k"),
    14: ("NemoChonk Compact 256K (MTP off)", "strata-nemochonk/nemochonk-compact-256k"),
    15: ("NemoChonk Compact 256K + DMTP-5", "strata-nemochonk/nemochonk-compact-256k-mtp"),
    16: ("NemoChonk llama.cpp UD-Q8_K_XL 32K", "llamacpp-nemochonk/nemochonk-q8kxl-32k"),
    17: ("Loyal 6GB 262K", "llamacpp-loyal/loyal-6gb"),
    19: ("Stop all local model servers", ""),
    23: ("NemoChonk GSQ-RCO IQ3_S 256K + DMTP-5", "strata-nemochonk/nemochonk-gsq-rco-iq3s-256k"),
    21: ("Fastest Qwen4 IQ4_XS + DFlash2 64K", "strata-qwen4/qwen4-fast-64k"),
    22: ("Fastest Qwen4 IQ4_XS + DFlash2 128K", "strata-qwen4/qwen4-fast-128k"),
}
PROBE_PORTS = (18099, 18098, 18097, 18096)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def serving_models() -> str:
    found = []
    for port in PROBE_PORTS:
        conn = None
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.6)
            conn.request("GET", "/v1/models", headers={"Authorization": "Bearer local"})
            resp = conn.getresponse()
            raw = resp.read()
            if resp.status == 200:
                data = json.loads(raw.decode("utf-8", "replace"))
                ids = [str(m.get("id", "")) for m in data.get("data", []) if isinstance(m, dict)]
                if ids:
                    found.append(f"{port}:{','.join(ids)}")
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    return ",".join(found) if found else "none"


def _pending_path(source: str) -> Path:
    return LOG_DIR / f".switch-pending-{source}.json"


def acquire_switch_lock(timeout: float = 900.0) -> bool:
    """Cross-process switch lock shared by choose-model.bat and the router."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + timeout
    while True:
        try:
            os.mkdir(LOCK_DIR)
            try:
                (LOCK_DIR / "owner").write_text(str(os.getpid()), encoding="utf-8")
            except Exception:
                pass
            return True
        except FileExistsError:
            try:
                age = time.time() - LOCK_DIR.stat().st_mtime
                if age > 1200:
                    shutil.rmtree(LOCK_DIR, ignore_errors=True)
                    continue
            except FileNotFoundError:
                continue
            except Exception:
                pass
            if time.time() >= deadline:
                return False
            time.sleep(0.5)


def release_switch_lock() -> None:
    shutil.rmtree(LOCK_DIR, ignore_errors=True)


def _append(line: str) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line.rstrip("\n") + "\n")


def ensure_log() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if not LOG_PATH.exists() or LOG_PATH.stat().st_size == 0:
            _append(f"{now_iso()} | INFO | switch log initialized | serving=[{serving_models()}]")
    except Exception:
        pass


def active_option() -> int | None:
    try:
        data = json.loads(ACTIVE_STATE_PATH.read_text(encoding="utf-8"))
        return int(data.get("option"))
    except Exception:
        return None


def _write_active_state(state: dict) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        ACTIVE_STATE_PATH.write_text(json.dumps({
            "option": int(state.get("option", -1)),
            "desc": state.get("desc", ""),
            "ref": state.get("ref", ""),
            "source": state.get("source", ""),
            "updated_iso": now_iso(),
        }), encoding="utf-8")
    except Exception:
        pass


def _clear_active_state() -> None:
    try:
        ACTIVE_STATE_PATH.unlink()
    except Exception:
        pass


def begin(source: str, option: int, profile: str = "") -> dict | None:
    try:
        opt = int(option)
    except Exception:
        return None
    if opt not in OPTIONS:
        return None
    ensure_log()
    desc, ref = OPTIONS[opt]
    before = serving_models()
    state = {
        "source": source,
        "option": opt,
        "desc": desc,
        "ref": ref,
        "profile": profile,
        "started": time.time(),
        "started_iso": now_iso(),
        "serving_before": before,
    }
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    _pending_path(source).write_text(json.dumps(state), encoding="utf-8")
    prof = f" | profile={profile}" if profile else ""
    _append(f"{state['started_iso']} | BEGIN | source={source} | option={opt} | desc={desc} | ref={ref}{prof} | serving_before=[{before}]")
    return state


def end(source: str, option: int | str, exit_code: int = 0, status: str = "", note: str = "") -> None:
    try:
        opt = int(option)
    except Exception:
        return
    if opt not in OPTIONS:
        return
    pfile = _pending_path(source)
    try:
        state = json.loads(pfile.read_text(encoding="utf-8"))
    except Exception:
        state = None
    if state is None:
        return
    duration = None
    before = "unknown"
    desc = OPTIONS.get(opt, ("", ""))[0]
    ref = OPTIONS.get(opt, ("", ""))[1]
    if state:
        duration = max(0.0, time.time() - float(state.get("started", time.time())))
        before = state.get("serving_before", "unknown")
        desc = state.get("desc", desc)
        ref = state.get("ref", ref)
        try:
            pfile.unlink()
        except Exception:
            pass
    after = serving_models()
    ok = exit_code == 0
    status_text = status or ("ok" if ok else "failed")
    dur = f"{duration:.2f}" if duration is not None else "na"
    note_text = f" | note={note}" if note else ""
    if ok:
        if opt == 19:
            _clear_active_state()
        else:
            _write_active_state({"option": opt, "desc": desc, "ref": ref, "source": source})
    else:
        _clear_active_state()
    _append(
        f"{now_iso()} | END | source={source} | option={opt} | desc={desc} | ref={ref} | "
        f"exit={exit_code} | status={status_text} | duration_s={dur} | "
        f"serving_before=[{before}] | serving_after=[{after}]{note_text}"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Log local model switch events to logs/model-switch.log")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("begin")
    b.add_argument("--source", required=True)
    b.add_argument("--option", required=True)
    b.add_argument("--profile", default="")
    e = sub.add_parser("end")
    e.add_argument("--source", required=True)
    e.add_argument("--option", required=True)
    e.add_argument("--exit-code", type=int, default=0)
    e.add_argument("--status", default="")
    e.add_argument("--note", default="")
    lk = sub.add_parser("lock")
    lk.add_argument("--timeout", type=float, default=900.0)
    sub.add_parser("unlock")
    args = ap.parse_args()
    if args.cmd == "begin":
        begin(args.source, args.option, profile=args.profile)
    elif args.cmd == "end":
        end(args.source, args.option, exit_code=args.exit_code, status=args.status, note=args.note)
    elif args.cmd == "lock":
        return 0 if acquire_switch_lock(args.timeout) else 1
    elif args.cmd == "unlock":
        release_switch_lock()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
