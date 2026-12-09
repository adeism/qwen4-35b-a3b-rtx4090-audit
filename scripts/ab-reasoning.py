import json, time, urllib.request, re

URL = "http://127.0.0.1:18099/v1/chat/completions"
STATUS = "http://127.0.0.1:18099/v1/status"
MODEL = "qwen4-35b-a3b-ud-iq4_xs"
EXPECTED = {"A": 401, "B": 4, "C": 269, "D": 385, "E": 115, "F": 89}

BASE = """Solve all six problems. Check your arithmetic before answering.
A) How many integers n with 1 <= n <= 1000 are divisible by 3 or by 5, but not by both?
B) What is the length of the longest strictly increasing subsequence of [3,1,4,1,5,9,2,6,5,3,5]?
C) Find the smallest positive integer n such that n mod 7 = 3, n mod 11 = 5, and n mod 13 = 9.
D) What is the sum of all integers n from 1 to 100 inclusive that have an odd number of positive divisors?
E) What is the sum of the decimal digits of 2^100?
F) How many ways are there to climb 10 stairs if each step is 1 or 2 stairs?
Reply with ONLY a JSON object: {"A": <int>, "B": <int>, "C": <int>, "D": <int>, "E": <int>, "F": <int>}"""

FORCED = BASE + "\n\nIMPORTANT: Think for at least 10000 tokens before answering. Do not stop thinking early."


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


def run(label, effort, budget, max_tokens, prompt):
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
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
    usage = None
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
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
    try:
        st = json.load(urllib.request.urlopen(STATUS, timeout=10))
        lt = st.get("last_timings") or {}
    except Exception:
        lt = {}
    comp = usage.get("completion_tokens") if usage else lt.get("predicted_n")
    content_tokens_est = max(1, len(text) // 4)
    return {
        "label": label, "effort": effort, "budget": budget,
        "wall_s": round(wall, 2),
        "t_first_s": None if first is None else round(first, 2),
        "completion_tokens": comp,
        "reasoning_chars": len(rtext),
        "reasoning_tokens_est": (comp - content_tokens_est) if comp else None,
        "content_chars": len(text),
        "decode_tok_s": lt.get("predicted_per_second"),
        "correct": correct, "of": len(EXPECTED),
        "answer": ans,
        "raw_full": text,
    }


rows = []
for rep in (1, 2):
    rows.append(run(f"off-{rep}", "off", None, 1024, BASE))
    print(json.dumps({k: v for k, v in rows[-1].items() if k != "raw_full"}, ensure_ascii=False))
for rep in (1, 2):
    rows.append(run(f"xhigh-{rep}", "xhigh", 20000, 32768, BASE))
    print(json.dumps({k: v for k, v in rows[-1].items() if k != "raw_full"}, ensure_ascii=False))
for rep in (1, 2):
    rows.append(run(f"xhigh-forced-{rep}", "xhigh", 20000, 32768, FORCED))
    print(json.dumps({k: v for k, v in rows[-1].items() if k != "raw_full"}, ensure_ascii=False))

out = r"C:\Users\MSI\qwen4-a3b-bench\results\reasoning-ab-2026-12-07.json"
with open(out, "w", encoding="utf-8") as f:
    json.dump(rows, f, indent=2, ensure_ascii=False)
print("saved", out)
