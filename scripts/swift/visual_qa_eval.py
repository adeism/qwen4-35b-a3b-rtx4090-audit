#!/usr/bin/env python3
"""Local vision-QA evaluation client for the visual-qa loop.

Sends one screenshot to an OpenAI-compatible local endpoint as a base64
data URL, streams the answer, and records the full response plus usage fields
(prompt/completion/cached/reasoning tokens) and timing. One call = one request;
the output JSON is appended into the visual-qa results log by the caller.

Usage:
  python scripts/swift/visual_qa_eval.py \
    --url http://127.0.0.1:18099 \
    --model qwen4-35b-a3b-ukisai-gsq-rco-iq3_s \
    --image visual-qa/round1.png --round 1 \
    --out visual-qa/round1-vision.json
"""

from __future__ import annotations

import argparse
import base64
import json
import pathlib
import time
import urllib.error
import urllib.request

DEFAULT_PROMPT = """You are a visual QA reviewer for a single-page HTML5/Three.js scene.
The requirement: a geometric mechanical slalom water ride in 3D with a custom
water shader and procedural foley audio effects; no human or animal characters
and no melodic music. Inspect this screenshot of Round 1 and report:
1. Requirement compliance: geometric mechanical slalom ride, visible water
   shader, absence of human/animal characters, HUD/interface legibility.
2. Concrete visual bugs or weaknesses: camera framing, visibility of the
   geometric pod/vehicle, gate readability, lighting/contrast, water shader
   appearance, occlusion, or anything that looks broken.
3. The top 3 highest-impact fixes for Round 2, in priority order.
Be specific and actionable. Keep the whole answer under 220 words."""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18099")
    ap.add_argument("--model", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prompt", default=DEFAULT_PROMPT)
    ap.add_argument("--max-tokens", type=int, default=900)
    ap.add_argument("--timeout", type=float, default=900.0)
    args = ap.parse_args()

    img_path = pathlib.Path(args.image)
    raw = img_path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    mime = "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg"
    data_url = f"data:{mime};base64,{b64}"

    payload = {
        "model": args.model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": args.prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
        "max_tokens": args.max_tokens,
        "temperature": 0.2,
        "reasoning_effort": "off",
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    base = args.url.rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    req = urllib.request.Request(
        base + "/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )

    t0 = time.perf_counter()
    first_any = None
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    usage: dict = {}
    finish = None
    error = None
    http_status = None
    chunks = 0
    try:
        with urllib.request.urlopen(req, timeout=args.timeout) as resp:
            http_status = resp.status
            for line in resp:
                text = line.decode("utf-8", "replace").strip()
                if not text.startswith("data:"):
                    continue
                data_s = text[5:].strip()
                if data_s == "[DONE]":
                    break
                try:
                    obj = json.loads(data_s)
                except json.JSONDecodeError:
                    continue
                chunks += 1
                stamp = time.perf_counter() - t0
                if obj.get("usage"):
                    usage = obj["usage"]
                for ch in obj.get("choices") or []:
                    if ch.get("finish_reason"):
                        finish = ch["finish_reason"]
                    d = ch.get("delta") or {}
                    piece = d.get("content") or ""
                    think = d.get("reasoning_content") or d.get("reasoning") or ""
                    if (piece or think) and first_any is None:
                        first_any = stamp
                    if piece:
                        content_parts.append(piece)
                    if think:
                        reasoning_parts.append(think)
    except urllib.error.HTTPError as exc:
        http_status = exc.code
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        error = f"HTTP {exc.code}: {body[:3000]}"
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"

    total_s = time.perf_counter() - t0
    content = "".join(content_parts)
    reasoning = "".join(reasoning_parts)
    usage_out = usage if isinstance(usage, dict) else {}
    pdetails = usage_out.get("prompt_tokens_details") or {}
    cdetails = usage_out.get("completion_tokens_details") or {}
    cached = pdetails.get("cached_tokens")
    if cached is None:
        cached = usage_out.get("cached_tokens")
    rt = cdetails.get("reasoning_tokens")
    if rt is None:
        rt = usage_out.get("reasoning_tokens")
    result = {
        "round": args.round,
        "image": str(img_path),
        "image_bytes": len(raw),
        "model": args.model,
        "url": base,
        "status": "OK" if error is None and content else "FAIL",
        "error": error,
        "http_status": http_status,
        "request_count": 1,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "total_s": round(total_s, 3),
        "ttft_ms": round(first_any * 1000.0, 1) if first_any is not None else None,
        "prompt_tokens": usage_out.get("prompt_tokens"),
        "completion_tokens": usage_out.get("completion_tokens"),
        "cached_tokens": cached,
        "cache_hit_rate": round(cached / usage_out["prompt_tokens"], 6) if cached is not None and usage_out.get("prompt_tokens") else None,
        "reasoning_tokens": rt,
        "finish_reason": finish,
        "chunks": chunks,
        "response": content,
        "reasoning_chars": len(reasoning),
        "usage": usage_out,
    }
    out_path = pathlib.Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("response", "usage")}, indent=2, ensure_ascii=False))
    print("\n--- RESPONSE ---\n" + content)
    return 0 if result["status"] == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
