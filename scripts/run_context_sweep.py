#!/usr/bin/env python3
"""Calibrated cross-engine context sweep for Qwen4-35B-A3B.

Targets any OpenAI-compatible /v1/chat/completions server (llama.cpp,
Basalt-RTX40, Strata, or a custom label) and runs a standardized context-range
sweep with stdlib only:

  * exact token calibration to the 90-95% fill target for each tier, using the
    server /tokenize endpoint when available (binary search, +/-1% of target)
    and a max_tokens=1 usage-based fallback otherwise (up to 2 corrective
    passes)
  * deterministic synthetic engineering/log haystack (same content for every
    engine) with 3 needle facts embedded at 10%, 50%, and 90% depth
  * 3 mandatory measurements per tier:
      1. Cold prefill + 3-depth multi-needle (streamed SSE: TTFT, token/s)
      2. Filled-context decode (decode tokens generated while the calibrated
         haystack is live in the KV cache; never an empty prompt)
      3. Warm prefix + ~1K appended tokens (TTFT, warm decode)
  * nvidia-smi VRAM/power/temp snapshots around each tier (optional/graceful)
  * JSON + Markdown summary artifacts, never overwriting existing files

Does not modify existing results. Use --dry-run to print the plan without a
live server.
"""

import argparse
import datetime as dt
import json
import math
import os
import platform
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

CORE_TIERS = [4096, 32768, 65536, 131072, 262144]
FULL_LADDER = [4096, 16384, 32768, 65536, 131072, 196608, 262144]
TIER_LABELS = {
    4096: "4K",
    16384: "16K",
    32768: "32K",
    65536: "64K",
    131072: "128K",
    196608: "192K",
    262144: "256K/262K",
}
NEEDLE_DEPTHS = [0.10, 0.50, 0.90]
SEED = 20261219

EXPECTED_FACTS = {
    "service_codename": "CEDAR-HARBOR",
    "incident_id": "INC-40917",
    "bound_port": 18427,
    "failover_region": "eu-north-2",
    "checksum": "a91f4c",
    "recovery_token": "RT-58231",
}
EXPECTED_KEYS = list(EXPECTED_FACTS.keys())

FACT_10 = (
    "ENGINEERING RECORD [depth 10%]: The service codename is CEDAR-HARBOR and the "
    "incident ID is INC-40917. Retain both values for the final synthesis question."
)
FACT_50 = (
    "ENGINEERING RECORD [depth 50%]: The bound port is 18427 and the failover region "
    "is eu-north-2. Retain both values for the final synthesis question."
)
FACT_90 = (
    "ENGINEERING RECORD [depth 90%]: The checksum is a91f4c and the recovery token is "
    "RT-58231. Retain both values for the final synthesis question."
)
FINAL_QUESTION = (
    "Return ONLY one JSON object with exactly these keys: \"service_codename\", "
    "\"incident_id\", \"bound_port\", \"failover_region\", \"checksum\", "
    "\"recovery_token\". Use the values recorded in the document above; bound_port "
    "must be an integer. No markdown fences, no commentary."
)

FILLER_SUBJECTS = [
    "the northern freight corridor", "the municipal water archive",
    "the coastal weather buoy", "the regional rail timetable",
    "the eastern grain depot", "the harbor crane schedule",
    "the alpine relay station", "the central records office",
    "the valley irrigation canal", "the southern bus terminal",
    "the metro power substation", "the regional telemetry gateway",
]
FILLER_PREDICATES = [
    "logged steady throughput during the overnight inspection",
    "reported minor delays after the scheduled maintenance window",
    "archived all backup logs in the secondary storage vault",
    "confirmed the calibration checklist completed on time",
    "scheduled an additional review for the following quarter",
    "stored sensor readings in twelve monthly bundles",
    "noted normal vibration levels across monitored units",
    "updated the inventory ledger before the evening shift ended",
    "documented two routine replacements of worn sealing rings",
    "verified backup power transfer during the monthly drill",
    "recorded an elevated queue depth during the batch window",
    "rebalanced traffic away from the degraded replica",
]
FILLER_TAGS = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel"]


def now_iso():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def api_root(base_url):
    b = (base_url or "").strip().rstrip("/")
    if b.endswith("/v1"):
        b = b[:-3]
    return b


def chat_url(base_url):
    return api_root(base_url) + "/v1/chat/completions"


def tokenize_url(base_url):
    return api_root(base_url) + "/tokenize"


def _headers(api_key):
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    return headers


def _post_json(url, payload, api_key, timeout):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=_headers(api_key), method="POST"
    )
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return {
                "ok": True, "http_status": resp.status, "json": json.loads(body),
                "error": "", "wall_s": round(time.monotonic() - t0, 4),
            }
    except urllib.error.HTTPError as exc:
        try:
            err = exc.read().decode("utf-8", "replace")[:1500]
        except Exception:
            err = str(exc)
        return {"ok": False, "http_status": exc.code, "json": None, "error": err,
                "wall_s": round(time.monotonic() - t0, 4)}
    except Exception as exc:
        return {"ok": False, "http_status": None, "json": None,
                "error": f"{type(exc).__name__}: {exc}", "wall_s": round(time.monotonic() - t0, 4)}


def tokenize_count(base_url, text, api_key, timeout):
    """Count tokens using the server /tokenize endpoint; returns (count, error)."""
    for payload in ({"content": text, "parse_special": True}, {"content": text}):
        res = _post_json(tokenize_url(base_url), payload, api_key, timeout)
        if res["ok"] and isinstance(res.get("json"), dict):
            toks = res["json"].get("tokens")
            if isinstance(toks, list):
                return len(toks), ""
        last_err = res.get("error") or f"HTTP {res.get('http_status')}"
    return None, last_err


def gpu_snapshot():
    try:
        out = subprocess.check_output(
            ["nvidia-smi",
             "--query-gpu=memory.used,memory.free,power.draw,temperature.gpu",
             "--format=csv,noheader,nounits"],
            timeout=10, text=True, stderr=subprocess.STDOUT,
        ).strip()
        line = out.splitlines()[0] if out else ""
        parts = [p.strip() for p in line.split(",")]
        def fl(i):
            try:
                return float(parts[i])
            except Exception:
                return None
        return {
            "available": True,
            "memory_used_mib": fl(0),
            "memory_free_mib": fl(1),
            "power_w": fl(2),
            "temp_c": fl(3),
            "time": now_iso(),
        }
    except Exception as exc:
        return {"available": False, "error": f"{type(exc).__name__}: {exc}", "time": now_iso()}


def make_filler_line(rng, idx):
    subj = rng.choice(FILLER_SUBJECTS)
    pred = rng.choice(FILLER_PREDICATES)
    tag = rng.choice(FILLER_TAGS)
    node = f"node-{rng.randint(1, 96):02d}"
    load = rng.randint(11, 97)
    seq = rng.randint(1000, 9999)
    return f"Log {idx:06d} [{tag}/{node}]: {subj} {pred} (load={load}%, seq={seq})."


def build_haystack(num_blocks):
    """Deterministic engineering/log haystack with facts at 10/50/90% block depth."""
    num_blocks = max(12, int(num_blocks))
    rng = random.Random(SEED)

    def clamp_fact_index(raw, lo, hi):
        return max(lo, min(hi, raw))

    i10 = clamp_fact_index(int(num_blocks * 0.10), 0, num_blocks - 3)
    i50 = clamp_fact_index(int(num_blocks * 0.50), i10 + 1, num_blocks - 2)
    i90 = clamp_fact_index(int(num_blocks * 0.90), i50 + 1, num_blocks - 1)
    facts = {i10: FACT_10, i50: FACT_50, i90: FACT_90}
    lines = []
    for idx in range(num_blocks):
        if idx in facts:
            lines.append(facts[idx])
        lines.append(make_filler_line(rng, idx + 1))
    return "\n".join(lines), {"depth_10_block": i10, "depth_50_block": i50, "depth_90_block": i90}


def build_sweep_prompt(num_blocks, tier, nonce=None):
    if not nonce:
        nonce = f"CTXSWEEP-{tier:06d}"
    haystack, positions = build_haystack(num_blocks)
    content = f"Benchmark nonce {nonce}.\n\n{haystack}\n\n{FINAL_QUESTION}"
    return content, positions


def build_append_text(num_blocks, tier):
    rng = random.Random(SEED + tier + 7)
    lines = [f"APPENDED AGENT STEP (tier {tier}): continuation of the operating log."]
    for idx in range(max(1, int(num_blocks))):
        lines.append(make_filler_line(rng, 900000 + idx))
    lines.append("End of appended note. Summarize the appended note briefly and end with WARM_ACK.")
    return "\n".join(lines)


def build_sample_chunk(chars=8000):
    rng = random.Random(SEED + 99)
    out = []
    total = 0
    idx = 0
    while total < chars:
        line = make_filler_line(rng, idx + 1)
        out.append(line)
        total += len(line) + 1
        idx += 1
    return "\n".join(out)


def plan_tiers(tiers, fill_ratio, reserve_tokens, max_tokens):
    plan = []
    for tier in tiers:
        requested = int(tier * fill_ratio)
        target = max(1, min(requested, tier - reserve_tokens))
        band_lo = int(math.ceil(tier * 0.90))
        band_hi = int(math.floor(tier * 0.95))
        in_band = band_lo <= target <= band_hi
        plan.append({
            "tier": tier,
            "tier_label": TIER_LABELS.get(tier, str(tier)),
            "target_prompt_tokens": target,
            "requested_fill_tokens": requested,
            "fill_ratio_requested": fill_ratio,
            "target_fill_pct": round(100.0 * target / tier, 2),
            "band_90_95_tokens": [band_lo, band_hi],
            "in_90_95_band": in_band,
            "capped_by_reserve_tokens": target < requested,
            "reserve_tokens": reserve_tokens,
            "max_tokens": max_tokens,
            "prompt_plus_max_tokens_fits": target + max_tokens <= tier,
        })
    return plan


def payload_for(model, content, max_tokens, effort, temperature, seed, cache_prompt, stream=True,
                top_p=0.95, top_k=64, min_p=0.0, effort_style="chat-template"):
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": top_p,
        "min_p": min_p,
        "seed": seed,
        "cache_prompt": cache_prompt,
        "stream": stream,
    }
    if top_k and top_k > 0:
        payload["top_k"] = top_k
    if effort_style == "chat-template":
        payload["chat_template_kwargs"] = {"reasoning_effort": effort}
    elif effort_style == "top-level":
        payload["reasoning_effort"] = effort
    elif effort_style == "deepseek":
        low = str(effort).strip().lower()
        if low in ("off", "none", "false", "0"):
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        else:
            try:
                payload["chat_template_kwargs"] = {"reasoning_effort": int(effort)}
            except Exception:
                payload["chat_template_kwargs"] = {"reasoning_effort": effort}
    else:
        raise ValueError(f"unknown effort_style: {effort_style}")
    if stream:
        payload["stream_options"] = {"include_usage": True}
    return payload


def _consume_obj(rec, obj):
    if not isinstance(obj, dict):
        return
    if obj.get("error"):
        rec["error"] = str(obj.get("error"))[:1000]
        rec["ok"] = False
    if isinstance(obj.get("timings"), dict) and obj["timings"]:
        rec["timings"].update(obj["timings"])
    if isinstance(obj.get("usage"), dict) and obj["usage"]:
        rec["usage"].update(obj["usage"])
    for choice in obj.get("choices") or []:
        if not isinstance(choice, dict):
            continue
        if choice.get("finish_reason"):
            rec["finish_reason"] = choice["finish_reason"]
        delta = choice.get("delta")
        message = choice.get("message")
        if isinstance(delta, dict):
            rc = delta.get("reasoning_content")
            if rc is None:
                rc = delta.get("reasoning")
            if isinstance(rc, str):
                rec["reasoning"] += rc
            c = delta.get("content")
            if isinstance(c, str):
                rec["content"] += c
        elif isinstance(message, dict):
            rc = message.get("reasoning_content")
            if rc is None:
                rc = message.get("reasoning")
            if isinstance(rc, str):
                rec["reasoning"] += rc
            c = message.get("content")
            if isinstance(c, str):
                rec["content"] += c


def request_stream(base_url, payload, api_key, timeout):
    url = chat_url(base_url)
    rec = {
        "ok": False, "http_status": None, "error": "", "content": "", "reasoning": "",
        "usage": {}, "timings": {}, "finish_reason": None, "chunks": 0,
        "ttft_s": None, "wall_s": None, "prompt_tokens": None, "completion_tokens": None,
        "reasoning_tokens": None, "server_prefill_tok_s": None, "server_decode_tok_s": None,
        "client_prefill_tok_s": None, "client_decode_tok_s": None,
        "prefill_tok_s": None, "decode_tok_s": None,
    }
    body = dict(payload)
    body["stream"] = True
    body["stream_options"] = {"include_usage": True}
    res = _stream_once(url, body, api_key, timeout, rec)
    if not res["ok"] and res.get("http_status") in (400, 422):
        body.pop("stream_options", None)
        res = _stream_once(url, body, api_key, timeout, rec)
    if not res["ok"] and res.get("http_status") in (400, 422):
        body = dict(payload)
        body["stream"] = False
        res = _stream_once(url, body, api_key, timeout, rec)
    return res


def _stream_once(url, payload, api_key, timeout, rec):
    t0 = time.monotonic()
    t_first = None
    rec.update({
        "ok": False, "http_status": None, "error": "", "content": "", "reasoning": "",
        "usage": {}, "timings": {}, "finish_reason": None, "chunks": 0,
    })
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=_headers(api_key), method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            rec["http_status"] = resp.status
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "application/json" in ctype and "event-stream" not in ctype:
                raw = resp.read().decode("utf-8", "replace")
                obj = json.loads(raw)
                rec["ok"] = True
                _consume_obj(rec, obj)
                if rec["content"] or rec["reasoning"]:
                    t_first = time.monotonic()
            else:
                rec["ok"] = True
                for raw_line in resp:
                    line = raw_line.decode("utf-8", "replace").strip()
                    if not line:
                        continue
                    if line.startswith("data:"):
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            obj = json.loads(data)
                        except Exception:
                            continue
                        rec["chunks"] += 1
                        before = len(rec["content"]) + len(rec["reasoning"])
                        _consume_obj(rec, obj)
                        after = len(rec["content"]) + len(rec["reasoning"])
                        if after > before and t_first is None:
                            t_first = time.monotonic()
                    elif line.startswith("{") and rec["chunks"] == 0:
                        try:
                            obj = json.loads(line)
                        except Exception:
                            continue
                        rec["chunks"] += 1
                        before = len(rec["content"]) + len(rec["reasoning"])
                        _consume_obj(rec, obj)
                        if len(rec["content"]) + len(rec["reasoning"]) > before and t_first is None:
                            t_first = time.monotonic()
    except urllib.error.HTTPError as exc:
        rec["http_status"] = exc.code
        try:
            rec["error"] = exc.read().decode("utf-8", "replace")[:2000]
        except Exception:
            rec["error"] = str(exc)
    except Exception as exc:
        rec["error"] = f"{type(exc).__name__}: {exc}"
    wall_s = time.monotonic() - t0
    usage = rec["usage"] if isinstance(rec["usage"], dict) else {}
    timings = rec["timings"] if isinstance(rec["timings"], dict) else {}
    rec["prompt_tokens"] = usage.get("prompt_tokens")
    rec["completion_tokens"] = usage.get("completion_tokens")
    details = usage.get("completion_tokens_details") or {}
    rec["reasoning_tokens"] = (
        details.get("reasoning_tokens") if isinstance(details, dict) else None
    )
    if rec["reasoning_tokens"] is None:
        rec["reasoning_tokens"] = usage.get("reasoning_tokens")
    rec["ttft_s"] = round(t_first - t0, 4) if t_first is not None else None
    rec["wall_s"] = round(wall_s, 4)
    def num(v):
        if isinstance(v, bool):
            return None
        return float(v) if isinstance(v, (int, float)) else None
    sp = num(timings.get("prompt_per_second"))
    sd = num(timings.get("predicted_per_second"))
    cp = None
    if rec["ttft_s"] is not None and rec["ttft_s"] > 0 and isinstance(rec["prompt_tokens"], (int, float)):
        cp = round(rec["prompt_tokens"] / rec["ttft_s"], 4)
    cd = None
    if (isinstance(rec["completion_tokens"], (int, float)) and rec["completion_tokens"] > 1
            and rec["ttft_s"] is not None and wall_s > rec["ttft_s"]):
        cd = round((rec["completion_tokens"] - 1) / (wall_s - rec["ttft_s"]), 4)
    rec["server_prefill_tok_s"] = round(sp, 4) if sp is not None else None
    rec["server_decode_tok_s"] = round(sd, 4) if sd is not None else None
    rec["client_prefill_tok_s"] = cp
    rec["client_decode_tok_s"] = cd
    rec["prefill_tok_s"] = rec["server_prefill_tok_s"] if rec["server_prefill_tok_s"] is not None else cp
    rec["decode_tok_s"] = rec["server_decode_tok_s"] if rec["server_decode_tok_s"] is not None else cd
    return rec


def find_json_object(text):
    if not isinstance(text, str):
        return None
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z0-9_+-]*\n?", "", s)
        s = re.sub(r"\n?```\s*$", "", s).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    candidates = []
    for m in re.finditer(r"\{[^{}]*\}", text):
        try:
            obj = json.loads(m.group(0))
        except Exception:
            continue
        if isinstance(obj, dict):
            candidates.append(obj)
    if not candidates:
        return None
    for obj in candidates:
        if set(EXPECTED_KEYS) <= set(obj.keys()):
            return obj
    return max(candidates, key=lambda o: len(set(o.keys()) & set(EXPECTED_KEYS)))


def value_matches(got, want):
    if got is None:
        return False
    if isinstance(want, int):
        try:
            return int(got) == want
        except Exception:
            return False
    return str(got).strip().lower() == str(want).strip().lower()


def score_effective(res):
    parsed = find_json_object(res.get("content") or "")
    scoring_source = "content"
    if parsed is None and res.get("finish_reason") == "length" and (res.get("reasoning") or "").strip():
        parsed = find_json_object(res.get("reasoning") or "")
        scoring_source = "reasoning_content_fallback" if parsed is not None else "content"
    if parsed is None:
        return {
            "depth_10": False, "depth_50": False, "depth_90": False, "all_3_pass": False,
            "scoring_source": scoring_source, "answer_json": None,
            "parse_error": "no JSON object with expected keys in content"
                            + (" or reasoning_content fallback" if scoring_source != "content" else ""),
            "content_preview": (res.get("content") or "")[:500],
            "reasoning_chars": len(res.get("reasoning") or ""),
            "finish_reason": res.get("finish_reason"),
        }
    d10 = (value_matches(parsed.get("service_codename"), EXPECTED_FACTS["service_codename"])
           and value_matches(parsed.get("incident_id"), EXPECTED_FACTS["incident_id"]))
    d50 = (value_matches(parsed.get("bound_port"), EXPECTED_FACTS["bound_port"])
           and value_matches(parsed.get("failover_region"), EXPECTED_FACTS["failover_region"]))
    d90 = (value_matches(parsed.get("checksum"), EXPECTED_FACTS["checksum"])
           and value_matches(parsed.get("recovery_token"), EXPECTED_FACTS["recovery_token"]))
    return {
        "depth_10": bool(d10), "depth_50": bool(d50), "depth_90": bool(d90),
        "all_3_pass": bool(d10 and d50 and d90),
        "scoring_source": scoring_source,
        "answer_json": parsed,
        "parse_error": "",
        "content_preview": (res.get("content") or "")[:500],
        "reasoning_chars": len(res.get("reasoning") or ""),
        "finish_reason": res.get("finish_reason"),
    }


def request_summary(res, extra=None):
    out = {
        "ok": bool(res.get("ok")), "http_status": res.get("http_status"),
        "error": res.get("error") or "",
        "finish_reason": res.get("finish_reason"),
        "wall_s": res.get("wall_s"), "ttft_s": res.get("ttft_s"),
        "prompt_tokens": res.get("prompt_tokens"),
        "completion_tokens": res.get("completion_tokens"),
        "reasoning_tokens": res.get("reasoning_tokens"),
        "prefill_tok_s": res.get("prefill_tok_s"),
        "server_prefill_tok_s": res.get("server_prefill_tok_s"),
        "client_prefill_tok_s": res.get("client_prefill_tok_s"),
        "decode_tok_s": res.get("decode_tok_s"),
        "server_decode_tok_s": res.get("server_decode_tok_s"),
        "client_decode_tok_s": res.get("client_decode_tok_s"),
        "timings": res.get("timings") or {},
        "usage": res.get("usage") or {},
        "content_preview": (res.get("content") or "")[:500],
        "reasoning_chars": len(res.get("reasoning") or ""),
    }
    if extra:
        out.update(extra)
    return out


def prompt_acceptance(tier, target, band_lo, band_hi, actual):
    """Check calibrated prompt_tokens against target band.

    For tiers where the 90-95% band is reachable, actual must land inside the
    band. For small tiers capped by reserve_tokens/max_tokens (e.g. 4K/16K with
    default reserve 2048), accept landing within +/-2% of the capped target.
    """
    if not isinstance(actual, int) or actual <= 0:
        return False, "missing/invalid prompt_tokens in usage"
    if band_lo <= target <= band_hi:
        ok = band_lo <= actual <= band_hi
        if ok:
            return True, ""
        return False, f"actual prompt_tokens {actual} outside 90-95% band [{band_lo}, {band_hi}]"
    tol = max(16, int(target * 0.02))
    ok = abs(actual - target) <= tol
    if ok:
        return True, ""
    return False, f"actual prompt_tokens {actual} outside capped target {target} +/-{tol}"


def calibrate_blocks_with_tokenize(base_url, tier, target_tokens, api_key, timeout, nonce=None):
    """Binary search block count so /tokenize count lands within +/-1% of target."""
    calls = 0
    def measure(n_blocks):
        nonlocal calls
        text, _ = build_sweep_prompt(n_blocks, tier, nonce)
        calls += 1
        count, err = tokenize_count(base_url, text, api_key, timeout)
        return count, err, text

    small_n = 20
    small_count, err, _ = measure(small_n)
    if small_count is None:
        return None, {"ok": False, "error": f"tokenize endpoint failed: {err}", "calls": calls}
    per_block = max(1.0, small_count / float(small_n))
    n_est = max(12, int(round(max(1, target_tokens) / per_block)))
    lo = max(12, int(n_est * 0.70))
    hi = max(lo + 1, int(n_est * 1.40))
    c_lo, err, _ = measure(lo)
    if c_lo is None:
        return None, {"ok": False, "error": f"tokenize endpoint failed: {err}", "calls": calls}
    c_hi, err, _ = measure(hi)
    if c_hi is None:
        return None, {"ok": False, "error": f"tokenize endpoint failed: {err}", "calls": calls}
    guard = 0
    while c_lo > target_tokens and lo > 12 and guard < 8:
        hi, c_hi = lo, c_lo
        lo = max(12, lo // 2)
        c_lo, err, _ = measure(lo)
        if c_lo is None:
            return None, {"ok": False, "error": f"tokenize endpoint failed: {err}", "calls": calls}
        guard += 1
    while c_hi < target_tokens and guard < 16:
        lo, c_lo = hi, c_hi
        hi = max(hi + 1, int(hi * 1.5))
        c_hi, err, _ = measure(hi)
        if c_hi is None:
            return None, {"ok": False, "error": f"tokenize endpoint failed: {err}", "calls": calls}
        guard += 1
    if not (c_lo <= target_tokens <= c_hi):
        margin = max(16, int(target_tokens * 0.01))
        best_n = lo if abs(c_lo - target_tokens) <= abs(c_hi - target_tokens) else hi
        best_c = c_lo if best_n == lo else c_hi
        return best_n, {
            "ok": abs(best_c - target_tokens) <= margin, "calls": calls,
            "tokenize_tokens": best_c, "target_tokens": target_tokens,
            "bracket": [c_lo, c_hi], "blocks": best_n,
            "error": "" if abs(best_c - target_tokens) <= margin else "could not bracket target",
        }
    tolerance = max(4, int(target_tokens * 0.01))
    best = {"n": lo, "c": c_lo}
    if abs(c_hi - target_tokens) < abs(best["c"] - target_tokens):
        best = {"n": hi, "c": c_hi}
    iterations = 0
    while lo <= hi and iterations < 24:
        iterations += 1
        mid = (lo + hi) // 2
        c_mid, err, _ = measure(mid)
        if c_mid is None:
            return None, {"ok": False, "error": f"tokenize endpoint failed: {err}", "calls": calls}
        if abs(c_mid - target_tokens) < abs(best["c"] - target_tokens):
            best = {"n": mid, "c": c_mid}
        if abs(c_mid - target_tokens) <= tolerance:
            break
        if c_mid < target_tokens:
            lo = mid + 1
        else:
            hi = mid - 1
    return best["n"], {
        "ok": abs(best["c"] - target_tokens) <= tolerance,
        "calls": calls,
        "tokenize_tokens": best["c"],
        "target_tokens": target_tokens,
        "blocks": best["n"],
        "error": "" if abs(best["c"] - target_tokens) <= tolerance
                 else f"tokenize count {best['c']} outside +/-1% of {target_tokens}",
    }


def usage_fallback_tokens_per_char(base_url, model, effort, api_key, timeout, top_p=0.95, top_k=64, min_p=0.0, effort_style="chat-template"):
    sample = build_sample_chunk(8000)
    payload = payload_for(model, sample, 1, effort, 0.0, 42, cache_prompt=False, stream=True, top_p=top_p, top_k=top_k, min_p=min_p, effort_style=effort_style)
    res = request_stream(base_url, payload, api_key, timeout)
    pt = res.get("prompt_tokens")
    if res.get("ok") and isinstance(pt, (int, float)) and pt > 0 and sample:
        return float(pt) / float(len(sample)), res
    return None, res


def estimate_blocks_for_chars(chars_target, tier):
    per_block_chars = len(build_sweep_prompt(100, tier)[0]) / 100.0
    # fixed prompt overhead is small; solve approximately
    fixed = len(build_sweep_prompt(0 if False else 12, tier)[0]) - 12 * per_block_chars
    blocks = (chars_target - fixed) / max(1.0, per_block_chars)
    return max(12, int(round(blocks)))


def calibrate_append_blocks(base_url, tier, target_tokens, api_key, timeout):
    """Try tokenize endpoint for the appended warm suffix; rough estimate fallback."""
    def measure(n_blocks):
        text = build_append_text(n_blocks, tier)
        count, err = tokenize_count(base_url, text, api_key, timeout)
        return count, text
    small_n = 5
    small_count, _ = measure(small_n)
    if small_count is None or small_count <= 0:
        chars_target = target_tokens * 4.0
        per_block = len(build_append_text(20, tier)) / 20.0
        return max(1, int(round(chars_target / max(1.0, per_block)))), "char_estimate"
    per_block = max(1.0, small_count / float(small_n))
    n = max(1, int(round(target_tokens / per_block)))
    return n, "tokenize_endpoint"


def _vram_accumulator():
    return {"samples": []}


def _add_vram_sample(acc, label):
    snap = gpu_snapshot()
    snap["phase"] = label
    acc["samples"].append(snap)
    return snap


def _vram_summary(acc):
    used = [s.get("memory_used_mib") for s in acc["samples"]
            if s.get("available") and isinstance(s.get("memory_used_mib"), (int, float))]
    free = [s.get("memory_free_mib") for s in acc["samples"]
            if s.get("available") and isinstance(s.get("memory_free_mib"), (int, float))]
    power = [s.get("power_w") for s in acc["samples"]
             if s.get("available") and isinstance(s.get("power_w"), (int, float))]
    temp = [s.get("temp_c") for s in acc["samples"]
            if s.get("available") and isinstance(s.get("temp_c"), (int, float))]
    return {
        "samples": acc["samples"],
        "peak_used_mib": max(used) if used else None,
        "min_free_mib": min(free) if free else None,
        "peak_power_w": max(power) if power else None,
        "peak_temp_c": max(temp) if temp else None,
    }


def run_tier(args, tier, plan, api_key):
    tier_started = time.monotonic()
    acc = _vram_accumulator()
    row = {
        "tier": tier, "tier_label": plan["tier_label"],
        "target_prompt_tokens": plan["target_prompt_tokens"],
        "target_fill_pct": plan["target_fill_pct"],
        "band_90_95_tokens": plan["band_90_95_tokens"],
        "in_90_95_band": plan["in_90_95_band"],
        "capped_by_reserve_tokens": plan["capped_by_reserve_tokens"],
        "status": "FAIL", "error": "",
        "calibration": {}, "cold_prefill": None, "effective_context": None,
        "filled_context_decode": None, "warm_prefix_append": None,
        "vram": None, "duration_s": None,
    }
    _add_vram_sample(acc, "before_cold")
    tokenize_probe_count, tokenize_probe_err = tokenize_count(
        args.base_url, "calibration probe", api_key, min(30.0, args.timeout)
    )
    use_tokenize = tokenize_probe_count is not None
    cal = {
        "method": "tokenize_endpoint" if use_tokenize else "usage_fallback",
        "attempts": [],
        "target_prompt_tokens": plan["target_prompt_tokens"],
        "band_90_95_tokens": plan["band_90_95_tokens"],
    }
    if use_tokenize:
        cal["tokenize_probe_ok"] = True
        cal["tokenize_probe_tokens"] = tokenize_probe_count
    else:
        cal["tokenize_probe_ok"] = False
        cal["tokenize_probe_error"] = tokenize_probe_err

    cold_res = None
    cold_content = None
    final_blocks = None
    positions = None
    fallback_tpc = None
    fallback_sample_res = None
    if not use_tokenize:
        fallback_tpc, fallback_sample_res = usage_fallback_tokens_per_char(
            args.base_url, args.model, args.reasoning_effort, api_key, args.timeout,
            args.top_p, args.top_k, args.min_p, args.effort_style
        )
        cal["fallback_tokens_per_char"] = round(fallback_tpc, 6) if fallback_tpc else None
        cal["fallback_sample_ok"] = bool(fallback_sample_res.get("ok"))
        if fallback_sample_res.get("error"):
            cal["fallback_sample_error"] = fallback_sample_res["error"][:500]

    tokenize_target = plan["target_prompt_tokens"]
    last_actual = None
    last_tokenize_tokens = None
    blocks = None

    max_attempts = 3  # initial + up to 2 corrective passes
    for attempt in range(1, max_attempts + 1):
        attempt_info = {"attempt": attempt}
        attempt_nonce = f"CTXSWEEP-{tier:06d}-{os.urandom(4).hex()}"
        attempt_info["nonce"] = attempt_nonce
        if use_tokenize:
            blocks, cal_info = calibrate_blocks_with_tokenize(
                args.base_url, tier, max(50, tokenize_target), api_key, min(120.0, args.timeout),
                attempt_nonce,
            )
            attempt_info.update(cal_info)
            attempt_info["calibration_method"] = "tokenize_endpoint"
            if blocks is None:
                row["calibration"] = cal
                row["error"] = f"calibration failed: {cal_info.get('error')}"
                break
            last_tokenize_tokens = cal_info.get("tokenize_tokens")
        else:
            if attempt == 1 or blocks is None:
                if fallback_tpc and fallback_tpc > 0:
                    chars_target = plan["target_prompt_tokens"] / fallback_tpc
                    blocks = estimate_blocks_for_chars(chars_target, tier)
                else:
                    # crude fallback if calibration sample failed: ~4 chars/token
                    blocks = estimate_blocks_for_chars(plan["target_prompt_tokens"] * 4.0, tier)
            attempt_info["calibration_method"] = "usage_fallback"
            attempt_info["tokens_per_char"] = round(fallback_tpc, 6) if fallback_tpc else None
            attempt_info["blocks"] = blocks
            attempt_info["estimated_chars"] = len(build_sweep_prompt(blocks, tier, attempt_nonce)[0])
        content, positions = build_sweep_prompt(blocks, tier, attempt_nonce)
        payload = payload_for(
            args.model, content, args.max_tokens, args.reasoning_effort, 0.0, 42,
            cache_prompt=False, stream=True,
            top_p=args.top_p, top_k=args.top_k, min_p=args.min_p, effort_style=args.effort_style,
        )
        res = request_stream(args.base_url, payload, api_key, args.timeout)
        attempt_info.update({
            "ok": bool(res.get("ok")), "error": res.get("error") or "",
            "http_status": res.get("http_status"),
            "actual_prompt_tokens": res.get("prompt_tokens"),
            "completion_tokens": res.get("completion_tokens"),
            "finish_reason": res.get("finish_reason"),
            "wall_s": res.get("wall_s"), "ttft_s": res.get("ttft_s"),
        })
        cal["attempts"].append(attempt_info)
        if not res.get("ok"):
            row["calibration"] = cal
            row["error"] = f"cold request failed: {res.get('error')}"
            cold_res = res
            break
        actual = res.get("prompt_tokens")
        if isinstance(actual, int):
            last_actual = actual
            ok_band, reason = prompt_acceptance(
                tier, plan["target_prompt_tokens"],
                plan["band_90_95_tokens"][0], plan["band_90_95_tokens"][1], actual,
            )
            attempt_info["acceptance"] = {"accepted": ok_band, "reason": reason}
            if ok_band:
                cold_res = res
                cold_content = content
                final_blocks = blocks
                cal["accepted_attempt"] = attempt
                cal["actual_prompt_tokens"] = actual
                cal["actual_fill_pct"] = round(100.0 * actual / tier, 2)
                cal["in_90_95_band_actual"] = (
                    plan["band_90_95_tokens"][0] <= actual <= plan["band_90_95_tokens"][1]
                )
                cal["tokenize_tokens"] = last_tokenize_tokens
                break
            # corrective adjustment for next attempt
            if use_tokenize and isinstance(last_tokenize_tokens, (int, float)):
                overhead = actual - last_tokenize_tokens
                tokenize_target = max(50, plan["target_prompt_tokens"] - int(overhead))
            else:
                if isinstance(actual, int) and actual > 0 and blocks:
                    blocks = max(12, int(round(blocks * plan["target_prompt_tokens"] / actual)))
                    if use_tokenize:
                        tokenize_target = max(50, int(round(tokenize_target * plan["target_prompt_tokens"] / actual)))
        else:
            attempt_info["acceptance"] = {"accepted": False, "reason": "missing usage.prompt_tokens"}
        cold_res = res
        cold_content = content
        final_blocks = blocks

    cal["target_hit"] = "accepted_attempt" in cal
    row["calibration"] = cal
    if cold_res is None or not cold_res.get("ok"):
        row["vram"] = _vram_summary(acc)
        row["duration_s"] = round(time.monotonic() - tier_started, 2)
        if not row["error"]:
            row["error"] = (cold_res or {}).get("error") or "no calibrated cold response"
        return row

    _add_vram_sample(acc, "after_cold")
    row["cold_prefill"] = request_summary(cold_res, {
        "prompt_chars": len(cold_content or ""),
        "final_blocks": final_blocks,
        "needle_positions_blocks": positions,
        "server_prompt_ms": (cold_res.get("timings") or {}).get("prompt_ms"),
    })
    row["effective_context"] = score_effective(cold_res)
    if not cal.get("target_hit"):
        row["status"] = "FAIL"
        row["error"] = ("calibration did not hit the target band after "
                        f"{len(cal.get('attempts') or [])} attempt(s)")
    else:
        row["status"] = "OK" if cold_res.get("ok") and isinstance(cold_res.get("prompt_tokens"), int) else "FAIL"
    if row["status"] != "OK" and not row["error"]:
        row["error"] = "cold prefill request did not return token usage"

    # 2. Filled-context decode: same calibrated haystack prefix is live in KV cache.
    if args.skip_decode_probe:
        row["filled_context_decode"] = {"skipped": True, "reason": "--skip-decode-probe"}
    else:
        decode_suffix = (
            "\n\nNow write a detailed technical explanation of how log rotation and retention "
            "policies work in production systems. Keep writing a thorough explanation until "
            "you reach the requested length."
        )
        decode_content = (cold_content or "") + decode_suffix
        decode_payload = payload_for(
            args.model, decode_content, args.decode_tokens, args.reasoning_effort, args.temperature, 42,
            cache_prompt=True, stream=True,
            top_p=args.top_p, top_k=args.top_k, min_p=args.min_p, effort_style=args.effort_style,
        )
        dec_res = request_stream(args.base_url, decode_payload, api_key, args.timeout)
        _add_vram_sample(acc, "after_filled_decode")
        row["filled_context_decode"] = request_summary(dec_res, {
            "decode_tokens_target": args.decode_tokens,
            "prefix_chars_reused": len(cold_content or ""),
            "suffix_chars": len(decode_suffix),
            "content_preview": (dec_res.get("content") or "")[:500],
        })

    # 3. Warm prefix + ~1K appended tokens.
    if args.skip_warm:
        row["warm_prefix_append"] = {"skipped": True, "reason": "--skip-warm"}
    else:
        append_blocks, append_method = calibrate_append_blocks(
            args.base_url, tier, args.warm_append_tokens, api_key, min(60.0, args.timeout)
        )
        append_text = build_append_text(append_blocks, tier)
        append_suffix = (
            "\n\n--- APPENDED AGENT STEP ---\n" + append_text +
            "\nReply with one short sentence summarizing the appended note and end with the exact token WARM_ACK."
        )
        warm_content = (cold_content or "") + append_suffix
        warm_payload = payload_for(
            args.model, warm_content, args.max_tokens, args.reasoning_effort, 0.0, 42,
            cache_prompt=True, stream=True,
            top_p=args.top_p, top_k=args.top_k, min_p=args.min_p, effort_style=args.effort_style,
        )
        warm_res = request_stream(args.base_url, warm_payload, api_key, args.timeout)
        _add_vram_sample(acc, "after_warm_append")
        delta_tokens = None
        if isinstance(warm_res.get("prompt_tokens"), (int, float)) and isinstance(cold_res.get("prompt_tokens"), (int, float)):
            delta_tokens = warm_res.get("prompt_tokens") - cold_res.get("prompt_tokens")
        row["warm_prefix_append"] = request_summary(warm_res, {
            "append_tokens_target": args.warm_append_tokens,
            "append_calibration_method": append_method,
            "append_blocks": append_blocks,
            "append_chars": len(append_text),
            "delta_prompt_tokens_vs_cold": delta_tokens,
            "warm_ack_present": "WARM_ACK" in (warm_res.get("content") or ""),
        })

    _add_vram_sample(acc, "after_tier")
    row["vram"] = _vram_summary(acc)
    row["duration_s"] = round(time.monotonic() - tier_started, 2)
    return row


def format_int(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f"{int(round(v)):,}"
    return "N/A"


def format_float(v, digits=1):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f"{v:,.{digits}f}"
    return "N/A"


def render_markdown(result):
    lines = [
        f"# Context Sweep Summary — {result.get('engine')}",
        "",
        f"- engine: `{result.get('engine')}` | base_url: `{result.get('base_url')}` | model: `{result.get('model')}`",
        f"- timestamp: {result.get('timestamp')}",
        f"- fill_ratio: {result.get('protocol', {}).get('fill_ratio')} | reserve_tokens: {result.get('protocol', {}).get('reserve_tokens')} | max_tokens: {result.get('protocol', {}).get('max_tokens')} | decode_tokens: {result.get('protocol', {}).get('decode_tokens')} | warm_append_tokens: {result.get('protocol', {}).get('warm_append_tokens')}",
        "- needle depths: 10% / 50% / 90% (3-depth multi-needle; expected codename, incident ID, port, region, checksum, recovery token)",
        "",
        "| Context Tier | Target Fill (90-95%) | Engine / Config | Actual Prompt Tokens | Cold Prefill (tok/s & TTFT) | Filled-Context Decode (tok/s) | Warm Prefix + 1K Append (TTFT) | VRAM Peak / Free | Effective Context (3-Depth 10%/50%/90% & Multi-Needle) |",
        "|---|---|---|---:|---|---|---|---|---|",
    ]
    for row in result.get("runs", []):
        cal = row.get("calibration") or {}
        cold = row.get("cold_prefill") or {}
        dec = row.get("filled_context_decode") or {}
        warm = row.get("warm_prefix_append") or {}
        eff = row.get("effective_context") or {}
        vram = row.get("vram") or {}
        target_txt = (
            f"{cal.get('actual_fill_pct', row.get('target_fill_pct'))}% actual fill; "
            f"target {format_int(row.get('target_prompt_tokens'))} "
            f"(band {format_int((row.get('band_90_95_tokens') or [None, None])[0])}-"
            f"{format_int((row.get('band_90_95_tokens') or [None, None])[1])})"
        )
        if row.get("capped_by_reserve_tokens"):
            target_txt += " [capped by reserve]"
        engine_txt = f"{result.get('engine')} / {result.get('model')}"
        actual_txt = format_int(cal.get("actual_prompt_tokens", cold.get("prompt_tokens")))
        if cold.get("ok") or cold.get("prefill_tok_s") is not None:
            cold_txt = f"{format_float(cold.get('prefill_tok_s'), 1)} tok/s / {format_float(cold.get('ttft_s'), 2)} s TTFT"
        else:
            cold_txt = "N/A"
        if dec.get("skipped"):
            dec_txt = "skipped"
        elif dec:
            dec_txt = f"{format_float(dec.get('decode_tok_s'), 1)} tok/s (server={format_float(dec.get('server_decode_tok_s'), 1)}, client={format_float(dec.get('client_decode_tok_s'), 1)})"
        else:
            dec_txt = "N/A"
        if warm.get("skipped"):
            warm_txt = "skipped"
        elif warm:
            warm_txt = f"{format_float(warm.get('ttft_s'), 2)} s TTFT / {format_float(warm.get('decode_tok_s'), 1)} tok/s warm decode (delta+{format_int(warm.get('delta_prompt_tokens_vs_cold'))} tok)"
        else:
            warm_txt = "N/A"
        if vram.get("peak_used_mib") is not None or vram.get("min_free_mib") is not None:
            vram_txt = f"{format_int(vram.get('peak_used_mib'))} / {format_int(vram.get('min_free_mib'))} MiB"
        else:
            vram_txt = "N/A"
        if eff:
            eff_txt = (f"10%={'PASS' if eff.get('depth_10') else 'FAIL'} / "
                       f"50%={'PASS' if eff.get('depth_50') else 'FAIL'} / "
                       f"90%={'PASS' if eff.get('depth_90') else 'FAIL'} / "
                       f"all3={'PASS' if eff.get('all_3_pass') else 'FAIL'}")
            if eff.get("scoring_source") != "content":
                eff_txt += f" ({eff.get('scoring_source')})"
        else:
            eff_txt = "N/A"
        if row.get("status") != "OK":
            eff_txt += " [FAIL: " + (row.get("error") or "error")[:120].replace("|", "/") + "]"
        lines.append(
            f"| {row.get('tier_label')} ({format_int(row.get('tier'))}) | {target_txt} | {engine_txt} | "
            f"{actual_txt} | {cold_txt} | {dec_txt} | {warm_txt} | {vram_txt} | {eff_txt} |"
        )
    lines.extend([
        "",
        "> Generated by `scripts/run_context_sweep.py`. Values are measured on the live endpoint; "
        "N/A means not returned by the server. Never edit measured values manually.",
        "",
    ])
    return "\n".join(lines)


def persist(out_path, md_path, result):
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, out_path)
    with open(md_path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(render_markdown(result))
    os.replace(md_path + ".tmp", md_path)


def unique_paths(out_dir, stamp):
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, f"context-sweep-{stamp}")
    n = 0
    while True:
        suffix = "" if n == 0 else f"-{n}"
        json_path = base + suffix + ".json"
        md_path = base + suffix + ".md"
        if not os.path.exists(json_path) and not os.path.exists(md_path):
            return json_path, md_path
        n += 1


def dry_run_plan(plan, args, out_dir, stamp):
    json_path = os.path.join(out_dir, f"context-sweep-{stamp}.json")
    md_path = os.path.join(out_dir, f"context-sweep-{stamp}.md")
    print("Context sweep DRY RUN (no network requests; no files written)")
    print(f"engine: {args.engine}")
    print(f"base_url: {args.base_url}")
    print(f"model: {args.model}")
    print(f"reasoning_effort: {args.reasoning_effort}")
    print(f"fill_ratio: {args.fill_ratio} (band 90-95%)")
    print(f"reserve_tokens: {args.reserve_tokens}")
    print(f"max_tokens: {args.max_tokens}")
    print(f"decode_tokens: {args.decode_tokens}")
    print(f"warm_append_tokens: {args.warm_append_tokens}")
    print(f"warm_probe: {'off' if args.skip_warm else 'on'} | decode_probe: {'off' if args.skip_decode_probe else 'on'}")
    print("needle_depths: 10% / 50% / 90% (3-depth multi-needle)")
    print("calibration: /tokenize binary search (+/-1% of target), else usage_fallback with up to 2 corrective passes")
    print("")
    print("tier | target_prompt_tokens | target_fill_pct | 90-95%_band | reserve_tokens | prompt+max<=tier | needle_depths")
    for p in plan:
        band = p["band_90_95_tokens"]
        note = " [capped_by_reserve]" if p["capped_by_reserve_tokens"] else ""
        print(
            f"{p['tier_label']} ({p['tier']:,}) | {p['target_prompt_tokens']:,} | "
            f"{p['target_fill_pct']:.1f}%{note} | {band[0]:,}-{band[1]:,} | "
            f"{p['reserve_tokens']:,} | {p['prompt_plus_max_tokens_fits']} | "
            f"10%/50%/90% (blocks at 10%, 50%, 90%)"
        )
    small = [p for p in plan if not p["in_90_95_band"]]
    if small:
        print("")
        print("Note: small tiers below 32K are clamped by reserve_tokens so prompt+max_tokens<=tier;")
        print("      tiers >= 32K at default fill_ratio=0.92 and reserve=2048 land inside 90-95%.")
    print("")
    print(f"planned JSON: {json_path}")
    print(f"planned Markdown: {md_path}")


def main():
    ap = argparse.ArgumentParser(
        description="Calibrated cross-engine context sweep (4K-256K, 90-95% fill, "
                    "filled-context decode, warm prefix append, 3-depth multi-needle). "
                    "Stdlib only; targets any OpenAI-compatible server."
    )
    ap.add_argument("--engine", required=True,
                    help="required engine label, e.g. llamacpp, basalt-cuda13, strata")
    ap.add_argument("--base-url", default="http://127.0.0.1:18099",
                    help="server root or /v1 base URL (default http://127.0.0.1:18099)")
    ap.add_argument("--model", default="qwen4-35b-a3b-ukisai-gsq-rco-iq3_s")
    ap.add_argument("--api-key", default="local",
                    help="Bearer token (default local; empty string omits header)")
    ap.add_argument("--tiers", nargs="+", default=None,
                    help="tier token sizes (default core 5-point ladder: "
                         "4096,32768,65536,131072,262144); accept comma- or space-separated values")
    ap.add_argument("--full-ladder", action="store_true",
                    help="use full 7-point ladder: 4096,16384,32768,65536,131072,196608,262144")
    ap.add_argument("--fill-ratio", type=float, default=0.92,
                    help="target fill ratio of tier (default 0.92; target clamped to 90-95%% band "
                         "unless reserve_tokens forces a lower target)")
    ap.add_argument("--reserve-tokens", type=int, default=2048,
                    help="reserve headroom so prompt_tokens + max_tokens <= tier (default 2048)")
    ap.add_argument("--max-tokens", type=int, default=1024,
                    help="max_tokens for cold/needle and warm probes (default 1024)")
    ap.add_argument("--decode-tokens", type=int, default=256,
                    help="target/max tokens for filled-context decode probe (default 256)")
    ap.add_argument("--warm-append-tokens", type=int, default=1000,
                    help="approximate appended tokens for warm prefix test (default 1000)")
    ap.add_argument("--reasoning-effort", default="off",
                    help="reasoning effort value passed using --effort-style (default off)")
    ap.add_argument("--effort-style", default="top-level",
                    choices=["chat-template", "top-level", "deepseek"],
                    help="how to pass effort/thinking (default top-level)")
    ap.add_argument("--temperature", type=float, default=0.7,
                    help="temperature for filled-context decode probe (default 0.7)")
    ap.add_argument("--top-p", type=float, default=0.9)
    ap.add_argument("--top-k", type=int, default=0)
    ap.add_argument("--min-p", type=float, default=0.0)
    ap.add_argument("--skip-warm", action="store_true",
                    help="skip Warm Prefix + 1K Append test")
    ap.add_argument("--skip-decode-probe", action="store_true",
                    help="skip Filled-Context Decode probe")
    ap.add_argument("--out-dir", default="",
                    help="output directory (default results/qwen4-2026-12/<engine>/context-sweep)")
    ap.add_argument("--dry-run", action="store_true",
                    help="print planned tiers, calibrated target token counts, needle depths and output paths; "
                         "no live server needed")
    ap.add_argument("--timeout", type=float, default=1800.0)
    args = ap.parse_args()

    if args.tiers:
        try:
            raw_tiers = []
            for item in args.tiers:
                raw_tiers.extend(x.strip() for x in str(item).split(",") if x.strip())
            tiers = sorted({int(x) for x in raw_tiers})
        except Exception as exc:
            ap.error(f"invalid --tiers: {exc}")
    elif args.full_ladder:
        tiers = list(FULL_LADDER)
    else:
        tiers = list(CORE_TIERS)
    if not tiers or any(t <= 0 for t in tiers):
        ap.error("tiers must be positive integers")
    if not (0.90 <= args.fill_ratio <= 0.95):
        ap.error("--fill-ratio must be within 0.90-0.95 for calibrated 90-95% fill")
    if args.reserve_tokens < 0:
        ap.error("--reserve-tokens must be >= 0")
    if args.reserve_tokens < args.max_tokens:
        ap.error("--reserve-tokens must be >= --max-tokens so prompt_tokens + max_tokens <= tier")
    if args.max_tokens < 1 or args.decode_tokens < 1 or args.warm_append_tokens < 1:
        ap.error("token counts must be >= 1")

    engine_dir_name = args.engine.replace("/", "_").replace("\\", "_")
    out_dir = args.out_dir or os.path.join(
        "results", "qwen4-2026-12", engine_dir_name, "context-sweep"
    )
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    plan = plan_tiers(tiers, args.fill_ratio, args.reserve_tokens, args.max_tokens)

    if args.dry_run:
        dry_run_plan(plan, args, out_dir, stamp)
        return 0

    json_path, md_path = unique_paths(out_dir, stamp)
    started = time.monotonic()
    result = {
        "schema_version": 1,
        "suite": "qwen4-35b-a3b-cross-engine-context-sweep",
        "engine": args.engine,
        "base_url": args.base_url,
        "model": args.model,
        "timestamp": now_iso(),
        "dry_run": False,
        "protocol": {
            "tiers": tiers,
            "full_ladder": bool(args.full_ladder),
            "fill_ratio": args.fill_ratio,
            "fill_band": [0.90, 0.95],
            "reserve_tokens": args.reserve_tokens,
            "max_tokens": args.max_tokens,
            "decode_tokens": args.decode_tokens,
            "warm_append_tokens": args.warm_append_tokens,
            "reasoning_effort": args.reasoning_effort,
            "effort_style": args.effort_style,
            "temperature_decode": args.temperature,
            "top_p": args.top_p,
            "top_k": args.top_k,
            "min_p": args.min_p,
            "needle_depths": NEEDLE_DEPTHS,
            "expected_facts": EXPECTED_FACTS,
            "skip_warm": bool(args.skip_warm),
            "skip_decode_probe": bool(args.skip_decode_probe),
            "plan": plan,
            "calibration": {
                "primary": "/tokenize binary search to +/-1% of target",
                "fallback": "max_tokens=1 sample chunk usage measurement + up to 2 corrective passes",
                "acceptance": "actual prompt_tokens inside 90-95% of tier where reachable; "
                              "capped small tiers within +/-2% of reserve-capped target",
            },
            "sampling": {
                "cold_prefill_needle": {"temperature": 0.0, "top_p": args.top_p, "top_k": args.top_k,
                                        "min_p": args.min_p, "seed": 42, "cache_prompt": False},
                "filled_context_decode": {"temperature": args.temperature, "top_p": args.top_p,
                                          "top_k": args.top_k, "min_p": args.min_p,
                                          "seed": 42, "cache_prompt": True,
                                          "max_tokens": args.decode_tokens},
                "warm_prefix_append": {"temperature": 0.0, "top_p": args.top_p, "top_k": args.top_k,
                                       "min_p": args.min_p, "seed": 42, "cache_prompt": True,
                                       "max_tokens": args.max_tokens},
            },
        },
        "system": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "gpu_start": gpu_snapshot(),
        },
        "runs": [],
        "summary": {},
    }
    print(f"Context sweep starting: engine={args.engine} tiers={tiers}", flush=True)
    print(f"output JSON: {json_path}", flush=True)
    try:
        for p in plan:
            row = run_tier(args, p["tier"], p, args.api_key)
            result["runs"].append(row)
            ok = row.get("status") == "OK"
            eff = row.get("effective_context") or {}
            print(
                f"[{p['tier_label']}] status={row.get('status')} "
                f"prompt={row.get('calibration', {}).get('actual_prompt_tokens')} "
                f"prefill={((row.get('cold_prefill') or {}).get('prefill_tok_s'))} "
                f"decode={((row.get('filled_context_decode') or {}).get('decode_tok_s'))} "
                f"all3={eff.get('all_3_pass')} err={str(row.get('error'))[:100]}",
                flush=True,
            )
            result["summary"] = summarize(result)
            persist(json_path, md_path, result)
    finally:
        result["summary"] = summarize(result)
        result["duration_s"] = round(time.monotonic() - started, 2)
        persist(json_path, md_path, result)
        print(f"saved {json_path} and {md_path}", flush=True)
    return 0


def summarize(result):
    rows = result.get("runs", [])
    ok_rows = [r for r in rows if r.get("status") == "OK"]
    vrams = [r.get("vram") or {} for r in ok_rows]
    peaks = [v.get("peak_used_mib") for v in vrams if isinstance(v.get("peak_used_mib"), (int, float))]
    frees = [v.get("min_free_mib") for v in vrams if isinstance(v.get("min_free_mib"), (int, float))]
    return {
        "tiers_run": len(rows),
        "tiers_ok": len(ok_rows),
        "all_3_pass_tiers": sum(1 for r in rows if (r.get("effective_context") or {}).get("all_3_pass")),
        "vram_peak_used_mib": max(peaks) if peaks else None,
        "vram_min_free_mib": min(frees) if frees else None,
    }


if __name__ == "__main__":
    sys.exit(main())
