"""T16 quality checks for Strata Q4_K_XL old vs Unsloth Dynamic v3.5.

Modes:
  six  - six-problem suite at reasoning_effort off/high/xhigh (temp 0.7,
         top_p 0.9, seed 42, max_tokens 32768, budget 20000 for high/xhigh),
         same problems/answers as scripts/t6-six-problems.py; reports
         correctness, completion tokens, reasoning chars.
  json - prompt-only strict JSON Schema task (20 objects, validated client-side,
         effort off, temp 0.7, top_p 0.9, seed 42, max_tokens 16384).

OpenAI-compatible streaming client used against the Strata server on 18099.
"""
import argparse
import importlib.util
import json
import os
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def call(url, model, messages, max_tokens, effort=None, budget=0, temperature=0.7,
         top_p=0.9, seed=42, timeout=1800):
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": top_p,
        "seed": seed,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if effort:
        payload["reasoning_effort"] = effort
    if budget:
        payload["reasoning_budget_tokens"] = budget
    req = urllib.request.Request(
        url + "/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    t0 = time.time()
    first = None
    content, reasoning = [], []
    usage = {}
    finish = None
    with urllib.request.urlopen(req, timeout=timeout) as r:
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
            if obj.get("usage"):
                usage = obj["usage"]
            for ch in obj.get("choices") or []:
                if ch.get("finish_reason"):
                    finish = ch["finish_reason"]
                d = ch.get("delta") or {}
                piece = d.get("content") or ""
                think = d.get("reasoning_content") or d.get("reasoning") or ""
                if (piece or think) and first is None:
                    first = time.time() - t0
                if piece:
                    content.append(piece)
                if think:
                    reasoning.append(think)
    total = time.time() - t0
    return {
        "content": "".join(content),
        "reasoning": "".join(reasoning),
        "usage": usage or {},
        "wall_s": round(total, 2),
        "t_first_s": None if first is None else round(first, 2),
        "finish_reason": finish,
    }


def run_six(url, model, reps, max_tokens, budget):
    six = _load("t6six", os.path.join(HERE, "scripts", "t6-six-problems.py"))
    rows = []
    for effort in ("off", "high", "xhigh"):
        for rep in range(1, reps + 1):
            bud = budget if effort in ("high", "xhigh") else 0
            r = call(url, model, [{"role": "user", "content": six.PROMPT}],
                     max_tokens=max_tokens, effort=effort, budget=bud)
            correct, ans = six.score(r["content"])
            usage = r["usage"]
            ct = usage.get("completion_tokens")
            dec = round((ct - 1) / (r["wall_s"] - r["t_first_s"]), 1) if ct and r["t_first_s"] and r["wall_s"] > r["t_first_s"] else None
            row = {
                "label": f"{effort}-{rep}", "effort": effort, "rep": rep,
                "wall_s": r["wall_s"], "t_first_s": r["t_first_s"],
                "completion_tokens": ct, "prompt_tokens": usage.get("prompt_tokens"),
                "decode_tok_s": dec,
                "reasoning_chars": len(r["reasoning"]),
                "reasoning_token_estimate": max(0, (len(r["reasoning"]) + 3) // 4),
                "content_chars": len(r["content"]),
                "finish_reason": r["finish_reason"],
                "correct": correct, "of": 6, "answer": ans,
                "answer_sha256_len": len(r["content"]),
            }
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    return rows


JSON_SCHEMA = {
    "type": "array",
    "minItems": 20,
    "maxItems": 20,
    "items": {
        "type": "object",
        "required": ["service", "region", "replicas", "enabled", "tags"],
        "properties": {
            "service": {"type": "string", "pattern": "^svc-(?:[1-9]|1[0-9]|20)$"},
            "region": {"type": "string", "enum": ["us-east", "us-west", "eu-central", "ap-south"]},
            "replicas": {"type": "integer", "minimum": 1, "maximum": 16},
            "enabled": {"type": "boolean"},
            "tags": {"type": "array", "minItems": 2, "maxItems": 4, "items": {"type": "string"}},
        },
    },
}
JSON_INSTRUCTION = (
    "Task: Return ONLY a valid JSON array of exactly 20 distinct system-configuration "
    "objects that conforms to the JSON Schema below. No markdown fences, no explanation. "
    "Use service names svc-1 through svc-20 exactly once each.\nJSON Schema:\n"
    + json.dumps(JSON_SCHEMA, separators=(",", ":"))
)


def validate_json_text(text):
    s = text.strip()
    if s.startswith("```"):
        return False, "markdown_fence"
    start = s.find("[")
    end = s.rfind("]")
    if start < 0 or end < start:
        return False, "no_array"
    try:
        arr = json.loads(s[start:end + 1])
    except Exception as e:
        return False, f"json_parse: {e}"
    if not isinstance(arr, list) or len(arr) != 20:
        return False, f"array_len {len(arr) if isinstance(arr, list) else type(arr)}"
    names = []
    regions = {"us-east", "us-west", "eu-central", "ap-south"}
    for i, o in enumerate(arr):
        if not isinstance(o, dict):
            return False, f"item {i} not object"
        for k in ("service", "region", "replicas", "enabled", "tags"):
            if k not in o:
                return False, f"item {i} missing {k}"
        if not isinstance(o["service"], str):
            return False, f"item {i} service not string"
        names.append(o["service"])
        if o["region"] not in regions:
            return False, f"item {i} region {o['region']}"
        if not isinstance(o["replicas"], int) or isinstance(o["replicas"], bool) or not (1 <= o["replicas"] <= 16):
            return False, f"item {i} replicas {o['replicas']}"
        if not isinstance(o["enabled"], bool):
            return False, f"item {i} enabled not bool"
        if not isinstance(o["tags"], list) or not (2 <= len(o["tags"]) <= 4) or not all(isinstance(t, str) for t in o["tags"]):
            return False, f"item {i} tags"
    want = {f"svc-{i}" for i in range(1, 21)}
    if set(names) != want or len(names) != 20:
        return False, "service set mismatch"
    return True, "schema valid"


def run_json(url, model, reps, max_tokens):
    rows = []
    for rep in range(1, reps + 1):
        r = call(url, model, [{"role": "user", "content": JSON_INSTRUCTION}],
                 max_tokens=max_tokens, effort="off")
        ok, why = validate_json_text(r["content"])
        usage = r["usage"]
        row = {
            "label": f"json-{rep}", "rep": rep, "valid": ok, "why": why,
            "wall_s": r["wall_s"], "t_first_s": r["t_first_s"],
            "completion_tokens": usage.get("completion_tokens"),
            "reasoning_chars": len(r["reasoning"]),
            "answer_chars": len(r["content"]),
            "finish_reason": r["finish_reason"],
            "answer_head": r["content"][:200],
        }
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18099")
    ap.add_argument("--model", required=True)
    ap.add_argument("--mode", required=True, choices=["six", "json"])
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=32768)
    ap.add_argument("--budget", type=int, default=20000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.mode == "six":
        rows = run_six(a.url, a.model, a.reps, a.max_tokens, a.budget)
    else:
        rows = run_json(a.url, a.model, a.reps, a.max_tokens)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
