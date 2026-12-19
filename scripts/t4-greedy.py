"""T4 greedy identity check for Strata DFlash2 vs MTP.

Sends a deterministic (temperature 0.0) request to an OpenAI-compatible Strata
endpoint and saves the full response + usage. Cases:
  short - arithmetic prompt (~256 output tokens)
  long  - 615,000-char handbook, four planted-fact questions (same builder as
          scripts/t5-needle.py / scripts/real-test.py), ~200 output tokens

DFlash2 and MTP must give byte-identical greedy text; compare the saved JSONs.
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

SHORT_PROMPT = (
    "Compute 17 * 23 + 19 * 7. Show the intermediate steps briefly, then give "
    "the final number on its own line."
)


def build_long_prompt(chars: int) -> str:
    doc = _rt.build_document(chars)
    questions = "\n".join(f"{i+1}. {n['q']}" for i, n in enumerate(_rt.NEEDLES))
    return (
        "Read the handbook in this message and answer the four questions. "
        "Reply with exactly four lines, one per question, in the form "
        "'N: answer'. Do not add commentary.\n\n"
        f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n"
        f"Questions:\n{questions}"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18099")
    ap.add_argument("--model", required=True)
    ap.add_argument("--case", required=True, choices=["short", "long"])
    ap.add_argument("--chars", type=int, default=615000)
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=1800)
    args = ap.parse_args()

    if args.case == "short":
        user = SHORT_PROMPT
    else:
        user = build_long_prompt(args.chars)

    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": user}],
        "max_tokens": args.max_tokens,
        "temperature": 0.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    req = urllib.request.Request(
        f"{args.url}/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    t0 = time.time()
    t_first = None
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
                if (piece or think) and t_first is None:
                    t_first = time.time() - t0
                if piece:
                    content_parts.append(piece)
                if think:
                    reasoning_parts.append(think)
    total = time.time() - t0
    answer = "".join(content_parts)
    reasoning = "".join(reasoning_parts)
    result = {
        "case": args.case,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "t_first_s": round(t_first, 3) if t_first else None,
        "total_s": round(total, 3),
        "finish_reason": finish,
        "reasoning_chars": len(reasoning),
        "answer_chars": len(answer),
        "answer": answer,
        "reasoning": reasoning,
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(json.dumps({k: v for k, v in result.items() if k not in ("answer", "reasoning")}, indent=2, ensure_ascii=False))
    print("answer:", answer[:400].replace("\n", "\\n"))


if __name__ == "__main__":
    main()
