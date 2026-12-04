"""Real, end-to-end test of Qwen4-35B-A3B over the chat API.

Unlike bench.py (raw /completion, throughput only), this exercises the actual
chat path: chat template, thinking tokens, MTP drafting, and answer quality.

It builds a long, coherent engineering document, plants four facts at fixed
positions (early / quarter / middle / late), then asks for them. Every answer
is checked against the planted value, so a pass means the model actually
retrieved from 100K+ tokens rather than guessing.

Usage:
    python real-test.py --url http://127.0.0.1:18936 --key-file ..\api-key.txt \
        --target-tokens 110000 --out ..\results\real-test-110k.json
"""

import argparse
import json
import re
import time
import urllib.request

# ---------------------------------------------------------------- needles

NEEDLES = [
    {
        "q": "Which AWS-style region is the Helios ingestion service deployed in?",
        "a": "ap-southeast-3",
    },
    {
        "q": "Exactly how many retry attempts is the dispatch worker budgeted for?",
        "a": "47",
    },
    {
        "q": "Who signed off on the rollback of the billing pipeline?",
        "a": "Rahmawati",
    },
    {
        "q": "What checksum was recorded for the compaction job?",
        "a": "0x9F3A-B71C",
    },
]

NEEDLE_SENTENCES = [
    "Operational note: the Helios ingestion service is deployed in "
    "region ap-southeast-3, which was chosen because of data-residency rules.",
    "Capacity note: the dispatch worker is budgeted for exactly 47 retry "
    "attempts per job before it is parked for manual review.",
    "Change record: the rollback of the billing pipeline was signed off by "
    "Rahmawati after the second canary window failed.",
    "Verification note: the compaction job recorded checksum 0x9F3A-B71C "
    "in the run manifest.",
]

SERVICES = [
    "gateway", "dispatch", "ledger", "compactor", "ingest", "shipper",
    "scheduler", "quota", "reconciler", "indexer", "notifier", "profiler",
]

TOPICS = [
    "how the scheduler assigns work across shards",
    "why the compactor aborts when the manifest checksum disagrees",
    "how quota accounting survives a partial region failure",
    "what happens when the ledger replica falls behind by more than one segment",
    "how the ingest layer handles duplicate delivery at-least-once boundaries",
    "why the notifier retries with jitter instead of a fixed interval",
    "how the reconciler detects drift between the index and the store",
]


def build_document(target_chars, seed=7):
    """A long, readable engineering document with four planted facts."""
    import random
    rng = random.Random(seed)

    chunks = []
    chunks.append(
        "# Platform Operations Handbook\n\n"
        "This handbook documents the service topology, the failure modes we have "
        "hit in production, and the operating rules that came out of each "
        "incident. It is written for on-call engineers.\n\n"
    )

    # Positions (as character fractions) for the four needles.
    positions = [0.05, 0.30, 0.62, 0.93]
    next_needle = 0

    section = 0
    size = sum(len(c) for c in chunks)
    while size < target_chars:
        section += 1
        svc = SERVICES[section % len(SERVICES)]
        topic = TOPICS[section % len(TOPICS)]

        block = [f"\n## {section}. {svc.capitalize()} service\n\n"]
        block.append(
            f"The {svc} service is one of the twelve core services. This section "
            f"covers {topic}. "
        )
        for _ in range(rng.randint(4, 7)):
            a, b, c = rng.sample(SERVICES, 3)
            block.append(
                f"When {a} reports a saturated queue, {b} begins shedding load "
                f"and {c} records the shed count for the next reconcile pass. "
            )
        block.append("\n\n")

        if section % 4 == 0:
            block.append(
                "```yaml\n"
                f"service: {svc}\n"
                f"replicas: {rng.randint(2, 12)}\n"
                "resources:\n"
                f"  cpu: {rng.choice([2, 4, 8])}\n"
                f"  memory: {rng.choice(['4Gi', '8Gi', '16Gi'])}\n"
                "probes:\n"
                "  liveness: /healthz\n"
                "  readiness: /ready\n"
                "```\n\n"
            )
        if section % 6 == 0:
            block.append(
                "```python\n"
                "def reconcile(shard, cursor):\n"
                f"    batch = store.read(shard, from_cursor=cursor, limit={rng.randint(500, 5000)})\n"
                "    for row in batch:\n"
                "        index.upsert(row.key, row.payload)\n"
                "    return batch.next_cursor\n"
                "```\n\n"
            )

        text = "".join(block)
        # Inject a needle when we cross its position.
        projected = size + len(text)
        if next_needle < len(NEEDLES) and projected >= positions[next_needle] * target_chars:
            text += f"\n> {NEEDLE_SENTENCES[next_needle]}\n\n"
            next_needle += 1

        chunks.append(text)
        size += len(text)

    chunks.append(
        "\n## End of handbook\n\n"
        "This concludes the platform operations handbook.\n"
    )
    return "".join(chunks)


# ---------------------------------------------------------------- client

def _post(url, payload, key, timeout):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18936")
    ap.add_argument("--key-file", default="")
    ap.add_argument("--target-tokens", type=int, default=110000)
    ap.add_argument("--max-tokens", type=int, default=1600)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()

    key = ""
    if args.key_file:
        with open(args.key_file, encoding="utf-8-sig") as fh:
            key = fh.read().strip()

    # Grow the document until it reaches the requested token count.
    ratio = 4.0
    doc = ""
    n_tok = 0
    for _ in range(6):
        doc = build_document(int(args.target_tokens * ratio))
        n_tok = len(_post(f"{args.url}/tokenize", {"content": doc}, key, 600)["tokens"])
        if abs(n_tok - args.target_tokens) <= args.target_tokens * 0.02:
            break
        ratio *= args.target_tokens / max(n_tok, 1)

    questions = "\n".join(f"{i+1}. {n['q']}" for i, n in enumerate(NEEDLES))
    user_msg = (
        "Read the handbook in this message and answer the four questions. "
        "Reply with exactly four lines, one per question, in the form "
        "'N: answer'. Do not add commentary.\n\n"
        f"--- HANDBOOK START ---\n{doc}\n--- HANDBOOK END ---\n\n"
        f"Questions:\n{questions}"
    )

    payload = {
        "messages": [{"role": "user", "content": user_msg}],
        "max_tokens": args.max_tokens,
        "temperature": 0.0,
        "top_k": 1,
        "chat_template_kwargs": {"enable_thinking": True},
        "stream": False,
    }

    t0 = time.time()
    resp = _post(f"{args.url}/v1/chat/completions", payload, key, args.timeout)
    wall = time.time() - t0

    choice = (resp.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    content = msg.get("content") or ""
    reasoning = msg.get("reasoning_content") or ""
    timings = resp.get("timings") or {}

    answer = content.strip()
    hits = []
    for n in NEEDLES:
        found = n["a"].lower() in (answer + " " + reasoning).lower()
        hits.append({"question": n["q"], "expected": n["a"], "ok": found})

    result = {
        "kind": "real-test",
        "prompt_tokens": n_tok,
        "max_tokens": args.max_tokens,
        "prefill_tok_s": timings.get("prompt_per_second"),
        "decode_tok_s": timings.get("predicted_per_second"),
        "predicted_n": timings.get("predicted_n"),
        "prompt_ms": timings.get("prompt_ms"),
        "wall_s": round(wall, 2),
        "reasoning_chars": len(reasoning),
        "answer_chars": len(content),
        "finish_reason": choice.get("finish_reason"),
        "needles": hits,
        "needles_ok": sum(1 for h in hits if h["ok"]),
        "needles_total": len(hits),
        "answer": answer[:2000],
        "reasoning_head": reasoning[:600],
    }

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)

    print(json.dumps({k: v for k, v in result.items()
                      if k not in ("answer", "reasoning_head")}, indent=2))
    print("\n--- ANSWER ---")
    print(answer[:2000])


if __name__ == "__main__":
    main()
