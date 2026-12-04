"""Benchmark Strata's OpenAI-compatible endpoint.

Strata does not expose llama.cpp's `/completion` or `/tokenize`, so prefill and
decode are separated the standard way: stream the answer and split on
time-to-first-token.

    prefill tok/s = prompt_tokens / TTFT
    decode  tok/s = (completion_tokens - 1) / (total_time - TTFT)

Token counts come from the server's own `usage` block, so they are real.

Usage:
    python bench-strata.py --url http://127.0.0.1:18099 \
        --target-chars 430000 --out ..\results\strata-128k.json
"""

import argparse
import importlib.util
import json
import time
import urllib.request

HERE = r"C:\Users\MSI\qwen4-a3b-bench"
_spec = importlib.util.spec_from_file_location("rt", HERE + r"\scripts\real-test.py")
_rt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_rt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18099")
    ap.add_argument("--model", default="qwen4-35b-a3b")
    ap.add_argument("--target-chars", type=int, default=430000,
                    help="characters of document; ~3.9 chars per token")
    ap.add_argument("--max-tokens", type=int, default=192)
    ap.add_argument("--label", required=True)
    ap.add_argument("--question", default=(
        "Read the handbook and answer: which region is the Helios ingestion "
        "service deployed in? One line."))
    ap.add_argument("--nonce", default="",
                    help="placed BEFORE the document so the prefix cache cannot help")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()

    doc = _rt.build_document(args.target_chars)
    question = args.question
    user = (f"Run nonce {args.nonce}. Ignore it.\n"
            f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n{question}")

    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": user}],
        "max_tokens": args.max_tokens,
        "temperature": 0.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    data = json.dumps(payload).encode()
    req = urllib.request.Request(f"{args.url}/v1/chat/completions", data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer local")

    t0 = time.time()
    ttft = None
    usage = {}
    text_parts = []
    n_chunks = 0

    with urllib.request.urlopen(req, timeout=args.timeout) as r:
        for raw in r:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if body == "[DONE]":
                break
            try:
                obj = json.loads(body)
            except json.JSONDecodeError:
                continue
            n_chunks += 1
            if obj.get("usage"):
                usage = obj["usage"]
            for ch in obj.get("choices") or []:
                delta = ch.get("delta") or {}
                piece = delta.get("content")
                if piece:
                    if ttft is None:
                        ttft = time.time() - t0
                    text_parts.append(piece)

    total = time.time() - t0
    answer = "".join(text_parts).strip()

    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or len(text_parts))
    prefill = (prompt_tokens / ttft) if ttft and prompt_tokens else None
    decode = None
    if ttft is not None and completion_tokens > 1:
        span = max(total - ttft, 1e-6)
        decode = (completion_tokens - 1) / span

    result = {
        "label": args.label,
        "engine": "strata-q4-lite 0.1.74",
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "ttft_s": round(ttft, 3) if ttft else None,
        "total_s": round(total, 3),
        "prefill_tok_s": round(prefill, 1) if prefill else None,
        "decode_tok_s": round(decode, 1) if decode else None,
        "chunks": n_chunks,
        "answer": answer[:400],
        "needle_ok": "ap-southeast-3" in answer.lower(),
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
