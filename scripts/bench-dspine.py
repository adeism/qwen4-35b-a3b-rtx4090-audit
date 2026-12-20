"""Benchmark client for the upstream SGLang Qwen4 DSpine2 path.

Targets SGLang's native /generate endpoint (the endpoint used in the official
tencent/Qwen4-35B-A3B-DSpine2-b8 quickstart). It streams one request, times
the first chunk (end of prefill), and records:

    prefill tok/s = prompt_tokens / t_first_token
    decode  tok/s = (completion_tokens - 1) / (total - t_first_token)
    spec_accept_length from meta_info.spec_accept_length

Note from the DSpine2 model card: SGLang's meta_info.spec_accept_length is the
mean accepted length per verification step INCLUDING the target's bonus token.
It is an acceptance metric, not tok/s.

This client is implemented and mock-tested only; it has not been run against
SGLang on this RTX 4090 (see docs/engines/dspine.md and scripts/probe-dspine.ps1).

Usage:
    python scripts/bench-dspine.py --url http://127.0.0.1:30000 \
        --target-chars 615000 --max-tokens 368 --nonce abc123 \
        --label dspine-128k --out results/qwen4-2026-12/dspine-128k.json
"""

import argparse
import importlib.util
import json
import os
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_rt_spec = importlib.util.spec_from_file_location("rt", HERE + r"\scripts\real-test.py")
_rt = importlib.util.module_from_spec(_rt_spec)
_rt_spec.loader.exec_module(_rt)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _spec_metrics(meta):
    """Keep the speculative-decoding fields SGLang exposes in meta_info."""
    out = {}
    if not isinstance(meta, dict):
        return out
    for k, v in meta.items():
        if k.startswith("spec_") or k in ("completion_tokens", "prompt_tokens"):
            if isinstance(v, (int, float, str, bool)) or v is None:
                out[k] = v
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:30000",
                    help="SGLang root URL (native /generate endpoint)")
    ap.add_argument("--endpoint", default="generate",
                    choices=("generate", "chat"),
                    help="generate = SGLang native /generate (default); chat = OpenAI-compatible /v1/chat/completions")
    ap.add_argument("--model", default="qwen4-35b-a3b",
                    help="model field for chat mode; SGLang uses the served model name")
    ap.add_argument("--target-chars", type=int, default=615000,
                    help="characters of synthetic document; token count comes from the server")
    ap.add_argument("--max-tokens", type=int, default=368)
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--top-p", type=float, default=0.95)
    ap.add_argument("--top-k", type=int, default=20)
    ap.add_argument("--question", default=(
        "Ignore the handbook. Write roughly 350 words of continuous prose about "
        "scheduling long prompts on a single GPU. Keep writing."))
    ap.add_argument("--nonce", default="",
                    help="placed BEFORE the document so prefix caching cannot help")
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--key", default="")
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()

    base = args.url.rstrip("/")
    doc = _rt.build_document(args.target_chars)
    user = (
        f"Run nonce {args.nonce}. Ignore it.\n"
        f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n{args.question}"
    )

    if args.endpoint == "generate":
        endpoint_url = f"{base}/generate"
        payload = {
            "text": user,
            "sampling_params": {
                "temperature": args.temperature,
                "top_p": args.top_p,
                "top_k": args.top_k,
                "max_new_tokens": args.max_tokens,
                "ignore_eos": True,
            },
            "stream": True,
            "return_logprob": False,
        }
    else:
        endpoint_url = f"{base}/v1/chat/completions"
        payload = {
            "model": args.model,
            "messages": [{"role": "user", "content": user}],
            "max_tokens": args.max_tokens,
            "temperature": args.temperature,
            "top_p": args.top_p,
            "top_k": args.top_k,
            "stream": True,
            "stream_options": {"include_usage": True},
        }

    req = urllib.request.Request(
        endpoint_url, data=json.dumps(payload).encode("utf-8"), method="POST"
    )
    req.add_header("Content-Type", "application/json")
    if args.key:
        req.add_header("Authorization", f"Bearer {args.key}")

    t0 = time.time()
    t_first = None
    text_parts = []
    reasoning_parts = []
    last_meta = {}
    usage = {}
    max_output_ids = 0
    n_chunks = 0

    with urllib.request.urlopen(req, timeout=args.timeout) as resp:
        for raw in resp:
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

            if args.endpoint == "generate":
                meta = obj.get("meta_info") or {}
                if isinstance(meta, dict) and meta:
                    last_meta = meta
                piece = obj.get("text") or ""
                oids = obj.get("output_ids") or meta.get("output_ids") if isinstance(meta, dict) else None
                if isinstance(oids, list):
                    max_output_ids = max(max_output_ids, len(oids))
                if (piece or oids) and t_first is None:
                    t_first = time.time() - t0
                if piece:
                    text_parts.append(piece)
            else:
                if obj.get("usage"):
                    usage = obj["usage"]
                if isinstance(obj.get("meta_info"), dict) and obj["meta_info"]:
                    last_meta = obj["meta_info"]
                for ch in obj.get("choices") or []:
                    delta = ch.get("delta") or {}
                    piece = delta.get("content") or ""
                    think = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if (piece or think) and t_first is None:
                        t_first = time.time() - t0
                    if think:
                        reasoning_parts.append(think)
                    if piece:
                        text_parts.append(piece)

    total = time.time() - t0
    answer = "".join(text_parts).strip()
    reasoning = "".join(reasoning_parts)

    meta_tokens = last_meta if isinstance(last_meta, dict) else {}
    prompt_tokens = _int(meta_tokens.get("prompt_tokens")) or _int(usage.get("prompt_tokens")) or 0
    completion_tokens = (
        _int(meta_tokens.get("completion_tokens"))
        or _int(usage.get("completion_tokens"))
        or max_output_ids
        or 0
    )
    spec_accept = _num(meta_tokens.get("spec_accept_length"))
    if spec_accept is None:
        spec_accept = _num(meta_tokens.get("spec_accept_len"))

    prefill = round(prompt_tokens / t_first, 1) if (t_first and prompt_tokens) else None
    decode = None
    if t_first is not None and completion_tokens > 1:
        span = max(total - t_first, 1e-6)
        decode = round((completion_tokens - 1) / span, 1)

    result = {
        "label": args.label,
        "engine": "sglang-dspine2 (upstream path; not measured in this audit unless run)",
        "endpoint": endpoint_url,
        "temperature": args.temperature,
        "top_p": args.top_p,
        "top_k": args.top_k,
        "prompt_chars": len(user),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "t_first_token_s": round(t_first, 3) if t_first else None,
        "total_s": round(total, 3),
        "prefill_tok_s": prefill,
        "decode_tok_s": decode,
        "spec_accept_length": spec_accept,
        "spec_metrics": _spec_metrics(meta_tokens),
        "n_chunks": n_chunks,
        "reasoning_chars": len(reasoning),
        "answer_chars": len(answer),
        "answer": answer[:400],
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in result.items() if k != "answer"}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
