"""T6 six-problem smoke test (same problems/answers as D:\\basalt-rtx40\\ab-basalt.py).

Runs the six problems at reasoning_effort none and high against an
OpenAI-compatible endpoint and writes rows to --out (never overwrites the
Dec-7 baseline file).
"""

import argparse
import json
import re
import time
import urllib.request

EXPECTED = {"A": 401, "B": 4, "C": 269, "D": 385, "E": 115, "F": 89}
PROMPT = """Solve all six problems. Check your arithmetic before answering.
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
            o = json.loads(m.group(0))
        except Exception:
            continue
        if all(k in o for k in EXPECTED):
            best = o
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


def run(url, model, label, effort):
    p = {"model": model, "messages": [{"role": "user", "content": PROMPT}],
         "max_tokens": 32768, "temperature": 0.7, "top_p": 0.9,
         "reasoning_effort": effort,
         "stream": True, "stream_options": {"include_usage": True}}
    t0 = time.time()
    first = None
    content, reasoning = [], []
    usage = None
    req = urllib.request.Request(
        url + "/v1/chat/completions", data=json.dumps(p).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            d = line[5:].strip()
            if d == "[DONE]":
                break
            try:
                o = json.loads(d)
            except Exception:
                continue
            if o.get("usage"):
                usage = o["usage"]
            for ch in o.get("choices") or []:
                de = ch.get("delta") or {}
                rc = de.get("reasoning_content") or de.get("reasoning")
                if rc:
                    reasoning.append(rc)
                    if first is None:
                        first = time.time() - t0
                if de.get("content"):
                    content.append(de["content"])
                    if first is None:
                        first = time.time() - t0
    total = time.time() - t0
    text = "".join(content)
    correct, ans = score(text)
    ct = usage.get("completion_tokens") if usage else None
    row = {"label": label, "effort": effort, "wall_s": round(total, 2),
           "completion_tokens": ct,
           "decode_tok_s": round((ct - 1) / (total - first), 1) if ct and first and total > first else None,
           "reasoning_chars": len("".join(reasoning)),
           "correct": correct, "of": 6, "answer": ans}
    print(json.dumps(row, ensure_ascii=False))
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18098")
    ap.add_argument("--model", default="Qwen4-35B-A3B")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    rows = [run(args.url, args.model, "none", "none"),
            run(args.url, args.model, "high", "high")]
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
