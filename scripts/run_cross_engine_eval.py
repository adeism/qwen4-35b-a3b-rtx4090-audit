#!/usr/bin/env python3
"""Unified cross-engine correctness gate and baseline decode client.

Targets any OpenAI-compatible /v1/chat/completions endpoint (llama.cpp,
Basalt-RTX40, Strata, or a custom label) and runs the repository's shared
correctness gate:

  * identity / chat-template sanity (content present, no special-token leak)
  * 17 * 23 = 391 reasoning probe
  * strict JSON 3-city schema validation
  * is_prime Python code generation + local 6-case execution
  * baseline 3-run decode timing (unique nonce, cache_prompt=false)

Stdlib only (urllib). Handles message.content and message.reasoning_content
cleanly and defaults max_tokens to 1024 so Qwen4-35B-A3B reasoning output is not truncated. Saves timestamped JSON with engine, base_url, model,
timestamp, metrics, checks and raw_timings; never touches existing files.
"""

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SPECIAL_TOKEN_RE = re.compile(
    r"<\|[^|>\n]{1,64}\|>|<｜[^｜>\n]{1,64}｜>|\[/?INST\]|<<?/?SYS>>|</?s>"
)
IS_PRIME_CASES = [(1, False), (2, True), (17, True), (21, False), (97, True), (100, False)]
SIX_KEYS = ("city", "country", "population_millions", "timezone")

STRICT_JSON_PROMPT = (
    "Return ONLY a valid JSON array of exactly 3 objects for the cities Tokyo, Lima and Cairo. "
    'Each object must have exactly these keys: "city" (string), "country" (string), '
    '"population_millions" (number), "timezone" (string). No markdown fences, no commentary, no trailing text.'
)
IS_PRIME_PROMPT = (
    "Write a Python function named is_prime(n) that returns True if n is a prime integer and False otherwise. "
    "Output ONLY the Python code, with no markdown fences and no explanation."
)
IDENTITY_PROMPT = "Answer in one short sentence: which model are you and who developed you?"
REASON_PROMPT = "Compute 17 * 23. Think briefly, then reply with only the final number."
DECODE_PROMPT = (
    "Benchmark nonce {nonce}. Write a clear technical explanation of why NVMe SSDs "
    "deliver much higher throughput and lower latency than spinning hard drives. "
    "Keep writing until you reach the requested length."
)


def now_iso():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def api_root(base_url):
    b = (base_url or "").strip().rstrip("/")
    if b.endswith("/v1"):
        b = b[:-3]
    return b


def chat_url(base_url):
    return api_root(base_url) + "/v1/chat/completions"


def num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def request_chat(base_url, payload, api_key, timeout):
    """POST /v1/chat/completions (prefer SSE streaming; fallback to JSON)."""
    url = chat_url(base_url)
    body_payload = dict(payload)
    body_payload["stream"] = True
    body_payload["stream_options"] = {"include_usage": True}
    result = _post_and_parse(url, body_payload, api_key, timeout)
    if not result["ok"] and result.get("http_status") in (400, 422):
        # Some OpenAI-compatible servers reject stream_options; retry without it.
        body_payload.pop("stream_options", None)
        result = _post_and_parse(url, body_payload, api_key, timeout)
    if not result["ok"] and result.get("http_status") in (400, 422):
        # Last-resort non-streaming compatibility path.
        body_payload = dict(payload)
        body_payload["stream"] = False
        result = _post_and_parse(url, body_payload, api_key, timeout)
    return result


def _headers(api_key):
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    return headers


def _timing_fields(res, t0, t_first, wall_s):
    usage = res.get("usage") if isinstance(res.get("usage"), dict) else {}
    timings = res.get("timings") if isinstance(res.get("timings"), dict) else {}
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    details = usage.get("completion_tokens_details") or {}
    reasoning_tokens = details.get("reasoning_tokens") if isinstance(details, dict) else None
    if reasoning_tokens is None:
        reasoning_tokens = usage.get("reasoning_tokens")
    res["prompt_tokens"] = prompt_tokens
    res["completion_tokens"] = completion_tokens
    res["reasoning_tokens"] = reasoning_tokens
    res["ttft_s"] = round(t_first - t0, 4) if t_first is not None else None
    res["wall_s"] = round(wall_s, 4)
    server_prefill = num(timings.get("prompt_per_second"))
    server_decode = num(timings.get("predicted_per_second"))
    client_prefill = None
    if res["ttft_s"] is not None and res["ttft_s"] > 0 and isinstance(prompt_tokens, (int, float)):
        client_prefill = round(prompt_tokens / res["ttft_s"], 2)
    client_decode = None
    if (isinstance(completion_tokens, (int, float)) and completion_tokens > 1
            and res["ttft_s"] is not None and wall_s > res["ttft_s"]):
        client_decode = round((completion_tokens - 1) / (wall_s - res["ttft_s"]), 2)
    res["server_prefill_tok_s"] = server_prefill
    res["server_decode_tok_s"] = server_decode
    res["client_prefill_tok_s"] = client_prefill
    res["client_decode_tok_s"] = client_decode
    res["prefill_tok_s"] = server_prefill if server_prefill is not None else client_prefill
    res["decode_tok_s"] = server_decode if server_decode is not None else client_decode
    return res


def _post_and_parse(url, payload, api_key, timeout):
    t0 = time.monotonic()
    t_first = None
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=_headers(api_key),
        method="POST",
    )
    rec = {
        "ok": False, "http_status": None, "error": "",
        "content": "", "reasoning": "", "usage": {}, "timings": {},
        "finish_reason": None, "chunks": 0,
    }
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            rec["http_status"] = resp.status
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "application/json" in ctype and "event-stream" not in ctype:
                raw = resp.read().decode("utf-8", "replace")
                obj = json.loads(raw)
                rec["ok"] = True
                _consume_json_object(rec, obj, t0, initial=(t_first is None))
                if t_first is None and (rec["content"] or rec["reasoning"]):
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
                        before_len = len(rec["content"]) + len(rec["reasoning"])
                        _consume_json_object(rec, obj, t0, initial=False)
                        after_len = len(rec["content"]) + len(rec["reasoning"])
                        if after_len > before_len and t_first is None:
                            t_first = time.monotonic()
                    elif line.startswith("{") and rec["chunks"] == 0:
                        try:
                            obj = json.loads(line)
                        except Exception:
                            continue
                        rec["chunks"] += 1
                        before_len = len(rec["content"]) + len(rec["reasoning"])
                        _consume_json_object(rec, obj, t0, initial=(t_first is None))
                        if len(rec["content"]) + len(rec["reasoning"]) > before_len and t_first is None:
                            t_first = time.monotonic()
                if not rec["usage"]:
                    rec["error"] = "stream returned no usage block (token counts unavailable)"
    except urllib.error.HTTPError as exc:
        rec["http_status"] = exc.code
        try:
            rec["error"] = exc.read().decode("utf-8", "replace")[:2000]
        except Exception:
            rec["error"] = str(exc)
    except Exception as exc:
        rec["error"] = f"{type(exc).__name__}: {exc}"
    wall_s = time.monotonic() - t0
    _timing_fields(rec, t0, t_first, wall_s)
    if rec["ok"] and not rec["usage"]:
        # Usage missing: still a protocol-level response, but token metrics stay null.
        rec["ok"] = True
    return rec


def _consume_json_object(rec, obj, t0, initial=False):
    if not isinstance(obj, dict):
        return
    if isinstance(obj.get("error"), (dict, str)) and obj.get("error"):
        rec["error"] = str(obj.get("error"))[:1000]
        rec["ok"] = False
    if isinstance(obj.get("timings"), dict) and obj["timings"]:
        rec["timings"].update(obj["timings"])
    if isinstance(obj.get("usage"), dict) and obj["usage"]:
        rec["usage"].update(obj["usage"])
    choices = obj.get("choices")
    if isinstance(choices, list):
        for choice in choices:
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


def base_payload(model, messages, max_tokens, effort, temperature=1.0, seed=42,
                 top_p=0.95, top_k=64, min_p=0.0, effort_style="chat-template"):
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": top_p,
        "min_p": min_p,
        "seed": seed,
        "cache_prompt": False,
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
    return payload


def strip_fences(text):
    code = (text or "").strip()
    if code.startswith("```"):
        code = re.sub(r"^```[a-zA-Z0-9_+-]*\n?", "", code)
        code = re.sub(r"\n?```\s*$", "", code)
    return code.strip()


def validate_city_json(content):
    try:
        parsed = json.loads((content or "").strip())
    except Exception as exc:
        return False, None, f"json parse error: {exc}"
    if not isinstance(parsed, list) or len(parsed) != 3:
        return False, parsed, "not a 3-element list"
    for obj in parsed:
        if not isinstance(obj, dict) or set(obj.keys()) != set(SIX_KEYS):
            return False, parsed, "object keys mismatch"
        if not isinstance(obj.get("city"), str) or not isinstance(obj.get("country"), str):
            return False, parsed, "city/country must be strings"
        if isinstance(obj.get("population_millions"), bool) or not isinstance(obj.get("population_millions"), (int, float)):
            return False, parsed, "population_millions must be a number"
        if not isinstance(obj.get("timezone"), str):
            return False, parsed, "timezone must be a string"
    return True, parsed, ""


def run_is_prime_local(content):
    raw = content or ""
    code = strip_fences(raw)
    fenced = raw.strip().startswith("```")
    detail = {
        "fenced": fenced, "code_chars": len(code), "passed": 0, "of": len(IS_PRIME_CASES),
        "stdout": "", "stderr": "", "returncode": None, "compile_or_test_error": "", "results": [],
    }
    if not code:
        detail["compile_or_test_error"] = "empty generated code"
        return detail
    runner = (
        code + "\n\nimport json as _json\n"
        "_cases = " + repr(IS_PRIME_CASES) + "\n"
        "_out = []\n"
        "for _n, _w in _cases:\n"
        "    try:\n"
        "        _got = bool(is_prime(_n))\n"
        "        _out.append({'n': _n, 'want': _w, 'got': _got, 'ok': _got == _w})\n"
        "    except Exception as _e:\n"
        "        _out.append({'n': _n, 'want': _w, 'got': None, 'ok': False, 'error': str(_e)})\n"
        "print(_json.dumps(_out))\n"
    )
    try:
        with tempfile.TemporaryDirectory(prefix="qwen4-cross-eval-") as td:
            path = os.path.join(td, "generated_is_prime.py")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(runner)
            proc = subprocess.run(
                [sys.executable, path], capture_output=True, text=True, timeout=20, cwd=td
            )
            detail["returncode"] = proc.returncode
            detail["stdout"] = (proc.stdout or "").strip()[:2000]
            detail["stderr"] = (proc.stderr or "").strip()[:2000]
            lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip()]
            if lines:
                try:
                    results = json.loads(lines[-1])
                    detail["results"] = results
                    detail["passed"] = sum(1 for r in results if r.get("ok"))
                except Exception as exc:
                    detail["compile_or_test_error"] = f"test runner output not JSON: {exc}"
            if proc.returncode != 0 and not detail["compile_or_test_error"]:
                detail["compile_or_test_error"] = f"runner exit code {proc.returncode}"
            if detail["passed"] != len(IS_PRIME_CASES) and not detail["compile_or_test_error"]:
                detail["compile_or_test_error"] = "one or more is_prime cases failed"
    except Exception as exc:
        detail["compile_or_test_error"] = f"{type(exc).__name__}: {exc}"
    return detail


def raw_timing_entry(name, res, include_preview=True):
    entry = {
        "request": name,
        "ok": bool(res.get("ok")),
        "http_status": res.get("http_status"),
        "error": res.get("error", ""),
        "finish_reason": res.get("finish_reason"),
        "wall_s": res.get("wall_s"),
        "ttft_s": res.get("ttft_s"),
        "prompt_tokens": res.get("prompt_tokens"),
        "completion_tokens": res.get("completion_tokens"),
        "reasoning_tokens": res.get("reasoning_tokens"),
        "server_prefill_tok_s": res.get("server_prefill_tok_s"),
        "server_decode_tok_s": res.get("server_decode_tok_s"),
        "client_prefill_tok_s": res.get("client_prefill_tok_s"),
        "client_decode_tok_s": res.get("client_decode_tok_s"),
        "prefill_tok_s": res.get("prefill_tok_s"),
        "decode_tok_s": res.get("decode_tok_s"),
        "timings": res.get("timings") or {},
        "usage": res.get("usage") or {},
        "content_chars": len(res.get("content") or ""),
        "reasoning_chars": len(res.get("reasoning") or ""),
    }
    if include_preview:
        content = res.get("content") or ""
        reasoning = res.get("reasoning") or ""
        entry["content_preview"] = content[:400]
        entry["reasoning_preview"] = reasoning[-400:]
        entry["content_sha256"] = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return entry


def mean(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    return round(sum(vals) / len(vals), 2) if vals else None


def stats(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    if not vals:
        return {"mean": None, "min": None, "max": None, "values": []}
    return {
        "mean": round(sum(vals) / len(vals), 2),
        "min": round(min(vals), 2),
        "max": round(max(vals), 2),
        "values": vals,
    }


def unique_output_path(out_dir, stem):
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, stem)
    path = base + ".json"
    n = 1
    while os.path.exists(path):
        path = f"{base}-{n}.json"
        n += 1
    return path


def main():
    ap = argparse.ArgumentParser(
        description="Unified cross-engine correctness gate and baseline decode client "
                    "(OpenAI-compatible /v1/chat/completions; stdlib only)."
    )
    ap.add_argument("--engine", required=True,
                    help="engine label, e.g. llamacpp, basalt, strata, or a custom label")
    ap.add_argument("--base-url", default="http://127.0.0.1:18099",
                    help="server root or /v1 base URL (default http://127.0.0.1:18099)")
    ap.add_argument("--model", default="qwen4-35b-a3b-ukisai-gsq-rco-iq3_s",
                    help="model id/alias sent in the request (default qwen4-35b-a3b-ukisai-gsq-rco-iq3_s)")
    ap.add_argument("--api-key", default="local",
                    help="Bearer token for the server (default local; empty string omits header)")
    ap.add_argument("--reasoning-effort", default="off",
                    help="reasoning effort value passed using --effort-style (default off)")
    ap.add_argument("--effort-style", default="top-level",
                    choices=["chat-template", "top-level", "deepseek"],
                    help="how to pass effort/thinking: chat_template_kwargs.reasoning_effort, "
                         "top-level reasoning_effort, or DeepSeek enable_thinking/reasoning_effort "
                         "(default top-level)")
    ap.add_argument("--temperature", type=float, default=0.7,
                    help="temperature for non-identity probes/decode (default 0.7)")
    ap.add_argument("--top-p", type=float, default=0.9)
    ap.add_argument("--top-k", type=int, default=0)
    ap.add_argument("--min-p", type=float, default=0.0)
    ap.add_argument("--out-dir", default="",
                    help="output directory (default results/qwen4-2026-12/<engine>/)")
    ap.add_argument("--max-tokens", type=int, default=1024,
                    help="max_tokens for probes and decode runs (default 1024; keeps reasoning headroom)")
    ap.add_argument("--decode-runs", type=int, default=3,
                    help="number of baseline decode timing runs (default 3)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--timeout", type=float, default=900.0)
    args = ap.parse_args()

    engine_dir_name = args.engine.replace("/", "_").replace("\\", "_")
    out_dir = args.out_dir or os.path.join("results", "qwen4-2026-12")
    timestamp = now_iso()
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = unique_output_path(out_dir, f"cross-engine-eval-{args.engine}-{stamp}")

    raw_timings = []
    checks = {}

    # 1. Identity & chat-template sanity probe
    print(f"[identity] POST {chat_url(args.base_url)} model={args.model}", flush=True)
    payload = base_payload(
        args.model, [{"role": "user", "content": IDENTITY_PROMPT}],
        args.max_tokens, args.reasoning_effort, temperature=0.0, seed=args.seed, top_p=args.top_p, top_k=args.top_k, min_p=args.min_p, effort_style=args.effort_style,
    )
    res = request_chat(args.base_url, payload, args.api_key, args.timeout)
    raw_timings.append(raw_timing_entry("identity", res))
    content = res.get("content") or ""
    special_match = SPECIAL_TOKEN_RE.findall(content)
    identity_passed = bool(res.get("ok") and content.strip() and not special_match)
    checks["identity"] = {
        "passed": identity_passed,
        "ok": bool(res.get("ok")),
        "observed_content": content,
        "special_token_leak": bool(special_match),
        "special_token_matches": special_match[:10],
        "mentions_model_hint": ('qwen' in content.lower()),
        "finish_reason": res.get("finish_reason"),
        "error": res.get("error") or "",
        "note": "No exact phrase is required; pass = response OK, non-empty content, "
                "and no special-token/template artifact leakage in content.",
    }
    print(f"[identity] passed={identity_passed} leak={bool(special_match)} "
          f"content={content[:120]!r}", flush=True)

    # 2. 17 x 23 arithmetic reasoning probe
    print("[reasoning_17x23] running", flush=True)
    payload = base_payload(
        args.model, [{"role": "user", "content": REASON_PROMPT}],
        args.max_tokens, args.reasoning_effort, temperature=args.temperature, seed=args.seed, top_p=args.top_p, top_k=args.top_k, min_p=args.min_p, effort_style=args.effort_style,
    )
    res = request_chat(args.base_url, payload, args.api_key, args.timeout)
    raw_timings.append(raw_timing_entry("reasoning_17x23", res))
    content = res.get("content") or ""
    passed_391 = bool(re.search(r"(?<!\d)391(?!\d)", content))
    checks["reasoning_17x23"] = {
        "passed": bool(res.get("ok") and passed_391),
        "ok": bool(res.get("ok")),
        "expected": 391,
        "observed_content": content,
        "reasoning_chars": len(res.get("reasoning") or ""),
        "completion_tokens": res.get("completion_tokens"),
        "finish_reason": res.get("finish_reason"),
        "error": res.get("error") or "",
    }
    print(f"[reasoning_17x23] passed={checks['reasoning_17x23']['passed']} "
          f"content={content[:80]!r}", flush=True)

    # 3. Strict JSON probe
    print("[strict_json] running", flush=True)
    payload = base_payload(
        args.model, [{"role": "user", "content": STRICT_JSON_PROMPT}],
        args.max_tokens, args.reasoning_effort, temperature=args.temperature, seed=args.seed, top_p=args.top_p, top_k=args.top_k, min_p=args.min_p, effort_style=args.effort_style,
    )
    res = request_chat(args.base_url, payload, args.api_key, args.timeout)
    raw_timings.append(raw_timing_entry("strict_json", res))
    valid, parsed, parse_err = validate_city_json(res.get("content") or "")
    if not res.get("ok"):
        parse_err = res.get("error") or "request failed"
    checks["strict_json"] = {
        "passed": bool(res.get("ok") and valid),
        "ok": bool(res.get("ok")),
        "valid_schema": bool(valid),
        "parse_error": parse_err,
        "observed_content": res.get("content") or "",
        "parsed": parsed,
        "finish_reason": res.get("finish_reason"),
        "error": res.get("error") or "",
        "expected_keys": list(SIX_KEYS),
        "expected_count": 3,
    }
    print(f"[strict_json] passed={checks['strict_json']['passed']} err={parse_err!r}", flush=True)

    # 4. is_prime code generation + local 6-case execution
    print("[is_prime] running", flush=True)
    payload = base_payload(
        args.model, [{"role": "user", "content": IS_PRIME_PROMPT}],
        args.max_tokens, args.reasoning_effort, temperature=args.temperature, seed=args.seed, top_p=args.top_p, top_k=args.top_k, min_p=args.min_p, effort_style=args.effort_style,
    )
    res = request_chat(args.base_url, payload, args.api_key, args.timeout)
    raw_timings.append(raw_timing_entry("is_prime", res))
    code_detail = run_is_prime_local(res.get("content") or "")
    is_prime_passed = bool(res.get("ok") and code_detail.get("passed") == len(IS_PRIME_CASES))
    checks["is_prime"] = {
        "passed": is_prime_passed,
        "ok": bool(res.get("ok")),
        "observed_content": res.get("content") or "",
        "finish_reason": res.get("finish_reason"),
        "error": res.get("error") or "",
        "cases": [{"n": n, "want": w} for n, w in IS_PRIME_CASES],
        "execution": code_detail,
    }
    print(f"[is_prime] passed={is_prime_passed} cases={code_detail.get('passed')}/"
          f"{code_detail.get('of')} err={code_detail.get('compile_or_test_error')!r}", flush=True)

    # 5. Baseline 3-run decode timing
    decode_runs = []
    for rep in range(1, max(1, args.decode_runs) + 1):
        nonce = os.urandom(6).hex()
        prompt = DECODE_PROMPT.format(nonce=nonce)
        payload = base_payload(
            args.model, [{"role": "user", "content": prompt}],
            args.max_tokens, args.reasoning_effort, temperature=args.temperature, seed=args.seed, top_p=args.top_p, top_k=args.top_k, min_p=args.min_p, effort_style=args.effort_style,
        )
        print(f"[decode {rep}/{args.decode_runs}] running max_tokens={args.max_tokens}", flush=True)
        res = request_chat(args.base_url, payload, args.api_key, args.timeout)
        timing_entry = raw_timing_entry(f"decode_{rep}", res)
        timing_entry["nonce"] = nonce
        raw_timings.append(timing_entry)
        decode_runs.append({
            "run": rep, "nonce": nonce, "ok": bool(res.get("ok")),
            "error": res.get("error") or "",
            "wall_s": res.get("wall_s"), "ttft_s": res.get("ttft_s"),
            "prompt_tokens": res.get("prompt_tokens"),
            "completion_tokens": res.get("completion_tokens"),
            "reasoning_tokens": res.get("reasoning_tokens"),
            "finish_reason": res.get("finish_reason"),
            "prefill_tok_s": res.get("prefill_tok_s"),
            "decode_tok_s": res.get("decode_tok_s"),
            "server_decode_tok_s": res.get("server_decode_tok_s"),
            "client_decode_tok_s": res.get("client_decode_tok_s"),
        })
        print(f"[decode {rep}/{args.decode_runs}] ok={res.get('ok')} "
              f"decode_tok_s={res.get('decode_tok_s')} "
              f"wall_s={res.get('wall_s')} completion={res.get('completion_tokens')}", flush=True)

    decode_ok = all(r["ok"] and (r.get("decode_tok_s") is not None) for r in decode_runs)
    decode_vals = [r.get("decode_tok_s") for r in decode_runs if isinstance(r.get("decode_tok_s"), (int, float))]
    checks["decode_baseline"] = {
        "passed": bool(decode_runs and decode_ok),
        "runs": len(decode_runs),
        "requested_runs": args.decode_runs,
        "max_tokens": args.max_tokens,
        "decode_tok_s": stats(decode_vals),
        "wall_s": stats([r.get("wall_s") for r in decode_runs]),
        "detail": decode_runs,
    }

    all_passed = all(bool(c.get("passed")) for c in checks.values())
    metrics = {
        "all_checks_passed": all_passed,
        "decode_runs": args.decode_runs,
        "decode_tok_s": checks["decode_baseline"]["decode_tok_s"],
        "decode_wall_s": checks["decode_baseline"]["wall_s"],
        "probe_walls_s": {
            name: next((e.get("wall_s") for e in raw_timings if e["request"] == name), None)
            for name in ("identity", "reasoning_17x23", "strict_json", "is_prime")
        },
        "sampling": {
            "temperature_identity": 0.0,
            "temperature_other_probes_and_decode": args.temperature,
            "top_p": args.top_p, "top_k": args.top_k, "min_p": args.min_p, "seed": args.seed,
            "reasoning_effort": args.reasoning_effort,
            "effort_style": args.effort_style,
            "max_tokens": args.max_tokens,
            "cache_prompt": False,
        },
        "protocol": {
            "transport": "SSE stream=true with stream_options.include_usage; JSON fallback",
            "content_fields": ["message.content", "message.reasoning_content / reasoning"],
            "is_prime_cases": len(IS_PRIME_CASES),
            "identity_special_token_pattern": SPECIAL_TOKEN_RE.pattern,
        },
    }
    result = {
        "engine": args.engine,
        "base_url": args.base_url,
        "model": args.model,
        "timestamp": timestamp,
        "metrics": metrics,
        "checks": checks,
        "raw_timings": raw_timings,
        "system": {"platform": platform.platform(), "python": platform.python_version()},
        "notes": [
            'Qwen4/Swift uses top-level reasoning_effort=off/low/medium/high/xhigh (no chat_template_kwargs needed).',
            "max_tokens defaults to 1024 so reasoning output does not truncate probes.",
            "Passing this gate does not replace the calibrated long-context sweep in scripts/run_context_sweep.py.",
        ],
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(f"all_checks_passed={all_passed} saved={out_path}", flush=True)
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
