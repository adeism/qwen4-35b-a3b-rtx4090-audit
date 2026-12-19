r"""Benchmark Strata's OpenAI-compatible endpoint, correctly.

Two methodology traps this file exists to avoid:

1. Strata does not expose llama.cpp's `/tokenize` or `/completion`, so we
   stream and split on time-to-first-token.
2. With thinking enabled, the first generated tokens are `reasoning_content`,
   NOT `content`. Measuring "time to first content token" therefore marks the
   END of thinking, not the start of generation, and inflates decode several-
   fold. We time the first delta of ANY kind (reasoning or content); that is
   the real end of prefill.

    prefill tok/s = prompt_tokens / t_first_token
    decode  tok/s = (completion_tokens - 1) / (total - t_first_token)

Token counts come from the server's own `usage` block.

Usage:
    python bench-strata.py --url http://127.0.0.1:18099 \
        --target-chars 1200000 --max-tokens 368 \
        --nonce abc123 --out ..\results\strata-256k.json
"""

import argparse
import os
import importlib.util
import json
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("rt", HERE + r"\scripts\real-test.py")
_rt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_rt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18099")
    ap.add_argument("--model", default="qwen4-35b-a3b")
    ap.add_argument("--target-chars", type=int, default=615000,
                    help="characters of document; token count is reported by the server")
    ap.add_argument("--max-tokens", type=int, default=368)
    ap.add_argument("--label", required=True)
    ap.add_argument("--question", default=(
        "Read the handbook and answer: which region is the Helios ingestion "
        "service deployed in? One line."))
    ap.add_argument("--nonce", default="",
                    help="placed BEFORE the document so the prefix cache cannot help")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--engine-label", default="strata-q4-lite 0.1.74")
    args = ap.parse_args()

    doc = _rt.build_document(args.target_chars)
    user = (f"Run nonce {args.nonce}. Ignore it.\n"
            f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n{args.question}")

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
    t_first = None          # first delta of ANY kind: end of prefill
    t_content = None        # first visible answer token (after thinking)
    usage = {}
    content_parts = []
    reasoning_parts = []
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
                piece = delta.get("content") or ""
                think = (delta.get("reasoning_content")
                         or delta.get("reasoning") or "")
                if (piece or think) and t_first is None:
                    t_first = time.time() - t0
                if piece:
                    if t_content is None:
                        t_content = time.time() - t0
                    content_parts.append(piece)
                if think:
                    reasoning_parts.append(think)

    total = time.time() - t0
    answer = "".join(content_parts).strip()
    reasoning = "".join(reasoning_parts)

    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)

    prefill = round(prompt_tokens / t_first, 1) if (t_first and prompt_tokens) else None
    decode = None
    if t_first is not None and completion_tokens > 1:
        span = max(total - t_first, 1e-6)
        decode = round((completion_tokens - 1) / span, 1)

    result = {
        "label": args.label,
        "engine": args.engine_label,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "t_first_token_s": round(t_first, 3) if t_first else None,
        "t_first_content_s": round(t_content, 3) if t_content else None,
        "total_s": round(total, 3),
        "prefill_tok_s": prefill,
        "decode_tok_s": decode,
        "reasoning_chars": len(reasoning),
        "answer_chars": len(answer),
        "needle_ok": "ap-southeast-3" in (answer + reasoning).lower(),
        "answer": answer[:400],
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in result.items() if k != "answer"}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
