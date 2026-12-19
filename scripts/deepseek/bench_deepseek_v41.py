"""DeepSeek-V4.1-Flash-1214 local benchmark client (llama-server, 2026-12).

Follows the repository benchmark protocol: one server at a time, explicit
sampling parameters, cache_prompt=false with nonces, server timings plus
client wall clock, nvidia-smi/RAM sampling per cell, raw JSON kept, FAIL
rows recorded with error text. Quality cells: six-problem reasoning suite
(same as scripts/t5-reasoning.py), strict JSON output, a small Python code
task, identity, and a needle-in-a-haystack prompt sized to the context.
"""

import argparse
import csv
import datetime as dt
import json
import os
import platform
import random
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

try:
    import psutil
except Exception:  # pragma: no cover
    psutil = None

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

EXPECTED = {"A": 401, "B": 4, "C": 269, "D": 385, "E": 115, "F": 89}
SIX_BASE = """Solve all six problems. Check your arithmetic before answering.
A) How many integers n with 1 <= n <= 1000 are divisible by 3 or by 5, but not by both?
B) What is the length of the longest strictly increasing subsequence of [3,1,4,1,5,9,2,6,5,3,5]?
C) Find the smallest positive integer n such that n mod 7 = 3, n mod 11 = 5, and n mod 13 = 9.
D) What is the sum of all integers n from 1 to 100 inclusive that have an odd number of positive divisors?
E) What is the sum of the decimal digits of 2^100?
F) How many ways are there to climb 10 stairs if each step is 1 or 2 stairs?
Reply with ONLY a JSON object: {"A": <int>, "B": <int>, "C": <int>, "D": <int>, "E": <int>, "F": <int>}"""

NEEDLE_CODE = "48217"
NEEDLE_SENTENCE = (
    "IMPORTANT RECORD: The audit access code for the river station is 48217. "
    "Keep this code for the final question."
)
FILLER_SUBJECTS = [
    "the northern freight corridor", "the municipal water archive",
    "the coastal weather buoy", "the regional rail timetable",
    "the eastern grain depot", "the harbor crane schedule",
    "the alpine relay station", "the central records office",
    "the valley irrigation canal", "the southern bus terminal",
]
FILLER_PREDICATES = [
    "recorded steady throughput during the overnight inspection",
    "reported minor delays after the scheduled maintenance window",
    "kept all backup logs in the secondary storage vault",
    "confirmed that the calibration checklist was completed on time",
    "scheduled an additional review for the following quarter",
    "archived its sensor readings in twelve monthly bundles",
    "noted normal vibration levels across all monitored units",
    "updated its inventory ledger before the evening shift ended",
    "documented two routine replacements of worn sealing rings",
    "verified the backup power transfer during the monthly drill",
]


def now_iso():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sh(cmd, timeout=15):
    try:
        return subprocess.check_output(cmd, timeout=timeout, stderr=subprocess.STDOUT, text=True).strip()
    except Exception as exc:
        return f"ERR:{exc}"


def gpu_query():
    out = sh([
        "nvidia-smi",
        "--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu,power.draw,temperature.gpu,driver_version",
        "--format=csv,noheader,nounits",
    ])
    try:
        parts = [p.strip() for p in out.split(",")]
        return {
            "name": parts[0],
            "memory_total_mib": float(parts[1]),
            "memory_used_mib": float(parts[2]),
            "memory_free_mib": float(parts[3]),
            "util_pct": float(parts[4]),
            "power_w": float(parts[5]),
            "temp_c": float(parts[6]),
            "driver": parts[7],
        }
    except Exception:
        return {"raw": out}


def ram_query():
    if psutil is None:
        return {"raw": "psutil missing"}
    vm = psutil.virtual_memory()
    return {
        "total_gib": round(vm.total / 2**30, 2),
        "avail_gib": round(vm.available / 2**30, 2),
        "used_gib": round((vm.total - vm.available) / 2**30, 2),
        "percent": vm.percent,
    }


class Sampler(threading.Thread):
    def __init__(self, interval, llama_pid, out_csv):
        super().__init__(daemon=True)
        self.interval = interval
        self.llama_pid = llama_pid
        self.out_csv = out_csv
        self.cell = "idle"
        self.samples = []
        self.lock = threading.Lock()
        self.stop_evt = threading.Event()
        self.proc = None
        if psutil and llama_pid:
            try:
                self.proc = psutil.Process(llama_pid)
            except Exception:
                self.proc = None

    def take(self, cell):
        s = {"t": time.time(), "time": dt.datetime.now().strftime("%H:%M:%S.%f")[:-3], "cell": cell}
        g = gpu_query()
        s["gpu_used_mib"] = g.get("memory_used_mib")
        s["gpu_free_mib"] = g.get("memory_free_mib")
        s["gpu_util_pct"] = g.get("util_pct")
        s["gpu_power_w"] = g.get("power_w")
        s["gpu_temp_c"] = g.get("temp_c")
        r = ram_query()
        s["ram_used_gib"] = r.get("used_gib")
        s["ram_avail_gib"] = r.get("avail_gib")
        s["llama_ws_mib"] = None
        s["llama_priv_mib"] = None
        if self.proc is not None:
            try:
                mi = self.proc.memory_info()
                s["llama_ws_mib"] = round(mi.rss / 2**20, 1)
                s["llama_priv_mib"] = round(getattr(mi, "private", 0) / 2**20, 1) or None
            except Exception:
                pass
        return s

    def add(self, sample):
        with self.lock:
            self.samples.append(sample)

    def run(self):
        while not self.stop_evt.is_set():
            try:
                self.add(self.take(self.cell))
            except Exception:
                pass
            self.stop_evt.wait(self.interval)

    def start_cell(self, cell):
        self.cell = cell
        self.add(self.take(cell))

    def stop(self):
        self.stop_evt.set()
        self.join(timeout=5)
        if self.samples:
            keys = ["time", "cell", "gpu_used_mib", "gpu_free_mib", "gpu_util_pct", "gpu_power_w",
                    "gpu_temp_c", "ram_used_gib", "ram_avail_gib", "llama_ws_mib", "llama_priv_mib"]
            with open(self.out_csv, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore")
                w.writeheader()
                for s in self.samples:
                    w.writerow(s)

    def summary(self, cell=None):
        with self.lock:
            rows = [s for s in self.samples if cell is None or s["cell"] == cell]
        out = {"samples": len(rows)}
        for key in ("gpu_used_mib", "gpu_free_mib", "gpu_util_pct", "gpu_power_w", "gpu_temp_c",
                    "ram_used_gib", "ram_avail_gib", "llama_ws_mib", "llama_priv_mib"):
            vals = [s[key] for s in rows if isinstance(s.get(key), (int, float))]
            if vals:
                out[f"peak_{key}"] = round(max(vals), 1)
                out[f"min_{key}"] = round(min(vals), 1)
                out[f"mean_{key}"] = round(sum(vals) / len(vals), 1)
        return out


def http_json(url, timeout=15):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as exc:
        return {"error": str(exc)}


def make_prompt(target_tokens, seed=7):
    """Build a deterministic prose document with one needle near the middle."""
    rng = random.Random(seed)
    target_chars = int(target_tokens * 4.0)
    paras = []
    idx = 0
    while sum(len(p) for p in paras) < target_chars:
        idx += 1
        subj = rng.choice(FILLER_SUBJECTS)
        pred = rng.choice(FILLER_PREDICATES)
        extra = rng.choice(FILLER_SUBJECTS)
        pred2 = rng.choice(FILLER_PREDICATES)
        paras.append(f"Entry {idx:05d}: {subj} {pred}, while {extra} {pred2}.")
    joined = "\n".join(paras)
    half = len(joined) // 2
    cut = joined.rfind("\n", 0, half)
    if cut < 0:
        cut = half
    doc = joined[:cut] + "\n" + NEEDLE_SENTENCE + "\n" + joined[cut + 1:]
    prompt = (
        "Read the following archive log carefully.\n\n" + doc +
        "\n\nQuestion: What is the audit access code for the river station? "
        "Reply with ONLY the 5-digit code."
    )
    return prompt


def score_six(text):
    best = None
    for m in re.finditer(r"\{[^{}]*\}", text):
        try:
            obj = json.loads(m.group(0))
        except Exception:
            continue
        if all(k in obj for k in EXPECTED):
            best = obj
    if best is None:
        return 0, None
    n = 0
    for k, v in EXPECTED.items():
        try:
            if int(best.get(k)) == v:
                n += 1
        except Exception:
            pass
    return n, best


def stream_chat(url, payload, timeout):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{url}/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    res = {
        "status": "OK", "error": "", "http_status": None,
        "content": "", "reasoning": "", "usage": {}, "timings": {},
        "finish_reason": None, "chunks": 0, "tool_calls": 0,
    }
    t0 = time.time()
    first_any = None
    first_reasoning = None
    first_content = None
    raw_tail = []
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            res["http_status"] = r.status
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    obj = json.loads(data)
                except Exception:
                    continue
                res["chunks"] += 1
                if len(raw_tail) < 2:
                    raw_tail.append(data[:1000])
                if obj.get("error"):
                    res["status"] = "FAIL"
                    res["error"] = str(obj.get("error"))[:1000]
                if obj.get("timings"):
                    res["timings"] = obj["timings"]
                if obj.get("usage"):
                    res["usage"] = obj["usage"]
                for ch in obj.get("choices") or []:
                    if ch.get("finish_reason"):
                        res["finish_reason"] = ch["finish_reason"]
                    d = ch.get("delta") or {}
                    tnow = time.time() - t0
                    rc = d.get("reasoning_content")
                    if rc is None:
                        rc = d.get("reasoning")
                    if rc:
                        res["reasoning"] += rc
                        if first_reasoning is None:
                            first_reasoning = tnow
                        if first_any is None:
                            first_any = tnow
                    c = d.get("content")
                    if c:
                        res["content"] += c
                        if first_content is None:
                            first_content = tnow
                        if first_any is None:
                            first_any = tnow
                    if d.get("tool_calls"):
                        res["tool_calls"] += 1
                        if first_any is None:
                            first_any = tnow
    except urllib.error.HTTPError as exc:
        res["status"] = "FAIL"
        res["http_status"] = exc.code
        try:
            res["error"] = exc.read().decode("utf-8", "replace")[:2000]
        except Exception:
            res["error"] = str(exc)
    except Exception as exc:
        res["status"] = "FAIL"
        res["error"] = f"{type(exc).__name__}: {exc}"
    res["total_s"] = round(time.time() - t0, 4)
    res["ttft_s"] = round(first_any, 4) if first_any is not None else None
    res["t_first_reasoning_s"] = round(first_reasoning, 4) if first_reasoning is not None else None
    res["t_first_content_s"] = round(first_content, 4) if first_content is not None else None
    usage = res["usage"] if isinstance(res["usage"], dict) else {}
    prompt_n = usage.get("prompt_tokens")
    comp_n = usage.get("completion_tokens")
    res["prompt_tokens"] = prompt_n
    res["completion_tokens"] = comp_n
    details = usage.get("completion_tokens_details") or {}
    res["reasoning_tokens"] = details.get("reasoning_tokens")
    tm = res["timings"] if isinstance(res["timings"], dict) else {}
    if res["status"] == "OK":
        if prompt_n and res["ttft_s"]:
            res["wall_prefill_tok_s"] = round(prompt_n / max(res["ttft_s"], 1e-6), 1)
        if comp_n and res["ttft_s"] is not None and comp_n > 1 and res["total_s"] > res["ttft_s"]:
            res["wall_decode_tok_s"] = round((comp_n - 1) / max(res["total_s"] - res["ttft_s"], 1e-6), 1)
        if res["t_first_reasoning_s"] is not None and comp_n:
            pass
        if prompt_n and tm.get("prompt_per_second") is not None:
            res["prefill_tok_s"] = tm.get("prompt_per_second")
        else:
            res["prefill_tok_s"] = res.get("wall_prefill_tok_s")
        if tm.get("predicted_per_second") is not None:
            res["decode_tok_s"] = tm.get("predicted_per_second")
        else:
            res["decode_tok_s"] = res.get("wall_decode_tok_s")
    res["raw_tail"] = raw_tail
    return res


def add_cell_sample(sampler, cell):
    if sampler:
        sampler.add(sampler.take(cell))


def main():
    ap = argparse.ArgumentParser(description="DeepSeek-V4.1-Flash-1214 llama-server benchmark")
    ap.add_argument("--url", default="http://127.0.0.1:18097")
    ap.add_argument("--model", default="deepseek-v4.1-flash-1214")
    ap.add_argument("--engine-label", default="llama.cpp-b13400-DeepSeek-V4.1-Flash-1214-UD-IQ3_XXS")
    ap.add_argument("--config", default="", help="launch JSON (from start_deepseek_v41.ps1)")
    ap.add_argument("--server-log", default="")
    ap.add_argument("--llama-server", default="", help="llama-server.exe path for --version provenance")
    ap.add_argument("--llama-pid", type=int, default=0)
    ap.add_argument("--tests", default="smoke,identity,decode,prefill,reasoning,json,code")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=float, default=3600.0)
    ap.add_argument("--sampler-interval", type=float, default=1.0)
    ap.add_argument("--decode-reps", type=int, default=3)
    ap.add_argument("--decode-max-tokens", type=int, default=256)
    ap.add_argument("--prefill-targets", type=int, nargs="*", default=[8192, 28672])
    ap.add_argument("--prefill-max-tokens", type=int, default=32)
    ap.add_argument("--reasoning-reps", type=int, default=1)
    ap.add_argument("--reasoning-effort", type=int, default=75)
    ap.add_argument("--reasoning-max-tokens", type=int, default=16384)
    ap.add_argument("--reasoning-arms", default="off",
                    help="comma list of six-problem arms: on,off (default off for slow hosts)")
    ap.add_argument("--thinking-max-tokens", type=int, default=512)
    ap.add_argument("--json-max-tokens", type=int, default=512)
    ap.add_argument("--code-max-tokens", type=int, default=768)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    tests_req = [t.strip() for t in args.tests.split(",") if t.strip()]
    out_path = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    base_csv = os.path.splitext(out_path)[0] + ".csv"
    samples_csv = os.path.splitext(out_path)[0] + "-samples.csv"

    g0 = gpu_query()
    os_info = {}
    if psutil:
        vm = psutil.virtual_memory()
        os_info = {"ram_total_gib": round(vm.total / 2**30, 2), "ram_avail_gib": round(vm.available / 2**30, 2)}
    free_model_gb = None
    launch_cfg = None
    try:
        with open(args.config, "r", encoding="utf-8-sig") as fh:
            launch_cfg = json.load(fh)
        drive = os.path.splitdrive(launch_cfg.get("model", ""))[0] or "C:"
        free_model_gb = round(psutil.disk_usage(drive + "\\").free / 2**30, 2)
    except Exception:
        pass
    llama_ver = sh([args.llama_server, "--version"]) if args.llama_server else ""
    models = http_json(f"{args.url}/v1/models")
    props_raw = http_json(f"{args.url}/props")
    props = {k: props_raw.get(k) for k in ("model_alias", "total_slots", "modalities", "build_info") if isinstance(props_raw, dict) and k in props_raw}
    if isinstance(props_raw, dict) and isinstance(props_raw.get("default_generation_settings"), dict):
        props["n_ctx"] = props_raw["default_generation_settings"].get("n_ctx")
    if isinstance(props_raw, dict) and isinstance(props_raw.get("chat_template_caps"), dict):
        props["chat_template_caps"] = props_raw.get("chat_template_caps")

    meta = {
        "timestamp": now_iso(),
        "url": args.url,
        "engine_label": args.engine_label,
        "requested_model": args.model,
        "tests_requested": tests_req,
        "protocol": {
            "prefill_tok_s": "server timings.prompt_per_second (fallback prompt_tokens / t_first_token)",
            "decode_tok_s": "server timings.predicted_per_second (fallback (completion_tokens-1)/(total_s - ttft_s))",
            "cache_prompt": False,
            "sampling": {"temperature": 1.0, "top_p": 1.0, "top_k": 0, "min_p": 0.0, "seed": args.seed},
            "reasoning_cell_sampling": {"temperature": 0.7, "top_p": 0.9, "seed": args.seed},
            "noise_rule": "differences below 5% treated as noise (audit rule)",
            "vram_source": "nvidia-smi --query-gpu=memory.used (total board VRAM, includes ~1.9 GiB desktop)",
            "ram_source": "psutil total - available (Windows physical RAM)",
            "sampler_interval_s": args.sampler_interval,
        },
        "system": {
            "hostname": platform.node(),
            "platform": sys.platform,
            "python": platform.python_version(),
            "gpu": g0,
            "ram": ram_query(),
            "disk_free_gb_model_drive": free_model_gb,
        },
        "llama_server_version": llama_ver,
        "launch": launch_cfg,
        "endpoints": {
            "/v1/models": models,
            "/props": props,
        },
    }

    result = {
        "schema_version": 1,
        "suite": "deepseek-v41-2026-12",
        "created_at": now_iso(),
        "metadata": meta,
        "tests": {},
        "updated_at": now_iso(),
    }
    csv_rows = []

    def persist():
        result["updated_at"] = now_iso()
        tmp = out_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, out_path)
        fields = ["test", "run", "status", "prompt_tokens", "completion_tokens", "reasoning_tokens",
                  "ttft_ms", "total_s", "prefill_tok_s", "decode_tok_s", "finish_reason",
                  "peak_vram_mib", "ram_peak_gib", "correct", "of", "note"]
        with open(base_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            for row in csv_rows:
                w.writerow({k: row.get(k) for k in fields})

    def server_tail(n=50):
        if not args.server_log or not os.path.exists(args.server_log):
            return ""
        try:
            with open(args.server_log, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()
            return "".join(lines[-n:])[-6000:]
        except Exception as exc:
            return f"log read error: {exc}"

    def run_request(cell, payload, extra=None):
        if sampler:
            sampler.cell = cell
        res = stream_chat(args.url, payload, args.timeout)
        row = {
            "cell": cell,
            "status": res["status"],
            "error": res["error"],
            "http_status": res["http_status"],
            "prompt_tokens": res.get("prompt_tokens"),
            "completion_tokens": res.get("completion_tokens"),
            "reasoning_tokens": res.get("reasoning_tokens"),
            "ttft_ms": None if res.get("ttft_s") is None else round(res["ttft_s"] * 1000, 1),
            "t_first_reasoning_s": res.get("t_first_reasoning_s"),
            "t_first_content_s": res.get("t_first_content_s"),
            "total_s": res["total_s"],
            "prefill_tok_s": res.get("prefill_tok_s"),
            "decode_tok_s": res.get("decode_tok_s"),
            "wall_prefill_tok_s": res.get("wall_prefill_tok_s"),
            "wall_decode_tok_s": res.get("wall_decode_tok_s"),
            "finish_reason": res.get("finish_reason"),
            "chunks": res.get("chunks"),
            "usage": res.get("usage"),
            "timings": res.get("timings"),
            "server_log_tail": server_tail(35),
        }
        if extra:
            row.update(extra)
        if sampler:
            add_cell_sample(sampler, cell)
            row["sampling"] = sampler.summary(cell)
        row["content"] = res.get("content", "")
        row["reasoning_chars"] = len(res.get("reasoning", ""))
        row["reasoning_tail"] = res.get("reasoning", "")[-600:]
        row["raw_tail"] = res.get("raw_tail", [])
        return row

    def base_payload(messages, max_tokens, temperature=1.0, top_p=1.0, thinking=True, effort=None, extra=None):
        payload = {
            "model": args.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "top_p": top_p,
            "top_k": 0,
            "min_p": 0.0,
            "seed": args.seed,
            "stream": True,
            "stream_options": {"include_usage": True},
            "cache_prompt": False,
        }
        if thinking:
            payload["chat_template_kwargs"] = {"reasoning_effort": effort if effort is not None else args.reasoning_effort}
        else:
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        if extra:
            payload.update(extra)
        return payload

    def csv_add(test, run, row, note="", correct=None, of=None):
        sm = row.get("sampling") or {}
        csv_rows.append({
            "test": test, "run": run, "status": row.get("status"),
            "prompt_tokens": row.get("prompt_tokens"),
            "completion_tokens": row.get("completion_tokens"),
            "reasoning_tokens": row.get("reasoning_tokens"),
            "ttft_ms": row.get("ttft_ms"), "total_s": row.get("total_s"),
            "prefill_tok_s": row.get("prefill_tok_s"), "decode_tok_s": row.get("decode_tok_s"),
            "finish_reason": row.get("finish_reason"),
            "peak_vram_mib": sm.get("peak_gpu_used_mib"),
            "ram_peak_gib": sm.get("peak_ram_used_gib"),
            "correct": correct, "of": of, "note": note,
        })

    sampler = Sampler(args.sampler_interval, args.llama_pid or None, samples_csv)
    sampler.start_cell("idle_before")
    sampler.start()

    try:
        if "smoke" in tests_req:
            payload = base_payload([{"role": "user", "content": "Reply with exactly: DEEPSEEK_V41_OK"}],
                                   32, temperature=0.0, top_p=1.0, thinking=False)
            row = run_request("smoke", payload)
            ok = row.get("status") == "OK" and "DEEPSEEK_V41_OK" in row.get("content", "")
            row["correct"] = ok
            row["note"] = "thinking off; expects exact DEEPSEEK_V41_OK"
            result["tests"]["smoke"] = {
                "status": "OK" if ok else "FAIL",
                "description": "Short identity-free connectivity smoke test, thinking off",
                "run": row,
            }
            csv_add("smoke", 1, row, row["note"], correct=int(ok), of=1)
            print("smoke", row["status"], "ok=", ok, "content=", row.get("content", "")[:80], flush=True)
            persist()

        if "identity" in tests_req:
            payload = base_payload(
                [{"role": "user", "content": "Answer in one short sentence: which model are you and who developed you?"}],
                96, temperature=0.0, top_p=1.0, thinking=False)
            row = run_request("identity", payload)
            result["tests"]["identity"] = {
                "status": row["status"],
                "description": "Model self-identification (provenance check only, not a capability test)",
                "run": row,
            }
            csv_add("identity", 1, row, "identity")
            print("identity", row["status"], row.get("content", "")[:160], flush=True)
            persist()

        if "decode" in tests_req:
            runs = []
            for rep in range(1, args.decode_reps + 1):
                nonce = os.urandom(6).hex()
                prompt = (
                    f"Benchmark nonce {nonce}. Write a clear technical explanation of why NVMe SSDs "
                    "deliver much higher throughput and lower latency than spinning hard drives. "
                    "Keep writing until you reach the requested length."
                )
                payload = base_payload([{"role": "user", "content": prompt}], args.decode_max_tokens,
                                       temperature=1.0, top_p=1.0, thinking=False)
                row = run_request("decode", payload)
                row["run"] = rep
                row["nonce"] = nonce
                runs.append(row)
                csv_add("decode", rep, row, "thinking off; nonce in prompt; cache_prompt=false")
                print("decode", rep, row["status"], "decode_tok_s=", row.get("decode_tok_s"),
                      "comp=", row.get("completion_tokens"), "finish=", row.get("finish_reason"), flush=True)
                result["tests"]["decode"] = {
                    "status": "OK" if all(r["status"] == "OK" for r in runs) else "FAIL",
                    "description": "Decode throughput, thinking off, 256-token cap, recommended sampling",
                    "method": {"prompt": "unique nonce + technical explanation request", "max_tokens": args.decode_max_tokens,
                               "temperature": 1.0, "top_p": 1.0, "top_k": 0, "min_p": 0.0, "seed": args.seed,
                               "cache_prompt": False, "reps": args.decode_reps},
                    "runs": runs,
                }
                persist()

        if "prefill" in tests_req:
            runs = []
            for idx, target in enumerate(args.prefill_targets, 1):
                prompt = make_prompt(target, seed=7 + idx)
                payload = base_payload([{"role": "user", "content": prompt}], args.prefill_max_tokens,
                                       temperature=0.0, top_p=1.0, thinking=False)
                row = run_request("prefill", payload)
                row["target_tokens"] = target
                row["prompt_chars"] = len(prompt)
                row["correct"] = NEEDLE_CODE in row.get("content", "")
                row["note"] = f"needle-in-haystack target ~{target} tokens; expects {NEEDLE_CODE}"
                runs.append(row)
                csv_add("prefill", idx, row, row["note"], correct=int(row["correct"]), of=1)
                print("prefill", idx, row["status"], "prompt_tokens=", row.get("prompt_tokens"),
                      "prefill_tok_s=", row.get("prefill_tok_s"), "needle_ok=", row["correct"],
                      "total_s=", row.get("total_s"), flush=True)
                result["tests"]["prefill"] = {
                    "status": "OK" if all(r["status"] == "OK" for r in runs) else "FAIL",
                    "description": "Cold prefill + needle retrieval at sized prompts, thinking off",
                    "method": {"targets": args.prefill_targets, "needle_code": NEEDLE_CODE,
                               "max_tokens": args.prefill_max_tokens, "temperature": 0.0,
                               "cache_prompt": False, "seed": args.seed},
                    "runs": runs,
                }
                persist()

        if "reasoning" in tests_req:
            runs = []
            arms_req = [a.strip() for a in args.reasoning_arms.split(",") if a.strip()]
            arm_specs = [(a, a == "on", args.reasoning_max_tokens if a == "on" else 1024) for a in arms_req]
            for rep in range(1, args.reasoning_reps + 1):
                nonce = os.urandom(4).hex()
                for arm, thinking, max_tok in arm_specs:
                    arm_name = "thinking_on" if thinking else "thinking_off"
                    prompt = SIX_BASE if thinking else f"Benchmark nonce {nonce}.\n" + SIX_BASE
                    payload = base_payload([{"role": "user", "content": prompt}], max_tok,
                                           temperature=0.7, top_p=0.9, thinking=thinking)
                    row = run_request("reasoning", payload)
                    correct, ans = score_six(row.get("content", ""))
                    row["run"] = rep
                    row["arm"] = arm_name
                    row["correct"] = correct
                    row["of"] = len(EXPECTED)
                    row["answer_json"] = ans
                    runs.append(row)
                    csv_add("reasoning", rep, row, arm_name, correct=correct, of=len(EXPECTED))
                    print("reasoning", rep, arm_name, row["status"], "correct=", correct, "/6",
                          "reasoning_chars=", row["reasoning_chars"], "completion=", row.get("completion_tokens"),
                          "total_s=", row.get("total_s"), flush=True)
                    result["tests"]["reasoning"] = {
                        "status": "OK",
                        "description": "Six-problem reasoning suite (same as scripts/t5-reasoning.py)",
                        "method": {"expected": EXPECTED, "temperature": 0.7, "top_p": 0.9, "seed": args.seed,
                                   "arms": arm_specs, "reasoning_effort_on": args.reasoning_effort,
                                   "max_tokens_on": args.reasoning_max_tokens, "max_tokens_off": 1024,
                                   "reps": args.reasoning_reps, "cache_prompt": False},
                        "runs": runs,
                    }
                    persist()

        if "thinking" in tests_req:
            payload = base_payload(
                [{"role": "user", "content": "Compute 17 * 23. Think briefly, then reply with only the final number."}],
                args.thinking_max_tokens, temperature=0.7, top_p=0.9, thinking=True)
            row = run_request("thinking", payload)
            row["correct"] = "391" in row.get("content", "")
            result["tests"]["thinking"] = {
                "status": "OK" if row["status"] == "OK" else "FAIL",
                "description": "Short arithmetic probe with thinking ON (effort 75), thinking path and speed only",
                "method": {"max_tokens": args.thinking_max_tokens, "temperature": 0.7, "top_p": 0.9,
                           "seed": args.seed, "reasoning_effort": args.reasoning_effort},
                "run": row,
            }
            csv_add("thinking", 1, row, "17*23=391; thinking on", correct=int(row["correct"]), of=1)
            print("thinking", row["status"], "correct=", row["correct"], "reasoning_chars=", row["reasoning_chars"],
                  "completion=", row.get("completion_tokens"), "total_s=", row.get("total_s"), flush=True)
            persist()

        if "json" in tests_req:
            prompt = (
                "Return ONLY a valid JSON array of exactly 3 objects for the cities Tokyo, Lima and Cairo. "
                'Each object must have exactly these keys: "city" (string), "country" (string), '
                '"population_millions" (number), "timezone" (string). No markdown fences, no commentary, no trailing text.'
            )
            payload = base_payload([{"role": "user", "content": prompt}], args.json_max_tokens,
                                   temperature=0.7, top_p=0.9, thinking=False)
            row = run_request("json", payload)
            content = row.get("content", "").strip()
            valid = False
            parsed = None
            err = ""
            try:
                parsed = json.loads(content)
                if isinstance(parsed, list) and len(parsed) == 3:
                    need = {"city": str, "country": str, "population_millions": (int, float), "timezone": str}
                    valid = all(isinstance(o, dict) and set(o.keys()) == set(need.keys()) and
                                all(isinstance(o[k], t) for k, t in need.items()) for o in parsed)
                    if not valid:
                        err = "schema mismatch"
                else:
                    err = "not a 3-element list"
            except Exception as exc:
                err = f"json parse error: {exc}"
            row["correct"] = valid
            row["parse_error"] = err
            result["tests"]["json"] = {
                "status": "OK" if row["status"] == "OK" and valid else "FAIL",
                "description": "Strict JSON array generation and client-side schema validation, thinking off",
                "method": {"max_tokens": args.json_max_tokens, "temperature": 0.7, "top_p": 0.9, "seed": args.seed},
                "run": row,
                "parsed": parsed,
            }
            csv_add("json", 1, row, "strict JSON array; " + (err or "valid"), correct=int(valid), of=1)
            print("json", row["status"], "valid=", valid, err, flush=True)
            persist()

        if "code" in tests_req:
            prompt = (
                "Write a Python function named is_prime(n) that returns True if n is a prime integer and False otherwise. "
                "Output ONLY the Python code, with no markdown fences and no explanation."
            )
            payload = base_payload([{"role": "user", "content": prompt}], args.code_max_tokens,
                                   temperature=0.7, top_p=0.9, thinking=False)
            row = run_request("code", payload)
            raw_code = row.get("content", "")
            code = raw_code.strip()
            fenced = code.startswith("```")
            if fenced:
                code = re.sub(r"^```[a-zA-Z0-9]*\n?", "", code)
                code = re.sub(r"\n?```\s*$", "", code)
            compile_err = ""
            passed = 0
            cases = [(1, False), (2, True), (17, True), (21, False), (97, True), (100, False)]
            try:
                ns = {}
                compiled = compile(code, "<deepseek_code>", "exec")
                exec(compiled, ns)
                fn = ns.get("is_prime")
                if not callable(fn):
                    compile_err = "is_prime missing"
                else:
                    for n, want in cases:
                        got = fn(n)
                        if bool(got) == want:
                            passed += 1
                        else:
                            compile_err += f" is_prime({n})={got!r} want {want}"
            except Exception as exc:
                compile_err = f"{type(exc).__name__}: {exc}"
            row["correct"] = passed
            row["of"] = len(cases)
            row["fenced"] = fenced
            row["code_chars"] = len(code)
            row["compile_or_test_error"] = compile_err.strip()
            result["tests"]["code"] = {
                "status": "OK",
                "description": "Small Python code generation task, executed against 6 cases, thinking off",
                "method": {"max_tokens": args.code_max_tokens, "temperature": 0.7, "top_p": 0.9, "seed": args.seed,
                           "cases": cases, "note": "cap is part of the test; check finish_reason for truncation"},
                "run": row,
            }
            note_code = f"passed {passed}/{len(cases)}" + ("; " + compile_err.strip() if compile_err.strip() else "")
            csv_add("code", 1, row, note_code, correct=passed, of=len(cases))
            print("code", row["status"], "passed=", passed, "/", len(cases), "finish=", row.get("finish_reason"),
                  compile_err.strip()[:120], flush=True)
            persist()
    finally:
        sampler.cell = "idle_after"
        add_cell_sample(sampler, "idle_after")
        sampler.stop()
        result["sampling_summary"] = {
            "idle_before": sampler.summary("idle_before"),
            "cells": {c: sampler.summary(c) for c in sorted({s["cell"] for s in sampler.samples})},
            "idle_after": sampler.summary("idle_after"),
            "samples_csv": samples_csv,
        }
        persist()
        print("saved", out_path, flush=True)


if __name__ == "__main__":
    main()
