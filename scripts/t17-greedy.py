"""T17 deterministic greedy parity client for Basalt-RTX40 (OpenAI-compatible).

Sends one fixed prompt at temperature 0.0 with reasoning disabled
(reasoning_effort none), max_tokens 256, and records the full response text,
sha256 of the text, usage and timings. Run once per engine version on the same
server config; byte-identical text = greedy parity.

Short case (default, --chars 0): arithmetic prompt from t4-greedy.py.
Long case (--chars 615000/1200000): real-test.py build_document handbook with
"Reply with exactly: OK".
"""
import argparse
import hashlib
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


_rt = _load("rt", os.path.join(HERE, "scripts", "real-test.py"))

SHORT_PROMPT = (
    "Solve step by step and finish with one line 'FINAL: <number>'.\n"
    "A shop sells 17 boxes; each box has 24 pencils. 9 pencils are removed "
    "from every box, then 5 boxes are sold. How many pencils are left?"
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18098")
    ap.add_argument("--model", required=True)
    ap.add_argument("--chars", type=int, default=0)
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--effort", default="none")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=1800)
    args = ap.parse_args()

    if args.chars and args.chars > 0:
        doc = _rt.build_document(args.chars)
        user = (f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n"
                "Reply with exactly: OK")
        case = f"long-{args.chars}"
    else:
        user = SHORT_PROMPT
        case = "short"

    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": user}],
        "max_tokens": args.max_tokens,
        "temperature": 0.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if args.effort:
        payload["reasoning_effort"] = args.effort
    req = urllib.request.Request(
        args.url + "/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.time()
    first = None
    content_parts, reasoning_parts = [], []
    usage = {}
    finish = None
    with urllib.request.urlopen(req, timeout=args.timeout) as r:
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
                    content_parts.append(piece)
                if think:
                    reasoning_parts.append(think)
    total = time.time() - t0
    text = "".join(content_parts)
    reasoning = "".join(reasoning_parts)
    out = {
        "case": case,
        "chars": args.chars,
        "effort": args.effort,
        "model": args.model,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "reasoning_chars": len(reasoning),
        "answer_chars": len(text),
        "answer_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "answer": text,
        "reasoning_head": reasoning[:200],
        "finish_reason": finish,
        "t_first_token_s": None if first is None else round(first, 3),
        "total_s": round(total, 3),
    }
    print(json.dumps({k: v for k, v in out.items() if k not in ("answer", "reasoning_head")}, indent=2))
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
