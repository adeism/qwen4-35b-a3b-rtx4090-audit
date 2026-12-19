#!/usr/bin/env python3
"""Swift-style multi-agent benchmark suite for Qwen4-35B-A3B (RTX 4090 audit).

Runs against any OpenAI-compatible local endpoint. All timing formulas match the
audit (scripts/bench-strata.py, scripts/t6-bench-basalt.py):

    prefill tok/s = prompt_tokens / t_first_token_any_kind
    decode  tok/s = (completion_tokens - 1) / (total_s - t_first_token_any_kind)
    ttft_ms       = t_first_token_any_kind * 1000

The first token of ANY kind (reasoning or content) marks the end of prefill.
Token counts come from the server's `usage` block. VRAM is total board usage
from `nvidia-smi --query-gpu=memory.used`; RAM is total minus available from
Win32 GlobalMemoryStatusEx (same definition as peak RAM used in
scripts/sample-resources.ps1). Resource peaks are sampled every 0.5 s in a
background thread for each request or concurrency wave.

Tests:
  A  Prose vs structured JSON Schema vs code, 32K and 128K context, 2 runs each
  B  Multi-agent concurrency 1 / 2 / 4 (short ~1K prompt and shared ~64K prefix)
  C  10-turn agentic prefix-cache loop (~64K growing to ~160K)
  D  Six-problem reasoning suite (temp 0.7, top_p 0.9, seed 42, thinking ON)
  E  Four-needle retrieval at ~350K and ~450K tokens (needs max-context >= 450K)

Every failure/OOM is recorded as status FAIL with the error and the last sampled
VRAM/RAM; nothing is fabricated. Results are written incrementally to JSON plus
a flat CSV summary.

Usage:
  python scripts/swift/bench_swift_suite.py \
      --url http://127.0.0.1:18099 \
      --model qwen4-35b-a3b-ud-iq4_xs \
      --engine-label "strata 0.2.33 engine 0.1.83 DFlash2 UD-IQ4_XS" \
      --config logs/swift/strata-dflash2-262k.json \
      --server-log logs/swift/strata-dflash2-262k-server.log \
      --engine-log logs/swift/strata-dflash2-262k-engine.log \
      --tests A,B,C,D \
      --out results/swift-2026-12/strata-0.1.83-dflash2-20261219.json
"""

from __future__ import annotations

import argparse
import concurrent.futures
import ctypes
import csv
import datetime as dt
import importlib.util
import json
import os
import pathlib
import random
import re
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
REAL_TEST_PATH = REPO / "scripts" / "real-test.py"

# Character/token ratio observed on this model with real-test.build_document
# (T4: 615,000 chars -> 119,926 prompt tokens).
CHARS_PER_TOKEN = 5.128

# Exact six-problem prompt and expected answers from scripts/t5-reasoning.py and
# scripts/ab-reasoning.py (audit 2026-12-07).
EXPECTED_SIX = {"A": 401, "B": 4, "C": 269, "D": 385, "E": 115, "F": 89}
SIX_PROBLEM_PROMPT = """Solve all six problems. Check your arithmetic before answering.
A) How many integers n with 1 <= n <= 1000 are divisible by 3 or by 5, but not by both?
B) What is the length of the longest strictly increasing subsequence of [3,1,4,1,5,9,2,6,5,3,5]?
C) Find the smallest positive integer n such that n mod 7 = 3, n mod 11 = 5, and n mod 13 = 9.
D) What is the sum of all integers n from 1 to 100 inclusive that have an odd number of positive divisors?
E) What is the sum of the decimal digits of 2^100?
F) How many ways are there to climb 10 stairs if each step is 1 or 2 stairs?
Reply with ONLY a JSON object: {"A": <int>, "B": <int>, "C": <int>, "D": <int>, "E": <int>, "F": <int>}"""

# JSON Schema used by Test A (prompt-only strict schema; validated client-side).
TEST_A_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "array",
    "minItems": 20,
    "maxItems": 20,
    "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["id", "region", "replicas", "cpu", "mem_gb", "tls", "tier"],
        "properties": {
            "id": {"type": "string", "pattern": "^svc-(0[1-9]|1[0-9]|20)$"},
            "region": {
                "type": "string",
                "enum": ["us-east", "us-west", "eu-central", "ap-southeast"],
            },
            "replicas": {"type": "integer", "minimum": 1, "maximum": 64},
            "cpu": {"type": "integer", "enum": [2, 4, 8, 16]},
            "mem_gb": {"type": "integer", "enum": [4, 8, 16, 32]},
            "tls": {"type": "boolean"},
            "tier": {"type": "string", "enum": ["gold", "silver", "bronze"]},
        },
    },
}

README_BASELINE = {
    "source": "README.md lines 197-202 (measured 2026-12-07; Strata q4-lite 0.1.74, UD-IQ4_XS 262144, vision on, MTP on)",
    "note": "Cross-config comparison only: baseline used Strata 0.1.74 + MTP; this run uses Strata 0.1.83 + DFlash2.",
    "reasoning_effort_high": {
        "correct": "6/6",
        "reasoning_tokens": 1783,
        "wall_s_range": [4.9, 5.4],
        "engine_decode_tok_s": 365,
    },
    "reasoning_effort_off": {
        "correct": "4/6 (C and E wrong)",
        "reasoning_tokens": 0,
        "wall_s_range": [1.3, 1.7],
        "engine_decode_tok_s_range": [341, 342],
    },
    "reasoning_effort_xhigh": {
        "correct": "6/6",
        "reasoning_tokens_range": [6046, 11760],
        "wall_s_range": [16.4, 32.2],
        "engine_decode_tok_s_range": [367, 369],
    },
    "other_reference": {
        "best_decode_128k_strata_mtp_262": 262.2,
        "best_decode_32k_llama_mtp_nmax4": 286.8,
        "t4_strata_dflash2_128k_decode": 263.0,
        "best_prefill_basalt_v0312_120k": 10758,
        "best_prefill_strata_t4_128k": 8219,
    },
}


# ----------------------------------------------------------------- utils


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def load_real_test():
    spec = importlib.util.spec_from_file_location("real_test", str(REAL_TEST_PATH))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


_rt = load_real_test()


def write_json(path: pathlib.Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def random_nonce() -> str:
    return "".join(random.choice("0123456789abcdef") for _ in range(12))


def slugify(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", text.strip()).strip("-")
    return s or "endpoint"


def api_url(base_url: str, path: str) -> str:
    b = base_url.rstrip("/")
    if b.endswith("/v1"):
        b = b[:-3]
    return b + path


def _ram_snapshot_mib() -> dict[str, float]:
    """Total/available physical RAM in MiB, matching sample-resources.ps1."""
    try:
        if os.name == "nt":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            if not ok:
                raise OSError("GlobalMemoryStatusEx failed")
            total = stat.ullTotalPhys / 1048576.0
            avail = stat.ullAvailPhys / 1048576.0
            return {"total_mib": total, "avail_mib": avail, "used_mib": total - avail}
        # Linux fallback (not the target machine, kept for portability).
        vals: dict[str, float] = {}
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                k, v = line.split(":", 1)
                if k in ("MemTotal", "MemAvailable"):
                    vals[k] = float(v.strip().split()[0]) / 1024.0
        total = vals.get("MemTotal", 0.0)
        avail = vals.get("MemAvailable", 0.0)
        return {"total_mib": total, "avail_mib": avail, "used_mib": total - avail}
    except Exception:
        return {"total_mib": 0.0, "avail_mib": 0.0, "used_mib": 0.0}


def _gpu_used_mib() -> float | None:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            timeout=5,
            text=True,
        )
        first = out.strip().splitlines()[0].strip()
        return float(first)
    except Exception:
        return None


def _gpu_full_query() -> dict[str, Any]:
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used,memory.free,driver_version",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=10,
            text=True,
        )
        parts = [p.strip() for p in out.strip().splitlines()[0].split(",")]
        return {
            "name": parts[0],
            "memory_total_mib": float(parts[1]),
            "memory_used_mib": float(parts[2]),
            "memory_free_mib": float(parts[3]),
            "driver_version": parts[4],
        }
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


class ResourceSampler(threading.Thread):
    """Background sampler for total board VRAM and system RAM used."""

    def __init__(self, interval_s: float = 0.5):
        super().__init__(daemon=True)
        self.interval_s = max(0.1, float(interval_s))
        self._stop_event = threading.Event()
        self.samples: list[dict[str, Any]] = []
        self._t0 = time.perf_counter()
        self.error: str | None = None

    def _sample(self) -> None:
        try:
            gpu = _gpu_used_mib()
            ram = _ram_snapshot_mib()
            self.samples.append(
                {
                    "t_s": round(time.perf_counter() - self._t0, 3),
                    "gpu_used_mib": gpu,
                    "ram_used_mib": ram["used_mib"],
                    "ram_avail_mib": ram["avail_mib"],
                    "ram_total_mib": ram["total_mib"],
                }
            )
        except Exception as exc:  # pragma: no cover - defensive
            self.error = f"{type(exc).__name__}: {exc}"

    def start(self) -> None:
        self._t0 = time.perf_counter()
        self._sample()  # synchronous baseline before the request starts
        super().start()

    def run(self) -> None:
        while not self._stop_event.wait(self.interval_s):
            self._sample()

    def stop(self) -> dict[str, Any]:
        if self.is_alive():
            self._stop_event.set()
            self.join(timeout=10)
        self._sample()  # final post-request observation
        return self.summary()

    def summary(self) -> dict[str, Any]:
        gpus = [s["gpu_used_mib"] for s in self.samples if s.get("gpu_used_mib") is not None]
        ram_used = [s["ram_used_mib"] for s in self.samples if s.get("ram_used_mib")]
        ram_avail = [s["ram_avail_mib"] for s in self.samples if s.get("ram_avail_mib")]
        ram_total = [s["ram_total_mib"] for s in self.samples if s.get("ram_total_mib")]
        out: dict[str, Any] = {
            "samples": len(self.samples),
            "sampling_interval_s": self.interval_s,
            "sampling_error": self.error,
        }
        if gpus:
            out.update(
                {
                    "gpu_start_mib": round(gpus[0], 1),
                    "gpu_end_mib": round(gpus[-1], 1),
                    "peak_vram_mib": round(max(gpus), 1),
                    "min_vram_mib": round(min(gpus), 1),
                }
            )
        else:
            out.update(
                {
                    "gpu_start_mib": None,
                    "gpu_end_mib": None,
                    "peak_vram_mib": None,
                    "min_vram_mib": None,
                }
            )
        if ram_used:
            out.update(
                {
                    "ram_total_gib": round(max(ram_total) / 1024.0, 2) if ram_total else None,
                    "ram_start_gib": round(ram_used[0] / 1024.0, 2),
                    "ram_end_gib": round(ram_used[-1] / 1024.0, 2),
                    "ram_peak_gib": round(max(ram_used) / 1024.0, 2),
                    "ram_min_avail_gib": round(min(ram_avail) / 1024.0, 2),
                }
            )
        else:
            out.update(
                {
                    "ram_total_gib": None,
                    "ram_start_gib": None,
                    "ram_end_gib": None,
                    "ram_peak_gib": None,
                    "ram_min_avail_gib": None,
                }
            )
        return out


class LogWatcher:
    """Reads only newly appended bytes from a log file."""

    def __init__(self, path: str | None):
        self.path = pathlib.Path(path) if path else None
        self.pos = 0
        if self.path and self.path.exists():
            self.pos = self.path.stat().st_size

    def read_new(self) -> str:
        if not self.path or not self.path.exists():
            return ""
        try:
            with open(self.path, "r", encoding="utf-8", errors="replace") as fh:
                fh.seek(self.pos)
                data = fh.read()
                self.pos = fh.tell()
            return data
        except Exception:
            return ""

    def tail(self, max_bytes: int = 6000) -> str:
        if not self.path or not self.path.exists():
            return ""
        try:
            data = self.path.read_bytes()
            return data[-max_bytes:].decode("utf-8", "replace")
        except Exception:
            return ""


ENGINE_PROMPT_RE = re.compile(
    r"strata serve: prompt\s+(\d+)\s+tokens\s*=\s*(\d+)\s+reused\s*\+\s*(\d+)\s+read"
    r"\s+in\s+([0-9.]+)\s+ms\s*\(([0-9.]+)\s+tok/s\),\s*(\d+)\s+generated\s+in\s+([0-9.]+)\s+ms"
    r"\s*\(([0-9.]+)\s+tok/s\),\s*drafts accepted\s+(\d+)\s+of\s+(\d+)"
)
SERVER_DONE_RE = re.compile(
    r"\[strata\] done:\s+(\d+)\s+tokens in\s+([0-9.]+)\s+s\s*\(([0-9.]+)\s+tok/s\)\s*\(([^)]*)\)"
)


def parse_engine_log(text: str) -> dict[str, Any]:
    matches = []
    for m in ENGINE_PROMPT_RE.finditer(text or ""):
        matches.append(
            {
                "prompt_tokens": int(m.group(1)),
                "reused": int(m.group(2)),
                "read": int(m.group(3)),
                "prompt_ms": float(m.group(4)),
                "prompt_tok_s": float(m.group(5)),
                "generated": int(m.group(6)),
                "decode_ms": float(m.group(7)),
                "decode_tok_s": float(m.group(8)),
                "drafts_accepted": int(m.group(9)),
                "drafts_offered": int(m.group(10)),
            }
        )
    done = [
        {
            "tokens": int(m.group(1)),
            "wall_s": float(m.group(2)),
            "tok_s": float(m.group(3)),
            "finish": m.group(4).strip(),
        }
        for m in SERVER_DONE_RE.finditer(text or "")
    ]
    return {"prompt_matches": matches, "done_matches": done}


# ----------------------------------------------------------------- HTTP


def get_json(url: str, api_key: str = "", timeout: float = 10.0) -> Any:
    req = urllib.request.Request(url)
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def stream_chat(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    api_key: str = "",
    timeout: float = 1800.0,
    max_tokens: int = 800,
    temperature: float | None = 0.7,
    top_p: float | None = 0.9,
    seed: int | None = 42,
    reasoning_effort: str | None = None,
    reasoning_budget_tokens: int | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if temperature is not None:
        payload["temperature"] = temperature
    if top_p is not None:
        payload["top_p"] = top_p
    if seed is not None:
        payload["seed"] = seed
    if reasoning_effort is not None:
        payload["reasoning_effort"] = reasoning_effort
    if reasoning_budget_tokens:
        payload["reasoning_budget_tokens"] = reasoning_budget_tokens
    if extra:
        payload.update(extra)

    req = urllib.request.Request(
        api_url(base_url, "/v1/chat/completions"),
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
    )
    req.add_header("Content-Type", "application/json")
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")

    t0 = time.perf_counter()
    first_any: float | None = None
    first_content: float | None = None
    first_reasoning: float | None = None
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    usage: dict[str, Any] = {}
    timings: dict[str, Any] = {}
    finish_reason: str | None = None
    chunks = 0
    error: str | None = None
    http_status: int | None = None

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            http_status = resp.status
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data_s = line[5:].strip()
                if data_s == "[DONE]":
                    break
                try:
                    obj = json.loads(data_s)
                except json.JSONDecodeError:
                    continue
                chunks += 1
                stamp = time.perf_counter() - t0
                if obj.get("usage"):
                    usage = obj["usage"]
                if obj.get("timings"):
                    timings = obj["timings"]
                for choice in obj.get("choices") or []:
                    if choice.get("finish_reason"):
                        finish_reason = choice.get("finish_reason")
                    delta = choice.get("delta") or {}
                    piece = delta.get("content") or ""
                    think = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if (piece or think) and first_any is None:
                        first_any = stamp
                    if piece:
                        if first_content is None:
                            first_content = stamp
                        content_parts.append(piece)
                    if think:
                        if first_reasoning is None:
                            first_reasoning = stamp
                        reasoning_parts.append(think)
    except urllib.error.HTTPError as exc:
        http_status = exc.code
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        error = f"HTTP {exc.code}: {body[:2000]}"
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"

    total_s = time.perf_counter() - t0
    content = "".join(content_parts)
    reasoning = "".join(reasoning_parts)

    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    if prompt_tokens is None:
        prompt_tokens = timings.get("prompt_n")
    if completion_tokens is None:
        completion_tokens = timings.get("predicted_n")

    ptoks = int(prompt_tokens) if isinstance(prompt_tokens, (int, float)) else None
    ctoks = int(completion_tokens) if isinstance(completion_tokens, (int, float)) else None

    pdetails = usage.get("prompt_tokens_details") or {}
    cdetails = usage.get("completion_tokens_details") or {}
    cached_tokens = pdetails.get("cached_tokens")
    if cached_tokens is None:
        cached_tokens = usage.get("cached_tokens", usage.get("prompt_cache_hit_tokens"))
    reasoning_tokens = cdetails.get("reasoning_tokens")
    if reasoning_tokens is None:
        reasoning_tokens = usage.get("reasoning_tokens")

    ttft_s = first_any
    prefill = (ptoks / ttft_s) if (ptoks and ttft_s and ttft_s > 0) else None
    decode = (
        (ctoks - 1) / (total_s - ttft_s)
        if (ctoks is not None and ctoks > 1 and ttft_s is not None and total_s > ttft_s)
        else None
    )
    status = "OK" if error is None and (ctoks is not None or content or reasoning) else "FAIL"
    if error is None and ctoks is None and not content and not reasoning:
        error = "empty response and no usage tokens"

    return {
        "status": status,
        "error": error,
        "http_status": http_status,
        "prompt_tokens": ptoks,
        "completion_tokens": ctoks,
        "ttft_s": round(ttft_s, 4) if ttft_s is not None else None,
        "ttft_ms": round(ttft_s * 1000.0, 1) if ttft_s is not None else None,
        "t_first_content_s": round(first_content, 4) if first_content is not None else None,
        "t_first_reasoning_s": round(first_reasoning, 4) if first_reasoning is not None else None,
        "total_s": round(total_s, 4),
        "prefill_tok_s": round(prefill, 1) if prefill is not None else None,
        "decode_tok_s": round(decode, 1) if decode is not None else None,
        "cached_tokens": int(cached_tokens) if isinstance(cached_tokens, (int, float)) else cached_tokens,
        "reasoning_tokens": int(reasoning_tokens) if isinstance(reasoning_tokens, (int, float)) else reasoning_tokens,
        "finish_reason": finish_reason,
        "chunks": chunks,
        "content": content,
        "reasoning_content": reasoning,
        "usage": usage,
        "timings": timings,
    }


def timed_request(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    *,
    api_key: str = "",
    timeout: float = 1800.0,
    sampler_interval: float = 0.5,
    watchers: list[LogWatcher] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    sampler = ResourceSampler(sampler_interval)
    sampler.start()
    try:
        result = stream_chat(base_url, model, messages, api_key=api_key, timeout=timeout, **kwargs)
    finally:
        sample = sampler.stop()
    result.update(sample)
    if watchers:
        log_text = "".join(w.read_new() for w in watchers)
        parsed = parse_engine_log(log_text)
        if parsed["prompt_matches"]:
            last = parsed["prompt_matches"][-1]
            result["engine_prompt"] = last
            if result.get("cached_tokens") is None:
                result["cached_tokens"] = last["reused"]
        if parsed["done_matches"]:
            result["server_done"] = parsed["done_matches"][-1]
        result["engine_log_tail"] = log_text[-1500:] if log_text else ""
    result["completed_at"] = now_iso()
    return result


# ----------------------------------------------------------------- metadata


def collect_metadata(args: argparse.Namespace) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "timestamp": now_iso(),
        "url": args.url.rstrip("/"),
        "api_key_used": bool(args.api_key),
        "engine_label": args.engine_label,
        "tests_requested": args.tests,
        "requested_model": args.model or None,
        "protocol": {
            "prefill_tok_s": "prompt_tokens / t_first_token_any_kind",
            "decode_tok_s": "(completion_tokens - 1) / (total_s - t_first_token_any_kind)",
            "ttft_ms": "t_first_token_any_kind * 1000",
            "noise_rule": "differences below 5% treated as noise (audit rule)",
            "vram_source": "nvidia-smi --query-gpu=memory.used (total board VRAM)",
            "ram_source": "total - available physical RAM (Win32 GlobalMemoryStatusEx)",
            "sampler_interval_s": args.sampler_interval,
        },
        "system": {
            "hostname": os.environ.get("COMPUTERNAME") or os.uname().nodename if hasattr(os, "uname") else os.environ.get("COMPUTERNAME"),
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "gpu": _gpu_full_query(),
            "ram": _ram_snapshot_mib(),
        },
        "readme_baseline": README_BASELINE,
    }

    endpoints: dict[str, Any] = {}
    for path in ("/v1/models", "/v1/status", "/props"):
        try:
            endpoints[path] = get_json(api_url(args.url, path), args.api_key, timeout=10)
        except Exception as exc:
            endpoints[path] = {"error": f"{type(exc).__name__}: {exc}"}
    meta["endpoints"] = endpoints

    status = endpoints.get("/v1/status")
    if isinstance(status, dict) and not status.get("error"):
        meta["server_context"] = {
            "model": status.get("model"),
            "engine": status.get("engine"),
            "loaded": status.get("loaded"),
            "context": status.get("context"),
            "cache_max_tokens": status.get("cache_max_tokens"),
            "concurrency": status.get("concurrency"),
            "structured_output": status.get("structured_output"),
            "vram": status.get("vram"),
            "machine": status.get("machine"),
        }

    if args.model:
        model = args.model
    else:
        model = None
        if isinstance(status, dict) and status.get("model"):
            model = status.get("model")
        models = endpoints.get("/v1/models")
        if not model and isinstance(models, dict):
            data = models.get("data") or []
            if data and isinstance(data[0], dict):
                model = data[0].get("id")
    meta["resolved_model"] = model

    if args.config:
        cfg_path = pathlib.Path(args.config)
        try:
            meta["engine_config_path"] = str(cfg_path)
            meta["engine_config"] = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            meta["engine_config_path"] = str(cfg_path)
            meta["engine_config_error"] = f"{type(exc).__name__}: {exc}"

    for label, path in (("server_log", args.server_log), ("engine_log", args.engine_log)):
        if path:
            p = pathlib.Path(path)
            meta[label] = {"path": str(p), "exists": p.exists(), "size": p.stat().st_size if p.exists() else None}
            if p.exists():
                try:
                    text = p.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    text = ""
                pick = []
                for line in text.splitlines():
                    if re.search(
                        r"ready:|drafting:|DFlash2|draft layer|engine started:|expert cache|KV streaming|weights loaded|thinking level|thinking budget|memory guard",
                        line,
                    ):
                        pick.append(line.strip()[:2000])
                meta[label]["key_lines"] = pick[:40]

    return meta


# ----------------------------------------------------------------- validators


def score_six_problem(text: str) -> tuple[int, dict[str, Any] | None]:
    best = None
    for match in re.finditer(r"\{[^{}]*\}", text or ""):
        try:
            obj = json.loads(match.group(0))
        except Exception:
            continue
        if isinstance(obj, dict) and all(k in obj for k in EXPECTED_SIX):
            best = obj
    if best is None:
        return 0, None
    correct = 0
    for key, expected in EXPECTED_SIX.items():
        try:
            if int(best.get(key)) == expected:
                correct += 1
        except Exception:
            pass
    return correct, best


def validate_test_a_json(content: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    text = (content or "").strip()
    parse_method = "direct"
    obj = None
    parse_error = None
    candidates: list[tuple[str, str]] = [("direct", text)]
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S | re.I)
    if fenced:
        candidates.append(("fenced_code", fenced.group(1).strip()))
    if "[" in text and "]" in text:
        candidates.append(("bracket_slice", text[text.find("[") : text.rfind("]") + 1]))
    for method, candidate in candidates:
        try:
            obj = json.loads(candidate)
            parse_method = method
            parse_error = None
            break
        except Exception as exc:
            parse_error = f"{type(exc).__name__}: {exc}"
    info: dict[str, Any] = {
        "parse_method": parse_method if obj is not None else None,
        "parsed": obj is not None,
        "parse_error": None if obj is not None else parse_error,
        "valid": False,
        "errors": [],
        "count": None,
    }
    if obj is None:
        return info, None
    if not isinstance(obj, list):
        info["errors"].append("root is not a JSON array")
        return info, None
    info["count"] = len(obj)
    if len(obj) != 20:
        info["errors"].append(f"array length {len(obj)} != 20")
    required = {"id", "region", "replicas", "cpu", "mem_gb", "tls", "tier"}
    seen_ids: set[str] = set()
    for idx, item in enumerate(obj):
        if not isinstance(item, dict):
            info["errors"].append(f"item[{idx}] is not an object")
            continue
        keys = set(item.keys())
        if keys != required:
            info["errors"].append(f"item[{idx}] keys {sorted(keys)} != required {sorted(required)}")
            continue
        if not isinstance(item.get("id"), str) or not re.fullmatch(r"svc-(0[1-9]|1[0-9]|20)", item["id"]):
            info["errors"].append(f"item[{idx}].id invalid: {item.get('id')!r}")
        elif item["id"] in seen_ids:
            info["errors"].append(f"item[{idx}].id duplicate: {item['id']}")
        else:
            seen_ids.add(item["id"])
        if item.get("region") not in ("us-east", "us-west", "eu-central", "ap-southeast"):
            info["errors"].append(f"item[{idx}].region invalid: {item.get('region')!r}")
        if not isinstance(item.get("replicas"), int) or isinstance(item.get("replicas"), bool) or not (1 <= item["replicas"] <= 64):
            info["errors"].append(f"item[{idx}].replicas invalid: {item.get('replicas')!r}")
        if item.get("cpu") not in (2, 4, 8, 16):
            info["errors"].append(f"item[{idx}].cpu invalid: {item.get('cpu')!r}")
        if item.get("mem_gb") not in (4, 8, 16, 32):
            info["errors"].append(f"item[{idx}].mem_gb invalid: {item.get('mem_gb')!r}")
        if not isinstance(item.get("tls"), bool):
            info["errors"].append(f"item[{idx}].tls invalid: {item.get('tls')!r}")
        if item.get("tier") not in ("gold", "silver", "bronze"):
            info["errors"].append(f"item[{idx}].tier invalid: {item.get('tier')!r}")
    info["errors"] = info["errors"][:25]
    info["valid"] = not info["errors"]
    return info, obj


def validate_test_a_code(content: str) -> dict[str, Any]:
    text = content or ""
    info = {
        "has_package": bool(re.search(r"(?m)^\s*package\s+\w+", text)),
        "has_import": bool(re.search(r"(?m)^\s*import\s", text)),
        "has_func": bool(re.search(r"(?m)^\s*func\s", text)),
        "lines": len(text.splitlines()),
        "braces_open": text.count("{"),
        "braces_close": text.count("}"),
    }
    info["braces_balanced"] = info["braces_open"] == info["braces_close"] and info["braces_open"] > 0
    info["valid_heuristic"] = bool(info["has_package"] and info["has_func"] and info["braces_balanced"])
    return info


# ----------------------------------------------------------------- Test A


TEST_A_TYPES = ("prose", "json_schema", "code")


def _test_a_instruction(kind: str) -> str:
    if kind == "prose":
        return (
            "Task: Write roughly 550 words of continuous technical prose explaining how a "
            "single GPU can schedule long-context LLM prompts without stalling interactive "
            "decoding. Use clear paragraphs; do not use lists or JSON. Keep writing until "
            "the target length."
        )
    if kind == "json_schema":
        schema_text = json.dumps(TEST_A_SCHEMA, separators=(",", ":"))
        return (
            "Task: Return ONLY a valid JSON array of exactly 20 distinct system-configuration "
            "objects that conforms to the JSON Schema below. No markdown fences, no explanation, "
            "no trailing text. Each object is one service configuration; use ids svc-01 through "
            "svc-20 exactly once each.\nJSON Schema:\n" + schema_text
        )
    if kind == "code":
        return (
            "Task: Write a complete Go source file for package workerpool that implements a "
            "bounded worker pool with context cancellation, graceful shutdown, ordered result "
            "collection, and error aggregation. Include imports, exported API, and a short usage "
            "comment. Return only Go source code (about 130-190 lines); no markdown fences."
        )
    raise ValueError(kind)


def _user_with_context(nonce: str, doc: str, instruction: str) -> str:
    return (
        f"Run nonce {nonce}. Ignore it.\n"
        f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n{instruction}"
    )


def run_test_a(args: argparse.Namespace, model: str) -> dict[str, Any]:
    runs: list[dict[str, Any]] = []
    watchers = [LogWatcher(args.engine_log)] if args.engine_log else []
    contexts = [("32k", 32000), ("128k", 128000)]
    for ctx_label, target_tokens in contexts:
        doc_chars = int(target_tokens * CHARS_PER_TOKEN)
        doc = _rt.build_document(doc_chars)
        for kind in TEST_A_TYPES:
            instruction = _test_a_instruction(kind)
            for run_idx in range(1, args.test_a_runs + 1):
                nonce = random_nonce()
                user = _user_with_context(nonce, doc, instruction)
                messages = [{"role": "user", "content": user}]
                print(f"[A] ctx={ctx_label} type={kind} run={run_idx} ...", flush=True)
                res = timed_request(
                    args.url,
                    model,
                    messages,
                    api_key=args.api_key,
                    timeout=args.timeout,
                    sampler_interval=args.sampler_interval,
                    watchers=watchers,
                    max_tokens=args.test_a_max_tokens,
                    temperature=0.7,
                    top_p=0.9,
                    seed=42,
                    reasoning_effort="off",
                )
                content = res.pop("content", "")
                reasoning = res.pop("reasoning_content", "")
                row: dict[str, Any] = {
                    "test": "A",
                    "context": ctx_label,
                    "target_context_tokens": target_tokens,
                    "doc_chars": doc_chars,
                    "prompt_type": kind,
                    "run": run_idx,
                    "nonce": nonce,
                    "params": {
                        "max_tokens": args.test_a_max_tokens,
                        "temperature": 0.7,
                        "top_p": 0.9,
                        "seed": 42,
                        "reasoning_effort": "off",
                    },
                    **res,
                }
                if kind == "prose":
                    words = re.findall(r"\b[\w'-]+\b", content)
                    row["validation"] = {
                        "type": "prose",
                        "words": len(words),
                        "chars": len(content),
                        "within_500_800_completion_tokens": (
                            res.get("completion_tokens") is not None
                            and 500 <= int(res["completion_tokens"]) <= 800
                        ),
                    }
                elif kind == "json_schema":
                    val, parsed = validate_test_a_json(content)
                    row["validation"] = val
                    row["parsed_json"] = parsed
                elif kind == "code":
                    row["validation"] = validate_test_a_code(content)
                row["answer_chars"] = len(content)
                row["reasoning_chars"] = len(reasoning)
                row["answer_head"] = content[:1000]
                row["answer"] = content[:20000]
                runs.append(row)
                print(
                    f"    status={row['status']} prompt={row.get('prompt_tokens')} "
                    f"out={row.get('completion_tokens')} prefill={row.get('prefill_tok_s')} "
                    f"decode={row.get('decode_tok_s')} ttft_ms={row.get('ttft_ms')} "
                    f"vram={row.get('peak_vram_mib')} valid={row.get('validation', {}).get('valid', row.get('validation', {}).get('valid_heuristic'))}",
                    flush=True,
                )

    summary_rows = []
    for ctx_label, _ in contexts:
        for kind in TEST_A_TYPES:
            subset = [r for r in runs if r["context"] == ctx_label and r["prompt_type"] == kind]
            ok = [r for r in subset if r["status"] == "OK"]
            valids = [
                bool(r.get("validation", {}).get("valid", r.get("validation", {}).get("valid_heuristic", False)))
                for r in ok
            ]
            summary_rows.append(
                {
                    "context": ctx_label,
                    "prompt_type": kind,
                    "n": len(subset),
                    "ok": len(ok),
                    "prompt_tokens_mean": round(statistics.mean([r["prompt_tokens"] for r in ok]), 1) if ok and all(r.get("prompt_tokens") for r in ok) else None,
                    "completion_tokens_mean": round(statistics.mean([r["completion_tokens"] for r in ok]), 1) if ok and all(r.get("completion_tokens") for r in ok) else None,
                    "prefill_tok_s_mean": round(statistics.mean([r["prefill_tok_s"] for r in ok]), 1) if ok and all(r.get("prefill_tok_s") is not None for r in ok) else None,
                    "decode_tok_s_mean": round(statistics.mean([r["decode_tok_s"] for r in ok]), 1) if ok and all(r.get("decode_tok_s") is not None for r in ok) else None,
                    "ttft_ms_mean": round(statistics.mean([r["ttft_ms"] for r in ok]), 1) if ok and all(r.get("ttft_ms") is not None for r in ok) else None,
                    "peak_vram_mib_max": max([r["peak_vram_mib"] for r in subset if r.get("peak_vram_mib") is not None], default=None),
                    "ram_peak_gib_max": max([r["ram_peak_gib"] for r in subset if r.get("ram_peak_gib") is not None], default=None),
                    "valid_count": sum(valids) if valids else None,
                    "validation_note": (
                        "prose length target"
                        if kind == "prose"
                        else ("schema valid" if kind == "json_schema" else "heuristic Go source check")
                    ),
                }
            )
    ok_all = [r for r in runs if r["status"] == "OK"]
    status = "OK" if len(ok_all) == len(runs) else ("FAIL" if not ok_all else "PARTIAL")
    return {
        "status": status,
        "description": "Prose vs strict JSON Schema vs code output at 32K and 128K context",
        "method": {
            "doc_chars": {ctx: int(tok * CHARS_PER_TOKEN) for ctx, tok in contexts},
            "runs": args.test_a_runs,
            "max_tokens": args.test_a_max_tokens,
            "sampling": {"temperature": 0.7, "top_p": 0.9, "seed": 42, "reasoning_effort": "off"},
            "sampling_note": "Strict JSON schema is requested in the prompt and validated client-side; streaming timing is preserved (no server-side buffered response_format).",
        },
        "runs": runs,
        "summary": {
            "by_cell": summary_rows,
            "overall_prefill_mean": round(statistics.mean([r["prefill_tok_s"] for r in ok_all]), 1) if ok_all and all(r.get("prefill_tok_s") is not None for r in ok_all) else None,
            "overall_decode_mean": round(statistics.mean([r["decode_tok_s"] for r in ok_all]), 1) if ok_all and all(r.get("decode_tok_s") is not None for r in ok_all) else None,
            "ok_runs": len(ok_all),
            "total_runs": len(runs),
        },
    }


# ----------------------------------------------------------------- Test B


def _test_b_aggregate(requests: list[dict[str, Any]], wall_s: float, sample_summary: dict[str, Any]) -> dict[str, Any]:
    ok = [r for r in requests if r.get("status") == "OK"]
    comp = [r["completion_tokens"] for r in ok if r.get("completion_tokens") is not None]
    ttfts = [r["ttft_ms"] for r in ok if r.get("ttft_ms") is not None]
    decodes = [r["decode_tok_s"] for r in ok if r.get("decode_tok_s") is not None]
    per_req_total = [
        r["completion_tokens"] / r["total_s"]
        for r in ok
        if r.get("completion_tokens") is not None and r.get("total_s") and r["total_s"] > 0
    ]
    return {
        "status": "OK" if len(ok) == len(requests) else ("FAIL" if not ok else "PARTIAL"),
        "requests_ok": len(ok),
        "requests_total": len(requests),
        "wall_s": round(wall_s, 3),
        "aggregate_tok_s": round(sum(comp) / wall_s, 1) if comp and wall_s > 0 else None,
        "avg_per_req_tok_s": round(statistics.mean(decodes), 1) if decodes else None,
        "mean_req_total_tok_s": round(statistics.mean(per_req_total), 1) if per_req_total else None,
        "median_ttft_ms": round(statistics.median(ttfts), 1) if ttfts else None,
        "ttft_ms_values": ttfts,
        "total_completion_tokens": sum(comp) if comp else 0,
        **sample_summary,
    }


def _run_test_b_wave(
    args: argparse.Namespace,
    model: str,
    scenario: str,
    concurrency: int,
    wave_idx: int,
    request_payloads: list[list[dict[str, Any]]],
) -> dict[str, Any]:
    barrier = threading.Barrier(concurrency + 1)
    sampler = ResourceSampler(args.sampler_interval)
    sampler.start()
    wave_wall_start: list[float] = []
    results: list[dict[str, Any]] = [None] * concurrency  # type: ignore[list-item]

    def worker(idx: int) -> None:
        messages = request_payloads[idx]
        try:
            barrier.wait(timeout=120)
        except Exception:
            pass
        start_offset = time.perf_counter() - wave_wall_start[0] if wave_wall_start else 0.0
        res = stream_chat(
            args.url,
            model,
            messages,
            api_key=args.api_key,
            timeout=args.timeout,
            max_tokens=300,
            temperature=0.7,
            top_p=0.9,
            seed=42,
            reasoning_effort="off",
        )
        res["wave_start_offset_s"] = round(start_offset, 4)
        results[idx] = res

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(concurrency)]
    for t in threads:
        t.start()
    try:
        barrier.wait(timeout=120)
        wave_wall_start.append(time.perf_counter())
    except Exception:
        wave_wall_start.append(time.perf_counter())
    for t in threads:
        t.join()
    wall_s = time.perf_counter() - (wave_wall_start[0] if wave_wall_start else time.perf_counter())
    sample = sampler.stop()
    agg = _test_b_aggregate(results, wall_s, sample)
    for r in results:
        if isinstance(r, dict):
            r.pop("content", None)
            r.pop("reasoning_content", None)
    return {
        "test": "B",
        "scenario": scenario,
        "concurrency": concurrency,
        "wave": wave_idx,
        "params": {
            "max_tokens": 300,
            "temperature": 0.7,
            "top_p": 0.9,
            "seed": 42,
            "reasoning_effort": "off",
        },
        **agg,
        "requests": results,
    }


def run_test_b(args: argparse.Namespace, model: str) -> dict[str, Any]:
    waves_all: list[dict[str, Any]] = []
    levels = (1, 2, 4)
    waves_n = max(1, args.test_b_waves)

    # Short ~1K-token prompt.
    short_chars = int(950 * CHARS_PER_TOKEN)
    short_doc = _rt.build_document(short_chars)
    for wave_idx in range(1, waves_n + 1):
        for level in levels:
            payloads: list[list[dict[str, Any]]] = []
            for slot in range(level):
                nonce = random_nonce()
                task = (
                    f"Agent {slot + 1}: Write roughly 170 words of continuous prose about how to "
                    "schedule GPU work for long prompts without stalling interactive decoding. "
                    "Keep writing."
                )
                user = (
                    f"Run nonce {nonce}. Ignore it.\n--- DOCUMENT START ---\n{short_doc}\n"
                    f"--- DOCUMENT END ---\n\n{task}"
                )
                payloads.append([{"role": "user", "content": user}])
            print(f"[B] scenario=short conc={level} wave={wave_idx} ...", flush=True)
            w = _run_test_b_wave(args, model, "short", level, wave_idx, payloads)
            waves_all.append(w)
            print(
                f"    status={w['status']} wall={w['wall_s']} aggregate={w['aggregate_tok_s']} "
                f"avg_per_req={w['avg_per_req_tok_s']} median_ttft_ms={w['median_ttft_ms']} "
                f"vram={w.get('peak_vram_mib')}",
                flush=True,
            )

    # Shared ~64K-token prefix + different instruction suffix per request.
    for wave_idx in range(1, waves_n + 1):
        wave_nonce = random_nonce()
        prefix_chars = int(63200 * CHARS_PER_TOKEN)
        prefix_doc = _rt.build_document(prefix_chars)
        shared_prefix = (
            f"Run nonce {wave_nonce}. Ignore it.\n--- HANDBOOK START ---\n{prefix_doc}\n"
            f"--- HANDBOOK END ---"
        )
        for level in levels:
            payloads = []
            for slot in range(level):
                req_nonce = random_nonce()
                task = (
                    f"Agent {slot + 1}: Using the shared handbook above, write roughly 170 words "
                    "of continuous prose about one operational risk it describes and how to mitigate it. "
                    f"Request nonce {req_nonce}. Keep writing."
                )
                payloads.append([{"role": "user", "content": shared_prefix + "\n\n" + task}])
            print(f"[B] scenario=shared_prefix conc={level} wave={wave_idx} ...", flush=True)
            w = _run_test_b_wave(args, model, "shared_prefix", level, wave_idx, payloads)
            w["prefix_chars"] = prefix_chars
            w["wave_nonce"] = wave_nonce
            waves_all.append(w)
            print(
                f"    status={w['status']} wall={w['wall_s']} aggregate={w['aggregate_tok_s']} "
                f"avg_per_req={w['avg_per_req_tok_s']} median_ttft_ms={w['median_ttft_ms']} "
                f"vram={w.get('peak_vram_mib')}",
                flush=True,
            )

    summary_rows = []
    for scenario in ("short", "shared_prefix"):
        for level in levels:
            subset = [w for w in waves_all if w["scenario"] == scenario and w["concurrency"] == level]
            ok = [w for w in subset if w["status"] == "OK"]
            all_ttft = [
                v
                for w in subset
                for v in w.get("ttft_ms_values", [])
            ]
            summary_rows.append(
                {
                    "scenario": scenario,
                    "concurrency": level,
                    "waves": len(subset),
                    "ok_waves": len(ok),
                    "aggregate_tok_s_mean": round(statistics.mean([w["aggregate_tok_s"] for w in ok]), 1) if ok and all(w.get("aggregate_tok_s") is not None for w in ok) else None,
                    "avg_per_req_tok_s_mean": round(statistics.mean([w["avg_per_req_tok_s"] for w in ok]), 1) if ok and all(w.get("avg_per_req_tok_s") is not None for w in ok) else None,
                    "median_ttft_ms": round(statistics.median(all_ttft), 1) if all_ttft else None,
                    "peak_vram_mib_max": max([w["peak_vram_mib"] for w in subset if w.get("peak_vram_mib") is not None], default=None),
                    "ram_peak_gib_max": max([w["ram_peak_gib"] for w in subset if w.get("ram_peak_gib") is not None], default=None),
                    "wall_s_mean": round(statistics.mean([w["wall_s"] for w in ok]), 2) if ok else None,
                }
            )
    ok_waves = [w for w in waves_all if w["status"] == "OK"]
    status = "OK" if len(ok_waves) == len(waves_all) else ("FAIL" if not ok_waves else "PARTIAL")
    return {
        "status": status,
        "description": "Multi-agent concurrency 1 vs 2 vs 4 on short (~1K) and shared ~64K prefix prompts",
        "method": {
            "levels": list(levels),
            "waves_per_level": waves_n,
            "short_doc_chars": short_chars,
            "shared_prefix_chars": int(63200 * CHARS_PER_TOKEN),
            "max_tokens": 300,
            "sampling": {"temperature": 0.7, "top_p": 0.9, "seed": 42, "reasoning_effort": "off"},
            "metric_definitions": {
                "aggregate_tok_s": "sum(completion_tokens of OK requests) / wave wall_s",
                "avg_per_req_tok_s": "mean of per-request decode_tok_s across OK requests",
                "median_ttft_ms": "median TTFT across all OK requests in the cell",
                "peak_vram_mib": "peak total board VRAM sampled during the wave",
            },
            "note": "If the server serves one request at a time (concurrency serving=1 in /v1/status), concurrent requests queue; that behaviour is measured as-is.",
        },
        "waves": waves_all,
        "summary": {"by_scenario_concurrency": summary_rows},
    }


# ----------------------------------------------------------------- Test C


def run_test_c(args: argparse.Namespace, model: str) -> dict[str, Any]:
    watchers = [LogWatcher(args.engine_log)] if args.engine_log else []
    session_nonce = random_nonce()
    base_chars = int(63200 * CHARS_PER_TOKEN)
    base_doc = _rt.build_document(base_chars)
    # Extra "tool result" text split across turns 2..10 (~96K tokens total growth).
    growth_tokens = 96000
    chunk_tokens = growth_tokens / 9.0
    chunk_chars = int(chunk_tokens * CHARS_PER_TOKEN)
    extra_doc = _rt.build_document(chunk_chars * 9 + 10000)
    if len(extra_doc) < chunk_chars * 9:
        extra_doc = extra_doc + ("\n" + extra_doc) * 4
    chunks = [extra_doc[i * chunk_chars : (i + 1) * chunk_chars] for i in range(9)]

    system_msg = {
        "role": "system",
        "content": (
            "You are a coding agent working through a repository. "
            f"Session nonce {session_nonce}. Answer each turn in at most two sentences."
        ),
    }
    turn1_user = (
        "Repository handbook (initial snapshot):\n"
        f"--- HANDBOOK START ---\n{base_doc}\n--- HANDBOOK END ---\n\n"
        "Turn 1 instruction: In one or two sentences, state what this repository handbook is "
        "about and name one operational risk it mentions."
    )
    base_messages = [system_msg, {"role": "user", "content": turn1_user}]
    history: list[dict[str, str]] = []
    turns: list[dict[str, Any]] = []
    module_peak_vram = None
    module_peak_ram = None

    for turn in range(1, 11):
        if turn == 1:
            messages = list(base_messages)
            user_text = turn1_user
        else:
            chunk = chunks[turn - 2]
            user_text = (
                f"Tool result (turn {turn}): file excerpt follows.\n"
                f"--- FILE START ---\n{chunk}\n--- FILE END ---\n\n"
                f"Turn {turn} instruction: In one or two sentences, identify the main risk or "
                "action described in this file excerpt. Reply briefly."
            )
            history.append({"role": "user", "content": user_text})
            messages = list(base_messages) + list(history)
        print(f"[C] turn={turn} messages={len(messages)} ...", flush=True)
        res = timed_request(
            args.url,
            model,
            messages,
            api_key=args.api_key,
            timeout=args.timeout,
            sampler_interval=args.sampler_interval,
            watchers=watchers,
            max_tokens=180,
            temperature=0.7,
            top_p=0.9,
            seed=42,
            reasoning_effort="off",
        )
        content = res.pop("content", "")
        reasoning = res.pop("reasoning_content", "")
        cached = res.get("cached_tokens")
        if cached is None:
            cached = (res.get("engine_prompt") or {}).get("reused")
        pt = res.get("prompt_tokens")
        row = {
            **res,
            "test": "C",
            "turn": turn,
            "session_nonce": session_nonce,
            "params": {
                "max_tokens": 180,
                "temperature": 0.7,
                "top_p": 0.9,
                "seed": 42,
                "reasoning_effort": "off",
            },
            "user_chars": len(user_text),
            "cached_tokens_from_usage": res.get("cached_tokens"),
            "cached_tokens": cached,
            "prompt_tokens": pt,
            "cache_hit_pct": round(100.0 * cached / pt, 1) if cached is not None and pt else None,
            "new_tokens": (pt - cached) if cached is not None and pt is not None else None,
            "answer_chars": len(content),
            "reasoning_chars": len(reasoning),
            "answer": content[:4000],
        }
        turns.append(row)
        if row.get("peak_vram_mib") is not None:
            module_peak_vram = max(module_peak_vram or 0.0, row["peak_vram_mib"])
        if row.get("ram_peak_gib") is not None:
            module_peak_ram = max(module_peak_ram or 0.0, row["ram_peak_gib"])
        print(
            f"    status={row['status']} prompt={row.get('prompt_tokens')} cached={row.get('cached_tokens')} "
            f"ttft_ms={row.get('ttft_ms')} decode={row.get('decode_tok_s')} vram={row.get('peak_vram_mib')}",
            flush=True,
        )
        if row["status"] != "OK":
            break
        # Keep the assistant message in the growing prefix (exact output text).
        history.append({"role": "assistant", "content": content})

    ok_turns = [t for t in turns if t["status"] == "OK"]
    turns_2_10 = [t for t in ok_turns if t["turn"] >= 2]
    ttfts_2_10 = [t["ttft_ms"] for t in turns_2_10 if t.get("ttft_ms") is not None]
    cached_vals = [t["cached_tokens"] for t in turns_2_10 if t.get("cached_tokens") is not None]
    decode_vals = [t["decode_tok_s"] for t in ok_turns if t.get("decode_tok_s") is not None]
    status = "OK" if len(ok_turns) == 10 else ("FAIL" if not ok_turns else "PARTIAL")
    return {
        "status": status,
        "description": "Ten-turn agentic prefix-cache loop, context growing ~64K -> ~160K",
        "method": {
            "turns": 10,
            "base_chars": base_chars,
            "chunk_tokens_approx": round(chunk_tokens, 1),
            "chunk_chars": chunk_chars,
            "max_tokens_per_turn": 180,
            "sampling": {"temperature": 0.7, "top_p": 0.9, "seed": 42, "reasoning_effort": "off"},
            "prefix_cache_fields": "usage.prompt_tokens_details.cached_tokens and engine log 'strata serve: prompt ... = N reused'",
        },
        "turns": turns,
        "summary": {
            "completed_turns": len(ok_turns),
            "median_ttft_ms_turns_2_to_10": round(statistics.median(ttfts_2_10), 1) if ttfts_2_10 else None,
            "median_ttft_ms_all_ok": round(statistics.median([t["ttft_ms"] for t in ok_turns if t.get("ttft_ms") is not None]), 1) if ok_turns else None,
            "mean_ttft_ms_turns_2_to_10": round(statistics.mean(ttfts_2_10), 1) if ttfts_2_10 else None,
            "mean_cached_tokens_turns_2_to_10": round(statistics.mean(cached_vals), 1) if cached_vals else None,
            "mean_cache_hit_pct_turns_2_to_10": round(statistics.mean([t["cache_hit_pct"] for t in turns_2_10 if t.get("cache_hit_pct") is not None]), 1) if any(t.get("cache_hit_pct") is not None for t in turns_2_10) else None,
            "mean_decode_tok_s": round(statistics.mean(decode_vals), 1) if decode_vals else None,
            "prompt_tokens_first": turns[0].get("prompt_tokens") if turns else None,
            "prompt_tokens_last": turns[-1].get("prompt_tokens") if turns else None,
            "peak_vram_mib": module_peak_vram,
            "ram_peak_gib": module_peak_ram,
        },
    }


# ----------------------------------------------------------------- Test D


def run_test_d(args: argparse.Namespace, model: str) -> dict[str, Any]:
    watchers = [LogWatcher(args.engine_log)] if args.engine_log else []
    runs: list[dict[str, Any]] = []
    for rep in range(1, args.test_d_reps + 1):
        print(f"[D] reasoning rep={rep} effort=high ...", flush=True)
        res = timed_request(
            args.url,
            model,
            [{"role": "user", "content": SIX_PROBLEM_PROMPT}],
            api_key=args.api_key,
            timeout=args.timeout,
            sampler_interval=args.sampler_interval,
            watchers=watchers,
            max_tokens=32768,
            temperature=0.7,
            top_p=0.9,
            seed=42,
            reasoning_effort="high",
            reasoning_budget_tokens=20000,
        )
        content = res.pop("content", "")
        reasoning = res.pop("reasoning_content", "")
        correct, answer = score_six_problem(content)
        row = {
            "test": "D",
            "run": rep,
            "effort": "high",
            "reasoning_budget_tokens": 20000,
            "params": {"temperature": 0.7, "top_p": 0.9, "seed": 42, "thinking": "on", "reasoning_effort": "high", "reasoning_budget_tokens": 20000},
            "correct": correct,
            "of": len(EXPECTED_SIX),
            "answer": answer,
            "content_chars": len(content),
            "reasoning_chars": len(reasoning),
            **res,
            "raw_content": content[:20000],
            "raw_reasoning": reasoning[:60000],
        }
        runs.append(row)
        print(
            f"    status={row['status']} correct={correct}/{len(EXPECTED_SIX)} "
            f"reasoning_tokens={row.get('reasoning_tokens')} wall_s={row.get('total_s')} "
            f"ttft_ms={row.get('ttft_ms')} decode={row.get('decode_tok_s')} vram={row.get('peak_vram_mib')}",
            flush=True,
        )
    ok = [r for r in runs if r["status"] == "OK"]
    rt_vals = [r["reasoning_tokens"] for r in ok if r.get("reasoning_tokens") is not None]
    walls = [r["total_s"] for r in ok if r.get("total_s") is not None]
    best_correct = max([r["correct"] for r in ok], default=None)
    summary: dict[str, Any] = {
        "runs": len(runs),
        "ok_runs": len(ok),
        "accuracy_per_run": [f"{r['correct']}/{r['of']}" for r in runs],
        "best_correct_of": f"{best_correct}/{len(EXPECTED_SIX)}" if best_correct is not None else None,
        "total_reasoning_tokens": sum(rt_vals) if rt_vals else None,
        "mean_reasoning_tokens": round(statistics.mean(rt_vals), 1) if rt_vals else None,
        "wall_clock_s": walls,
        "mean_wall_clock_s": round(statistics.mean(walls), 2) if walls else None,
        "mean_decode_tok_s": round(statistics.mean([r["decode_tok_s"] for r in ok if r.get("decode_tok_s") is not None]), 1) if ok and any(r.get("decode_tok_s") is not None for r in ok) else None,
        "mean_ttft_ms": round(statistics.mean([r["ttft_ms"] for r in ok if r.get("ttft_ms") is not None]), 1) if ok and any(r.get("ttft_ms") is not None for r in ok) else None,
        "peak_vram_mib_max": max([r["peak_vram_mib"] for r in runs if r.get("peak_vram_mib") is not None], default=None),
        "ram_peak_gib_max": max([r["ram_peak_gib"] for r in runs if r.get("ram_peak_gib") is not None], default=None),
        "comparison_to_readme_baseline": {
            "baseline": README_BASELINE["reasoning_effort_high"],
            "baseline_source": README_BASELINE["source"],
            "caveat": f"Cross-config comparison only: baseline used Strata 0.1.74 + MTP; this run is {args.engine_label} (model {model}).",
            "delta_mean_reasoning_tokens_vs_1783_pct": (
                round(100.0 * (statistics.mean(rt_vals) - 1783) / 1783, 1) if rt_vals else None
            ),
            "delta_mean_wall_s_vs_5_15_pct": (
                round(100.0 * (statistics.mean(walls) - 5.15) / 5.15, 1) if walls else None
            ),
        },
    }
    status = "OK" if len(ok) == len(runs) else ("FAIL" if not ok else "PARTIAL")
    return {
        "status": status,
        "description": "Exact six-problem reasoning suite from README/baseline, thinking ON (effort high, budget 20000)",
        "method": {
            "prompt": SIX_PROBLEM_PROMPT,
            "expected": EXPECTED_SIX,
            "temperature": 0.7,
            "top_p": 0.9,
            "seed": 42,
            "reasoning_effort": "high",
            "reasoning_budget_tokens": 20000,
            "max_tokens": 32768,
            "reps": args.test_d_reps,
            "scoring": "same parser as scripts/t5-reasoning.py: last JSON object with all six keys",
        },
        "runs": runs,
        "summary": summary,
    }


# ----------------------------------------------------------------- Test E


def _server_context_limit(meta: dict[str, Any]) -> int | None:
    status = meta.get("server_context") or {}
    ctx = status.get("context") or {}
    for val in (ctx.get("max_positions"), ctx.get("native"), status.get("cache_max_tokens")):
        if isinstance(val, int) and val > 0:
            return val
    return None


def _build_needle_prompt(target_chars: int) -> tuple[str, str]:
    nonce = random_nonce()
    doc = _rt.build_document(target_chars)
    questions = "\n".join(f"{i + 1}. {n['q']}" for i, n in enumerate(_rt.NEEDLES))
    user_msg = (
        f"Run nonce {nonce}. Ignore it.\n"
        "Read the handbook in this message and answer the four questions. "
        "Reply with exactly four lines, one per question, in the form "
        "'N: answer'. Do not add commentary.\n\n"
        f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n"
        f"Questions:\n{questions}"
    )
    return nonce, user_msg


def run_test_e(args: argparse.Namespace, model: str) -> dict[str, Any]:
    watchers = [LogWatcher(args.engine_log)] if args.engine_log else []
    context_limit = _server_context_limit(args.metadata or {})
    targets = args.test_e_targets
    runs: list[dict[str, Any]] = []
    for target_tokens in targets:
        label = f"{int(round(target_tokens / 1000))}k"
        target_chars = int(target_tokens * CHARS_PER_TOKEN)
        row: dict[str, Any] = {
            "test": "E",
            "target_context_tokens": target_tokens,
            "label": label,
            "target_chars": target_chars,
            "server_context_limit": context_limit,
            "status": "FAIL",
        }
        if context_limit is not None and target_tokens + args.test_e_max_tokens > context_limit:
            row["error"] = (
                f"server context limit {context_limit} < target ~{target_tokens} + max_tokens "
                f"{args.test_e_max_tokens}; start the server with --max-context >= {target_tokens + args.test_e_max_tokens}"
            )
            runs.append(row)
            print(f"[E] target={label} FAIL: {row['error']}", flush=True)
            continue
        print(f"[E] target~{target_tokens} tokens chars={target_chars} ...", flush=True)
        nonce, user_msg = _build_needle_prompt(target_chars)
        res = timed_request(
            args.url,
            model,
            [{"role": "user", "content": user_msg}],
            api_key=args.api_key,
            timeout=args.timeout,
            sampler_interval=args.sampler_interval,
            watchers=watchers,
            max_tokens=args.test_e_max_tokens,
            temperature=0.0,
            top_p=None,
            seed=None,
            reasoning_effort="off",
        )
        content = res.pop("content", "")
        reasoning = res.pop("reasoning_content", "")
        combined = (content + " " + reasoning).lower()
        hits = []
        for n in _rt.NEEDLES:
            hits.append(
                {
                    "question": n["q"],
                    "expected": n["a"],
                    "ok": n["a"].lower() in combined,
                }
            )
        row.update(
            {
                "nonce": nonce,
                "params": {"max_tokens": args.test_e_max_tokens, "temperature": 0.0, "reasoning_effort": "off"},
                "retrieval_score": sum(1 for h in hits if h["ok"]),
                "retrieval_total": len(hits),
                "needles": hits,
                "answer_chars": len(content),
                "answer": content[:4000],
                **res,
            }
        )
        runs.append(row)
        print(
            f"    status={row['status']} prompt={row.get('prompt_tokens')} score={row.get('retrieval_score')}/{row.get('retrieval_total')} "
            f"prefill={row.get('prefill_tok_s')} decode={row.get('decode_tok_s')} "
            f"vram={row.get('peak_vram_mib')} ram_gb={row.get('ram_peak_gib')}",
            flush=True,
        )
    ok = [r for r in runs if r["status"] == "OK"]
    status = "OK" if len(ok) == len(runs) and runs else ("FAIL" if not ok else "PARTIAL")
    return {
        "status": status,
        "description": "Four-needle retrieval at ~350K and ~450K tokens (needs server max-context >= 450K)",
        "method": {
            "targets_tokens": targets,
            "chars_per_token": CHARS_PER_TOKEN,
            "max_tokens": args.test_e_max_tokens,
            "sampling": {"temperature": 0.0, "reasoning_effort": "off"},
            "server_context_limit": context_limit,
            "needles_source": "scripts/real-test.py NEEDLES (4 facts planted at 5% / 30% / 62% / 93%)",
            "scoring": "expected string appears in content + reasoning (same as scripts/t5-needle.py)",
        },
        "runs": runs,
        "summary": {
            "requests": len(runs),
            "ok_requests": len(ok),
            "scores": {r["label"]: f"{r.get('retrieval_score')}/{r.get('retrieval_total')}" for r in runs},
            "peak_vram_mib_max": max([r["peak_vram_mib"] for r in runs if r.get("peak_vram_mib") is not None], default=None),
            "ram_peak_gib_max": max([r["ram_peak_gib"] for r in runs if r.get("ram_peak_gib") is not None], default=None),
        },
    }


# ----------------------------------------------------------------- CSV / main


def write_summary_csv(result: dict[str, Any], path: pathlib.Path) -> None:
    rows: list[dict[str, Any]] = []
    tests = result.get("tests") or {}

    if "A" in tests:
        for r in tests["A"].get("runs", []):
            rows.append(
                {
                    "test": "A",
                    "scenario": r.get("context"),
                    "arm": r.get("prompt_type"),
                    "run": r.get("run"),
                    "status": r.get("status"),
                    "prompt_tokens": r.get("prompt_tokens"),
                    "completion_tokens": r.get("completion_tokens"),
                    "prefill_tok_s": r.get("prefill_tok_s"),
                    "decode_tok_s": r.get("decode_tok_s"),
                    "ttft_ms": r.get("ttft_ms"),
                    "aggregate_tok_s": None,
                    "avg_per_req_tok_s": None,
                    "median_ttft_ms": None,
                    "cached_tokens": r.get("cached_tokens"),
                    "reasoning_tokens": r.get("reasoning_tokens"),
                    "peak_vram_mib": r.get("peak_vram_mib"),
                    "ram_peak_gib": r.get("ram_peak_gib"),
                    "valid": r.get("validation", {}).get("valid", r.get("validation", {}).get("valid_heuristic")),
                    "error": r.get("error"),
                }
            )
    if "B" in tests:
        for w in tests["B"].get("waves", []):
            rows.append(
                {
                    "test": "B",
                    "scenario": w.get("scenario"),
                    "arm": f"conc{w.get('concurrency')}",
                    "run": w.get("wave"),
                    "status": w.get("status"),
                    "prompt_tokens": None,
                    "completion_tokens": w.get("total_completion_tokens"),
                    "prefill_tok_s": None,
                    "decode_tok_s": None,
                    "ttft_ms": None,
                    "aggregate_tok_s": w.get("aggregate_tok_s"),
                    "avg_per_req_tok_s": w.get("avg_per_req_tok_s"),
                    "median_ttft_ms": w.get("median_ttft_ms"),
                    "cached_tokens": None,
                    "reasoning_tokens": None,
                    "peak_vram_mib": w.get("peak_vram_mib"),
                    "ram_peak_gib": w.get("ram_peak_gib"),
                    "valid": None,
                    "error": None,
                }
            )
    if "C" in tests:
        for t in tests["C"].get("turns", []):
            rows.append(
                {
                    "test": "C",
                    "scenario": "agentic_prefix_loop",
                    "arm": f"turn{t.get('turn')}",
                    "run": t.get("turn"),
                    "status": t.get("status"),
                    "prompt_tokens": t.get("prompt_tokens"),
                    "completion_tokens": t.get("completion_tokens"),
                    "prefill_tok_s": t.get("prefill_tok_s"),
                    "decode_tok_s": t.get("decode_tok_s"),
                    "ttft_ms": t.get("ttft_ms"),
                    "aggregate_tok_s": None,
                    "avg_per_req_tok_s": None,
                    "median_ttft_ms": None,
                    "cached_tokens": t.get("cached_tokens"),
                    "reasoning_tokens": t.get("reasoning_tokens"),
                    "peak_vram_mib": t.get("peak_vram_mib"),
                    "ram_peak_gib": t.get("ram_peak_gib"),
                    "valid": None,
                    "error": t.get("error"),
                }
            )
    if "D" in tests:
        for r in tests["D"].get("runs", []):
            rows.append(
                {
                    "test": "D",
                    "scenario": "six_problem",
                    "arm": r.get("effort"),
                    "run": r.get("run"),
                    "status": r.get("status"),
                    "prompt_tokens": r.get("prompt_tokens"),
                    "completion_tokens": r.get("completion_tokens"),
                    "prefill_tok_s": r.get("prefill_tok_s"),
                    "decode_tok_s": r.get("decode_tok_s"),
                    "ttft_ms": r.get("ttft_ms"),
                    "aggregate_tok_s": None,
                    "avg_per_req_tok_s": None,
                    "median_ttft_ms": None,
                    "cached_tokens": r.get("cached_tokens"),
                    "reasoning_tokens": r.get("reasoning_tokens"),
                    "peak_vram_mib": r.get("peak_vram_mib"),
                    "ram_peak_gib": r.get("ram_peak_gib"),
                    "valid": r.get("answer"),
                    "error": r.get("error"),
                }
            )
    if "E" in tests:
        for r in tests["E"].get("runs", []):
            rows.append(
                {
                    "test": "E",
                    "scenario": "four_needle",
                    "arm": r.get("label"),
                    "run": r.get("label"),
                    "status": r.get("status"),
                    "prompt_tokens": r.get("prompt_tokens"),
                    "completion_tokens": r.get("completion_tokens"),
                    "prefill_tok_s": r.get("prefill_tok_s"),
                    "decode_tok_s": r.get("decode_tok_s"),
                    "ttft_ms": r.get("ttft_ms"),
                    "aggregate_tok_s": None,
                    "avg_per_req_tok_s": None,
                    "median_ttft_ms": None,
                    "cached_tokens": r.get("cached_tokens"),
                    "reasoning_tokens": r.get("reasoning_tokens"),
                    "peak_vram_mib": r.get("peak_vram_mib"),
                    "ram_peak_gib": r.get("ram_peak_gib"),
                    "valid": f"{r.get('retrieval_score')}/{r.get('retrieval_total')}" if r.get("retrieval_score") is not None else None,
                    "error": r.get("error"),
                }
            )
    fields = [
        "test", "scenario", "arm", "run", "status", "prompt_tokens", "completion_tokens",
        "prefill_tok_s", "decode_tok_s", "ttft_ms", "aggregate_tok_s", "avg_per_req_tok_s",
        "median_ttft_ms", "cached_tokens", "reasoning_tokens", "peak_vram_mib", "ram_peak_gib",
        "valid", "error",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def parse_tests(raw: str) -> list[str]:
    tests: list[str] = []
    for part in raw.split(","):
        t = part.strip().upper()
        if t and t not in tests:
            tests.append(t)
    valid = {"A", "B", "C", "D", "E"}
    unknown = [t for t in tests if t not in valid]
    if unknown:
        raise SystemExit(f"Unknown test(s): {unknown}; valid: {sorted(valid)}")
    return tests or ["A", "B", "C", "D"]


def main() -> int:
    ap = argparse.ArgumentParser(description="Swift / multi-agent benchmark suite for Qwen4-35B-A3B")
    ap.add_argument("--url", default="http://127.0.0.1:18099")
    ap.add_argument("--model", default="")
    ap.add_argument("--api-key", default="local")
    ap.add_argument("--engine-label", default="strata-qwen4-35b-a3b")
    ap.add_argument("--config", default="", help="engine run config JSON to record in metadata")
    ap.add_argument("--server-log", default="")
    ap.add_argument("--engine-log", default="")
    ap.add_argument("--tests", default="A,B,C,D,E")
    ap.add_argument("--out", default="")
    ap.add_argument("--timeout", type=float, default=1800.0)
    ap.add_argument("--sampler-interval", type=float, default=0.5)
    ap.add_argument("--test-a-runs", type=int, default=2)
    ap.add_argument("--test-a-max-tokens", type=int, default=800)
    ap.add_argument("--test-b-waves", type=int, default=2)
    ap.add_argument("--test-d-reps", type=int, default=2)
    ap.add_argument("--test-e-targets", type=int, nargs="+", default=[350000, 450000])
    ap.add_argument("--test-e-max-tokens", type=int, default=512)
    ap.add_argument("--fail-on-error", action="store_true")
    args = ap.parse_args()

    args.tests = parse_tests(args.tests)
    if args.out:
        out_path = pathlib.Path(args.out)
    else:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        out_path = REPO / "results" / "swift-2026-12" / f"{slugify(args.engine_label)}-{stamp}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Swift benchmark suite -> {out_path}", flush=True)
    meta = collect_metadata(args)
    args.metadata = meta
    model = meta.get("resolved_model") or args.model
    result: dict[str, Any] = {
        "schema_version": 1,
        "suite": "swift-2026-12",
        "created_at": now_iso(),
        "metadata": meta,
        "tests": {},
    }

    def save() -> None:
        result["updated_at"] = now_iso()
        write_json(out_path, result)
        write_summary_csv(result, out_path.with_suffix(".csv"))

    endpoint_ok = False
    for path in ("/v1/models", "/v1/status"):
        ep = meta.get("endpoints", {}).get(path)
        if isinstance(ep, dict) and not ep.get("error"):
            endpoint_ok = True
            break
    if not model:
        endpoint_ok = False
    if not endpoint_ok:
        err = "endpoint unavailable or no model id (could not read /v1/models or /v1/status)"
        for t in args.tests:
            result["tests"][t] = {"status": "FAIL", "error": err}
        save()
        print(f"FAIL: {err}", flush=True)
        return 2

    print(f"model={model} engine_label={args.engine_label}", flush=True)
    save()

    runners = {"A": run_test_a, "B": run_test_b, "C": run_test_c, "D": run_test_d, "E": run_test_e}
    for t in args.tests:
        try:
            print(f"===== Test {t} =====", flush=True)
            result["tests"][t] = runners[t](args, model)
        except Exception as exc:
            import traceback

            tb = traceback.format_exc()
            result["tests"][t] = {"status": "FAIL", "error": f"{type(exc).__name__}: {exc}", "traceback": tb[-4000:]}
            print(f"Test {t} crashed: {type(exc).__name__}: {exc}", flush=True)
        save()
        print(f"Test {t} -> {result['tests'][t].get('status')}", flush=True)

    save()
    statuses = {t: result["tests"].get(t, {}).get("status") for t in args.tests}
    print(f"saved: {out_path}", flush=True)
    print(f"summary: {out_path.with_suffix('.csv')}", flush=True)
    print(f"statuses: {statuses}", flush=True)
    if args.fail_on_error and any(s != "OK" for s in statuses.values()):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
