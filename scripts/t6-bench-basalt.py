"""T6 benchmark for Basalt-RTX40's OpenAI-compatible endpoint.

Mirrors D:\basalt-rtx40\basalt-bench.py (same prompt builder: real-test.py
build_document, nonce before the handbook so the prefix cache cannot help,
same prose question, thinking off via reasoning_effort=none, 368 output
tokens, temperature 0.7 / top_p 0.9) but adds an explicit --nonce, an
--engine-label and writes per-run JSON that the T6 runner can aggregate.
"""

import argparse
import importlib.util
import json
import os
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("rt", os.path.join(HERE, "scripts", "real-test.py"))
_rt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_rt)

QUESTION = (
    "Ignore the handbook. Write roughly 350 words of continuous prose about "
    "scheduling long prompts on a single GPU. Keep writing."
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18098")
    ap.add_argument("--model", default="Qwen4-35B-A3B")
    ap.add_argument("--target-chars", type=int, required=True)
    ap.add_argument("--max-tokens", type=int, default=368)
    ap.add_argument("--effort", default="none")
    ap.add_argument("--label", required=True)
    ap.add_argument("--nonce", default="")
    ap.add_argument("--question", default=QUESTION)
    ap.add_argument("--engine-label", default="basalt-rtx40")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=3600)
    a = ap.parse_args()

    doc = _rt.build_document(a.target_chars)
    nonce = a.nonce or f"{time.time():.6f}"
    user = (f"Run nonce {nonce}. Ignore it.\n--- HANDBOOK START ---\n{doc}\n"
            f"--- HANDBOOK END ---\n\n{a.question}")

    payload = {
        "model": a.model,
        "messages": [{"role": "user", "content": user}],
        "max_tokens": a.max_tokens,
        "temperature": 0.7,
        "top_p": 0.9,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if a.effort:
        payload["reasoning_effort"] = a.effort

    t0 = time.time()
    first = None
    content, reasoning = [], []
    usage = None
    req = urllib.request.Request(
        a.url + "/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=a.timeout) as r:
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
    pt = usage.get("prompt_tokens") if usage else None
    ct = usage.get("completion_tokens") if usage else None
    out = {
        "label": a.label,
        "engine": a.engine_label,
        "target_chars": a.target_chars,
        "nonce": nonce,
        "effort": a.effort,
        "prompt_tokens": pt,
        "completion_tokens": ct,
        "t_first_token_s": None if first is None else round(first, 3),
        "total_s": round(total, 3),
        "prefill_tok_s": round(pt / first, 1) if pt and first else None,
        "decode_tok_s": round((ct - 1) / (total - first), 1) if ct and first and total > first else None,
        "reasoning_chars": len("".join(reasoning)),
        "answer_chars": len(text),
        "answer": text[:300],
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
