"""T5 needle retrieval test (4 planted facts) against a Strata OpenAI-compatible endpoint.

Uses the same document builder and needle values as scripts/real-test.py, but
speaks the Strata chat API (streaming, usage) and reports prefill/decode from
the first delta and usage like bench-strata.py.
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18099")
    ap.add_argument("--model", required=True)
    ap.add_argument("--chars", type=int, required=True)
    ap.add_argument("--effort", default="off")
    ap.add_argument("--budget", type=int, default=0)
    ap.add_argument("--max-tokens", type=int, default=1600)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=1800)
    args = ap.parse_args()

    doc = _rt.build_document(args.chars)
    questions = "\n".join(f"{i+1}. {n['q']}" for i, n in enumerate(_rt.NEEDLES))
    user_msg = (
        "Read the handbook in this message and answer the four questions. "
        "Reply with exactly four lines, one per question, in the form "
        "'N: answer'. Do not add commentary.\n\n"
        f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n"
        f"Questions:\n{questions}"
    )
    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": user_msg}],
        "max_tokens": args.max_tokens,
        "temperature": 0.0,
        "reasoning_effort": args.effort,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if args.budget:
        payload["reasoning_budget_tokens"] = args.budget
    req = urllib.request.Request(
        f"{args.url}/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    t0 = time.time()
    t_first = None
    content_parts, reasoning_parts = [], []
    usage = {}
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
                d = ch.get("delta") or {}
                piece = d.get("content") or ""
                think = d.get("reasoning_content") or d.get("reasoning") or ""
                if (piece or think) and t_first is None:
                    t_first = time.time() - t0
                if piece:
                    content_parts.append(piece)
                if think:
                    reasoning_parts.append(think)
    total = time.time() - t0
    answer = "".join(content_parts).strip()
    reasoning = "".join(reasoning_parts)
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    prefill = round(prompt_tokens / t_first, 1) if (t_first and prompt_tokens) else None
    decode = round((completion_tokens - 1) / max(total - t_first, 1e-6), 1) if (t_first and completion_tokens > 1) else None

    hits = []
    combined = (answer + " " + reasoning).lower()
    for n in _rt.NEEDLES:
        hits.append({"question": n["q"], "expected": n["a"], "ok": n["a"].lower() in combined})
    result = {
        "kind": "t5-needle",
        "chars": args.chars,
        "effort": args.effort,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "t_first_s": round(t_first, 3) if t_first else None,
        "total_s": round(total, 3),
        "prefill_tok_s": prefill,
        "decode_tok_s": decode,
        "reasoning_chars": len(reasoning),
        "answer_chars": len(answer),
        "needles_ok": sum(1 for h in hits if h["ok"]),
        "needles_total": len(hits),
        "needles": hits,
        "answer": answer[:2000],
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in result.items() if k not in ("answer", "needles")}, indent=2))
    print("answer head:", answer[:500])


if __name__ == "__main__":
    main()
