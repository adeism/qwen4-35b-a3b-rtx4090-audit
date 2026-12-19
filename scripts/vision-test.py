"""Vision test against an OpenAI-compatible endpoint.

Sends one image with a question whose answer is verifiable (an invoice number,
a count of shapes, a region string), so a pass means the model actually read
the picture rather than producing plausible text.

Usage:
    python vision-test.py --url http://127.0.0.1:18099 \
        --image ..\assets\vision-test.png --out ..\results\vision-128k.json
"""

import argparse
import base64
import json
import time
import urllib.request

DEFAULT_QUESTION = (
    "Look at the image and answer exactly these four things, one per line, "
    "as 'N: answer' and nothing else:\n"
    "1. What is the invoice number?\n"
    "2. What is the total (number only)?\n"
    "3. How many blue squares are there?\n"
    "4. Which region is named?"
)

EXPECT = ["7391", "47", "3", "ap-southeast-3"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18099")
    ap.add_argument("--model", default="qwen4-35b-a3b")
    ap.add_argument("--image", required=True)
    ap.add_argument("--question", default=DEFAULT_QUESTION)
    ap.add_argument("--max-tokens", type=int, default=600)
    ap.add_argument("--label", default="vision")
    ap.add_argument("--key-file", default="", help="read the bearer token from this file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=1800)
    args = ap.parse_args()

    raw = open(args.image, "rb").read()
    b64 = base64.b64encode(raw).decode()
    mime = "image/png" if args.image.lower().endswith(".png") else "image/jpeg"
    print(f"image: {args.image} ({len(raw)/1024:.1f} KB)")

    payload = {
        "model": args.model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": args.question},
                {"type": "image_url",
                 "image_url": {"url": f"data:{mime};base64,{b64}"}},
            ],
        }],
        "max_tokens": args.max_tokens,
        "temperature": 0.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }

    data = json.dumps(payload).encode()
    req = urllib.request.Request(f"{args.url}/v1/chat/completions", data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    api_key = "local"
    if args.key_file:
        api_key = open(args.key_file, encoding="utf-8-sig").read().strip()
    req.add_header("Authorization", "Bearer " + api_key)

    t0 = time.time()
    t_first = None
    usage = {}
    content = []
    reasoning = []

    try:
        resp = urllib.request.urlopen(req, timeout=args.timeout)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"HTTP {e.code}: {body[:1500]}")
        raise SystemExit(2)

    with resp:
        for line in resp:
            s = line.decode("utf-8", errors="replace").strip()
            if not s.startswith("data:"):
                continue
            body = s[5:].strip()
            if body == "[DONE]":
                break
            try:
                obj = json.loads(body)
            except json.JSONDecodeError:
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
                    content.append(piece)
                if think:
                    reasoning.append(think)

    total = time.time() - t0
    answer = "".join(content).strip()
    think_text = "".join(reasoning)
    ct = int(usage.get("completion_tokens") or 0)

    decode = None
    if t_first is not None and ct > 1:
        decode = round((ct - 1) / max(total - t_first, 1e-6), 1)

    hay = (answer + " " + think_text).lower()
    hits = [{"expect": e, "ok": e.lower() in hay} for e in EXPECT]

    result = {
        "label": args.label,
        "image_bytes": len(raw),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": ct,
        "t_first_token_s": round(t_first, 2) if t_first else None,
        "total_s": round(total, 2),
        "decode_tok_s": decode,
        "checks": hits,
        "checks_ok": sum(1 for h in hits if h["ok"]),
        "checks_total": len(hits),
        "answer": answer[:800],
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)

    print(json.dumps({k: v for k, v in result.items() if k != "answer"}, indent=2, ensure_ascii=False))
    print("\n--- ANSWER ---")
    print(answer[:800])


if __name__ == "__main__":
    main()
