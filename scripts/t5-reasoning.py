"""T5 six-problem reasoning A/B against a Strata OpenAI-compatible endpoint.

Same six problems / expected answers as scripts/ab-reasoning.py (audit 2026-12-07),
with --model so it also works for GSQ-RCO builds. Two runs per arm, temperature
0.7 / top_p 0.9 / seed 42, thinking reasoning_effort off/high/xhigh.
"""

import argparse
import json
import re
import time
import urllib.request

EXPECTED = {"A": 401, "B": 4, "C": 269, "D": 385, "E": 115, "F": 89}

BASE = """Solve all six problems. Check your arithmetic before answering.
A) How many integers n with 1 <= n <= 1000 are divisible by 3 or by 5, but not by both?
B) What is the length of the longest strictly increasing subsequence of [3,1,4,1,5,9,2,6,5,3,5]?
C) Find the smallest positive integer n such that n mod 7 = 3, n mod 11 = 5, and n mod 13 = 9.
D) What is the sum of all integers n from 1 to 100 inclusive that have an odd number of positive divisors?
E) What is the sum of the decimal digits of 2^100?
F) How many ways are there to climb 10 stairs if each step is 1 or 2 stairs?
Reply with ONLY a JSON object: {"A": <int>, "B": <int>, "C": <int>, "D": <int>, "E": <int>, "F": <int>}"""


def score(text):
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


def run(url, model, label, effort, budget, max_tokens):
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": BASE}],
        "max_tokens": max_tokens,
        "temperature": 0.7,
        "top_p": 0.9,
        "seed": 42,
        "reasoning_effort": effort,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if budget:
        payload["reasoning_budget_tokens"] = budget
    t0 = time.time()
    first = None
    reasoning, content = [], []
    usage = {}
    req = urllib.request.Request(
        f"{url}/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    with urllib.request.urlopen(req, timeout=1800) as r:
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
                d = ch.get("delta") or {}
                rc = d.get("reasoning_content")
                if rc is None:
                    rc = d.get("reasoning")
                if rc is not None:
                    reasoning.append(rc)
                    if first is None:
                        first = time.time() - t0
                if d.get("content"):
                    content.append(d["content"])
                    if first is None:
                        first = time.time() - t0
    wall = time.time() - t0
    text = "".join(content)
    rtext = "".join(reasoning)
    correct, ans = score(text)
    comp = usage.get("completion_tokens")
    return {
        "label": label,
        "effort": effort,
        "budget": budget,
        "wall_s": round(wall, 2),
        "t_first_s": None if first is None else round(first, 2),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": comp,
        "reasoning_chars": len(rtext),
        "content_chars": len(text),
        "decode_tok_s": round((comp or 0) / max(wall - (first or 0), 1e-6), 1) if comp else None,
        "correct": correct,
        "of": len(EXPECTED),
        "answer": ans,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18099")
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reps", type=int, default=2)
    args = ap.parse_args()

    arms = [
        ("off", "off", None, 1024),
        ("high", "high", 20000, 32768),
        ("xhigh", "xhigh", 20000, 32768),
    ]
    rows = []
    for rep in range(1, args.reps + 1):
        for name, effort, budget, max_tokens in arms:
            row = run(args.url, args.model, f"{name}-{rep}", effort, budget, max_tokens)
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False))
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2, ensure_ascii=False)
    print("saved", args.out)


if __name__ == "__main__":
    main()
