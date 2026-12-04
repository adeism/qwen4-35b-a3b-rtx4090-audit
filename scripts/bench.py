"""Long-context benchmark client for llama-server (b12966, Unsloth build).

Sends a realistically-structured prompt of a target token count, measures
prefill and decode throughput reported by the server, and records the result.

Design notes:
  * The prompt is generated from a seeded PRNG and every run embeds a unique
    nonce in the FIRST line. Prefix caching is additionally disabled with
    cache_prompt=false, so cached prefixes cannot fake the prefill numbers.
  * Content is heterogeneous (prose, Python/TypeScript/C++, JSON, CSV,
    markdown) rather than repeated filler, so token density and attention
    behaviour resemble real work.
  * ignore_eos=true guarantees the full n_predict window is decoded, so
    decode tok/s is comparable across runs.
"""

import argparse
import json
import random
import time
import urllib.request

# ---------------------------------------------------------------- prompt gen

WORDS = (
    "buffer latency scheduler tensor pipeline quantize attention cache shard "
    "topology throughput eviction checkpoint allocator gradient tokenizer "
    "prefill decode stream socket kernel thread mutex atomic barrier snapshot "
    "replica quorum lease watermark backpressure sampler trajectory manifold "
    "projection residual normalisation embedding vocabulary alignment"
).split()

TOPICS = [
    "session lifecycle management in a distributed job runner",
    "bounded-memory streaming of multimodal attachments",
    "retry semantics for idempotent payment webhooks",
    "index maintenance during concurrent schema migration",
    "backpressure propagation through an async producer/consumer chain",
    "cache invalidation for per-tenant configuration objects",
    "prefill scheduling when long prompts contend for a single KV pool",
    "observability for tail latency in a sharded message queue",
    "deterministic replay of recorded request traces",
    "resource accounting for pinned host memory used by GPU kernels",
]

CODE_SNIPPETS = [
    '''def compute_backoff(attempt: int, base_ms: int = 40, cap_ms: int = 4000) -> int:
    """Exponential backoff with full jitter, clamped to a ceiling."""
    raw = min(cap_ms, base_ms * (2 ** attempt))
    return random.randint(base_ms, raw)


class RetryPolicy(NamedTuple):
    attempts: int = 5
    base_ms: int = 40
    cap_ms: int = 4000

    def delay(self, attempt: int) -> int:
        return compute_backoff(attempt, self.base_ms, self.cap_ms)
''',
    '''type SlotState = "idle" | "busy" | "draining";

interface SlotHandle {
  readonly id: number;
  state: SlotState;
  acquiredAt: number;
  tokens: number;
}

export function acquire(slots: SlotHandle[]): SlotHandle | undefined {
  const free = slots.find((s) => s.state === "idle");
  if (!free) return undefined;
  free.state = "busy";
  free.acquiredAt = performance.now();
  return free;
}
''',
    '''struct Arena {
  std::byte* base;
  std::size_t cap;
  std::size_t used;

  void* alloc(std::size_t n, std::size_t align) {
    auto p = reinterpret_cast<std::uintptr_t>(base + used);
    auto a = (p + align - 1) & ~(align - 1);
    auto off = a - reinterpret_cast<std::uintptr_t>(base);
    if (off + n > cap) return nullptr;
    used = off + n;
    return base + off;
  }
};
''',
    '''{
  "server": {
    "host": "127.0.0.1",
    "port": 18080,
    "parallel": 1,
    "ctx": 131072,
    "cache": { "type_k": "q8_0", "type_v": "q8_0", "ram_mib": 8192 }
  },
  "limits": { "max_tokens": 4096, "timeout_s": 120, "retries": 3 }
}
''',
]

CSV_HEADER = "ts,slot,tokens,prompt_ms,decode_ms,tok_per_s,vram_mib,note"


def _sentence(rng: random.Random, topic: str) -> str:
    w = rng.sample(WORDS, 6)
    return (
        f"The {w[0]} of the {w[1]} determines how the {w[2]} interacts with "
        f"the {w[3]}, which in turn constrains the {w[4]} of each {w[5]} "
        f"when {topic}."
    )


def _paragraph(rng: random.Random, topic: str, n: int) -> str:
    return " ".join(_sentence(rng, topic) for _ in range(n))


def build_prompt(target_tokens: int, nonce: str, seed: int) -> str:
    """Assemble a heterogeneous document of roughly target_tokens tokens."""
    rng = random.Random(seed)
    # ~4 chars per token for this kind of English/code mix.
    target_chars = int(target_tokens * 3.9)
    parts = [
        f"# Benchmark Corpus {nonce}\n",
        f"Run nonce: {nonce}. This document is synthetic but structurally "
        f"varied; it exists to fill the context window with realistic text.\n\n",
    ]
    size = sum(len(p) for p in parts)
    section = 0
    while size < target_chars:
        section += 1
        topic = TOPICS[section % len(TOPICS)]
        block = []
        block.append(f"\n## Section {section}: {topic}\n\n")
        block.append(_paragraph(rng, topic, rng.randint(3, 5)))
        block.append("\n\n")

        if section % 3 == 0:
            block.append("```\n" + CODE_SNIPPETS[section % len(CODE_SNIPPETS)] + "```\n\n")
        if section % 5 == 0:
            block.append(f"| metric | p50 | p95 | p99 |\n|---|---|---|---|\n")
            for name in ("prefill_s", "decode_ms", "queue_ms"):
                vals = [rng.randint(10, 900) for _ in range(3)]
                block.append(f"| {name} | {vals[0]} | {vals[1]} | {vals[2]} |\n")
            block.append("\n")
        if section % 7 == 0:
            block.append("```csv\n" + CSV_HEADER + "\n")
            for _ in range(12):
                block.append(
                    f"{rng.randint(1700000000, 1800000000)},{rng.randint(0, 3)},"
                    f"{rng.randint(100, 200000)},{rng.randint(5, 900)},"
                    f"{rng.randint(5, 900)},{rng.randint(10, 400)},"
                    f"{rng.randint(1000, 24000)},ok\n"
                )
            block.append("```\n\n")

        text = "".join(block)
        parts.append(text)
        size += len(text)

    parts.append(
        f"\n\nEnd of corpus {nonce}. State the run nonce and summarise the "
        f"section count in one short sentence.\n"
    )
    return "".join(parts)


# ---------------------------------------------------------------- http utils

def _post(url, payload, key, timeout):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _get(url, key, timeout=15):
    req = urllib.request.Request(url)
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def count_tokens(base, key, text):
    return len(_post(f"{base}/tokenize", {"content": text}, key, 300)["tokens"])


def size_prompt(base, key, target, nonce, seed, tol=0.005):
    """Grow/shrink the prompt until its token count is within tol of target."""
    ratio = 1.0
    best = None
    for _ in range(6):
        want = int(target * ratio)
        text = build_prompt(want, nonce, seed)
        n = count_tokens(base, key, text)
        best = (text, n)
        if abs(n - target) <= target * tol:
            break
        ratio *= target / max(n, 1)
    return best


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:18936")
    ap.add_argument("--key", default="")
    ap.add_argument("--target-tokens", type=int, required=True)
    ap.add_argument("--n-predict", type=int, default=128)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--nonce", default=None)
    ap.add_argument("--timeout", type=int, default=7200)
    args = ap.parse_args()

    nonce = args.nonce or f"{int(time.time())}-{random.randrange(1 << 30):08x}"
    text, n_tok = size_prompt(args.url, args.key, args.target_tokens, nonce, args.seed)

    payload = {
        "prompt": text,
        "n_predict": args.n_predict,
        "temperature": 0.0,
        "top_k": 1,
        "cache_prompt": False,      # force a real prefill, no prefix reuse
        "ignore_eos": True,         # always decode the full window
        "stream": False,
    }

    t0 = time.time()
    resp = _post(f"{args.url}/completion", payload, args.key, args.timeout)
    wall = time.time() - t0

    tm = resp.get("timings", {}) or {}
    result = {
        "label": args.label,
        "nonce": nonce,
        "target_tokens": args.target_tokens,
        "prompt_tokens": n_tok,
        "n_predict_requested": args.n_predict,
        "prompt_n": tm.get("prompt_n"),
        "prompt_ms": tm.get("prompt_ms"),
        "prefill_tok_s": tm.get("prompt_per_second"),
        "predicted_n": tm.get("predicted_n"),
        "predicted_ms": tm.get("predicted_ms"),
        "decode_tok_s": tm.get("predicted_per_second"),
        "wall_s": round(wall, 3),
        "stop_type": resp.get("stop_type"),
        "tokens_cached": resp.get("tokens_cached"),
        "model": resp.get("model"),
    }

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
