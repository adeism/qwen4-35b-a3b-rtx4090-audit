# Swift-Qwen4-35B-A3B and multi-agent benchmark — RTX 4090, 2026-12-19

Audit of **Swift-Qwen4-35B-A3B** (UkisAI's reasoning-efficient derivative of
Qwen4-35B-A3B) and the standard **Qwen4-35B-A3B** on the same RTX 4090 24 GB
machine, using Strata 0.2.33 / engine 0.1.83 and the new
[`scripts/swift/bench_swift_suite.py`](../scripts/swift/bench_swift_suite.py)
suite. The suite covers prose vs structured output (Test A), multi-agent
concurrency (Test B), a 10-turn prefix-cache loop (Test C), the six-problem
reasoning suite (Test D), and 350K / 450K four-needle retrieval (Test E).

**Bottom line:** both models pass every test with no OOM, crash, or FAIL.
Swift (`UkisAI-GSQ-RCO-IQ3_S`, MTP) uses **~4.7 GiB less VRAM** (peak
19.1–19.7 GiB vs 23.8–23.9 GiB for base `UD-IQ4_XS` + DFlash2), cuts mean
reasoning tokens on the six-problem suite by **21.5% vs the README baseline**
and **19.2% vs base measured here** while keeping 6/6, and turns the 350K/450K
long-context feasibility test from **~1,000 tok/s prefill** (base, near-full
VRAM) into **5,620–6,263 tok/s** with 4/4 retrieval. Base + DFlash2 remains
faster on structured JSON/code decode at 32K/128K (about +10–15%) and has
higher decode throughput on the six-problem prompt. All Swift-vs-base figures
are **cross-config comparisons** (different quant and drafter), not a pure A/B;
see [Limitations](#limitations).

---

## Hardware and server configuration

| Item | Value |
|---|---|
| GPU | NVIDIA GeForce RTX 4090, 24,564 MiB, driver 616.92 |
| Host | i9-13900K 24C/32T, 128 GB DDR5-5200 (127.7 GiB visible), Windows 11 build 26200, display on Intel UHD 770 iGPU |
| Engine | Strata terminal 0.2.33, main `strata` engine **0.1.83** (CUDA 13), OpenAI-compatible endpoint at `http://127.0.0.1:18099/v1` |
| Measurement | `scripts/swift/bench_swift_suite.py`; VRAM = `nvidia-smi --query-gpu=memory.used`; RAM = total minus available (`GlobalMemoryStatusEx`, same definition as `scripts/sample-resources.ps1`), sampled every 0.5 s during each request |
| Base model | **Qwen4-35B-A3B UD-IQ4_XS** (Unsloth snapshot `85a51187…`, MTP head grafted from `252c8a4e…`), pack `C:\StrataModels\packs\qwen4-35b-a3b-ud-iq4_xs` |
| Swift model | **Swift-Qwen4-35B-A3B GSQ-RCO-IQ3_S** from `ukisai/Swift-Qwen4-35B-A3B-GSQ-RCO-GGUF` revision `e7d39139c8de44ba535ae9b10c56bfa34870f160` (Apache-2.0), 3.50 bpw; shard 1 `Swift-Qwen4-35B-A3B-GSQ-RCO-IQ3_S-00001-of-00002.gguf` (16,613,949,664 B, SHA-256 checked by setup), shared Q8_0 PLE table `Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf` (21,760,487,616 B, SHA-256 checked), `mmproj-BF16.gguf` (902,822,144 B). Prepared on `D:\StrataData`: trunk `trunk40-UkisAI-GSQ-RCO-IQ3_S.gguf` (16,127,163,648 B), pack `D:\StrataData\packs\qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`, MTP runtime `mtp-rt-blk40` |

### Exact launch configurations

| Setting | Base Qwen4 (Tests A–D) | Base Qwen4 (Test E) | Swift (Tests A–D) | Swift (Test E) |
|---|---|---|---|---|
| Config file | `logs/swift/strata-dflash2-262k.json` | `logs/swift/strata-dflash2-524k.json` | `logs/swift/swift-mtp-262k.json` | `logs/swift/swift-mtp-524k.json` |
| Model id | `qwen4-35b-a3b-ud-iq4_xs` | same | `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s` | same |
| Drafter | DFlash2 (`--draft dflash2 --spec 6 --draft-conf 0.35 --draft-fallback none`, external `qwen4-35b-a3b-dflash2.q4_0-selq4.pack`) | same | Native MTP (`drafting=off` + `qwen4_mtp_mode=on`, `qwen4_mtp_spec=3`, `mtp-rt-blk40`) | same |
| Context | `--max-context 262144` | `--max-context 524288` | `--max-context 262144` | `--max-context 524288` |
| KV | `--kv int8 --kv-resident 65536` | same | `--kv int8 --kv-resident 32768` | same |
| Prefill / cache | `--prefill 4096 --expert-cache auto --vram-reserve-mib 512 --vision` | same | same | same |
| Effort / thinking | config `effort=off`, `thinking=on`, `reasoning_budget_tokens=8192`; tests set request values | same | config `effort=off`, `thinking=on`, `reasoning_budget_tokens=8192`; tests set request values | same |
| Extra | `strict_model=true`; server adds `--conversation-cache-min-free-mib 8192 --conversation-cache-mib 22784` | same | `strict_model=true`; `env STRATA_SPEC_COST=1` | same |
| Expert cache / load | 10,240 slots = **16.25 GiB VRAM** (all experts); server ready VRAM **23,759 MiB** (262K), **23,791 MiB** (524K) | — | 10,240 slots = **12.22 GiB VRAM** (all experts); MTP draft 542 MiB VRAM; server ready VRAM **19,116 MiB** (262K), **19,540 MiB** (524K) | — |
| Idle VRAM before start | 2,131–2,155 MiB (desktop/apps; above the 2,000 target); idle after stop 1,905 MiB | — | 1,843–1,864 MiB; idle after stop 1,954 MiB | — |

Engine-log confirmation (not assumed):

- Base: `strata serve: DFlash2 drafter on (...qwen4-35b-a3b-dflash2.q4_0-selq4.pack...); windows up to 8 tokens; no MTP layer is loaded (--draft-fallback none)`, `expert cache auto ... -> 10240 slots`, `KV streaming: 65536 of 262144 cells per QSA layer in VRAM, the K/V in 2.58 GiB of pinned RAM` (at 524K: `65536 of 524288`, K/V in `5.16 GiB`).
- Swift: `strata mtp: draft layer loaded (native Q4_K/Q4_K), 542 MiB of VRAM (experts 432, dense 61)`, `expert cache auto ... -> 10240 slots`, `KV streaming: 32768 of 262144 cells per QSA layer in VRAM, the K/V in 2.58 GiB of pinned RAM` (at 524K: `32768 of 524288`, K/V in `5.16 GiB`).

Swift was installed with `setup.py` 0.1.83 into `D:\StrataData` using the
`UkisAI-GSQ-RCO-IQ3_S` build (command and full log: `logs/swift/swift-install.log`,
local/gitignored). No DFlash2 pack was used for Swift: Strata's DFlash2
validation covers Qwen3.8 / Gyro and Unsloth quants, not Swift, so the native
in-file MTP drafter was used.

---

## Method

The timing formulas and measurement rules follow the existing audit
(`scripts/bench-strata.py`, `scripts/t6-bench-basalt.py`):

```
prefill tok/s = prompt_tokens / t_first_token_any_kind
decode  tok/s = (completion_tokens - 1) / (total_s - t_first_token_any_kind)
ttft_ms       = t_first_token_any_kind * 1000
```

The first delta of any kind (reasoning or content) marks the end of prefill.
Token counts come from the server's `usage` block; reasoning tokens and cached
tokens are read from `usage.completion_tokens_details.reasoning_tokens` and
`usage.prompt_tokens_details.cached_tokens`, cross-checked against engine log
lines (`strata serve: prompt ... = 0 reused + ... read`, `drafts accepted a of b`).

- **Independent requests** (Tests A, D, E, Test B short, and the growing tail in
  Test C) use a unique random 12-hex nonce in the system/session or before the
  handbook/prompt, so the prefix cache cannot serve them as a cold-start cell;
  engine logs show `0 reused` for Test A, D and E requests.
- **Test B shared-prefix** and **Test C** intentionally keep a stable prefix to
  measure prefix reuse; Test B uses a fresh shared handbook per wave, and Test C
  uses one fixed session nonce and appends turns.
- Sampling is explicit in every request payload: Test A/B/C `temperature 0.7`,
  `top_p 0.9`, `seed 42`, `reasoning_effort off`; Test D `temperature 0.7`,
  `top_p 0.9`, `seed 42`, `reasoning_effort high`, `reasoning_budget_tokens
  20000`; Test E `temperature 0.0`, `reasoning_effort off`.
- **Noise rule:** differences below **5%** are treated as noise. Test A/E cells
  are one run per cell unless run twice (Test A: 2 runs per prompt/context; Test
  D: 2 runs; Test C: 10 turns; Test B: 2 waves per concurrency level; Test E: 1
  request per size). All raw runs are in JSON/CSV; no numbers were changed to
  fit prose.
- **No server was active at the start.** `127.0.0.1:8080/v1/models` returned
  HTTP 200 `text/html` from a WSL-relayed web app (`hafalan-quran`), and
  `POST /v1/chat/completions` returned `405 Not Allowed` (nginx). Ports 18099,
  18098, 18936, 8000, 1234 and 11434 had no LLM listener. Strata was started on
  port 18099 explicitly for this audit after approval.

---

## Test A — Prose vs structured output (DFlash2 / MTP burst)

3 prompt types × 2 contexts (32K nominal, 128K nominal) × 2 runs per model;
`max_tokens=800`, `reasoning_effort=off`. The long handbook prompt precedes the
task so the context sizes are real: actual prompt means were 32,062–32,273
tokens (32K) and 128,082–128,293 tokens (128K). JSON Schema output was requested
in the prompt and validated client-side (strict 20-element schema, required
keys/enums/types, unique ids `svc-01`–`svc-20`); no server-side buffered
`response_format` was used, preserving streaming timings.

### Base Qwen4-35B-A3B (UD-IQ4_XS + DFlash2)

| Context | Output type | Prompt tokens | Completion tokens | Prefill tok/s | Decode tok/s | TTFT ms | Peak VRAM MiB | Validation |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 32K | Prose | 32,062 | 787.5 | 8,537.8 | 252.7 | 3,755.6 | 23,791 | length in 500–800 tokens; 1/2 `stop`, 1/2 cap |
| 32K | JSON Schema | 32,270.5 | 712.5 | 8,422.4 | 419.2 | 3,834.6 | 23,811 | **2/2 schema-valid** |
| 32K | Go code | 32,078 | 800 | 8,501.0 | 398.6 | 3,773.4 | 23,823 | 0/2 heuristic complete; both hit 800-token cap |
| 128K | Prose | 128,082.5 | 683 | 7,867.4 | 232.7 | 16,290.4 | 23,812 | length in 500–800 tokens; both `stop` |
| 128K | JSON Schema | 128,292 | 712.5 | 7,783.7 | 396.6 | 16,482.5 | 23,803 | **2/2 schema-valid** |
| 128K | Go code | 128,101.5 | 800 | 7,780.6 | 348.2 | 16,465.2 | 23,772 | 1/2 heuristic complete; both hit 800-token cap |

### Swift-Qwen4-35B-A3B (GSQ-RCO-IQ3_S + MTP)

| Context | Output type | Prompt tokens | Completion tokens | Prefill tok/s | Decode tok/s | TTFT ms | Peak VRAM MiB | Validation |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 32K | Prose | 32,062.5 | 660 | 8,112.9 | 273.1 | 3,953.4 | 19,118 | length in 500–800 tokens; both `stop` |
| 32K | JSON Schema | 32,272.5 | 715.5 | 8,178.5 | 367.4 | 3,946.1 | 19,118 | **2/2 schema-valid** |
| 32K | Go code | 32,079 | 800 | 8,187.6 | 354.8 | 3,917.9 | 19,118 | 0/2 heuristic complete; both hit 800-token cap |
| 128K | Prose | 128,082 | 657 | 7,685.4 | 242.9 | 16,670.5 | 19,118 | length in 500–800 tokens; both `stop` |
| 128K | JSON Schema | 128,293 | 713.5 | 7,511.8 | 339.2 | 17,079.1 | 19,118 | **2/2 schema-valid** |
| 128K | Go code | 128,101.5 | 800 | 7,541.4 | 312.8 | 16,986.4 | 19,118 | 1/2 heuristic complete; both hit 800-token cap |

**Test A observations:**

- **Structured JSON is the fastest decode shape** on both engines: base
  396.6–419.2 tok/s vs prose 232.7–252.7; Swift 339.2–367.4 vs prose
  242.9–273.1. Schema validity was **4/4 on each model** (2 contexts × 2 runs).
- **Swift vs base (cross-config):** Swift prose decode is +4.4% to +8.1%
  (within noise at 128K), while Swift JSON/code decode is **−10% to −14.5%**
  (base DFlash2 advantage on those shapes). Base prefill is 2–5% higher and
  TTFT 2–5% lower; all are near/below the 5% noise threshold in the other
  direction. Swift uses **4.7 GiB less peak VRAM**.
- **Code caveat:** every code run on both models reached the 800-token output
  cap (`finish_reason=length`), so the brace-balance heuristic mostly measures
  truncation, not code completeness. A larger output cap is required to judge a
  full Go implementation.
- Prose outputs met the requested length; all JSON outputs were parsed directly
  with no markdown fence or repair needed.

---

## Test B — Multi-agent concurrency (1 vs 2 vs 4 requests)

Two waves per level; requests in a wave are released together with a barrier.
`short` is a ~1K-token prompt with a unique nonce per request; `shared_prefix`
is a ~63.2K-token prompt shared by all requests in the wave, with a different
instruction suffix per request and a unique wave nonce. Both servers report
`concurrency.serving=1` (`/v1/status`), so requests are queued by the server.
Metrics: `aggregate_tok_s = sum(completion_tokens) / wave wall_s`;
`avg_per_req_tok_s = mean(per-request decode tok/s)`; `median_ttft_ms` is the
median over all requests in the cell.

### Base Qwen4 (UD-IQ4_XS + DFlash2)

| Scenario | Concurrent | Aggregate tok/s (mean of 2 waves) | Avg per-req decode tok/s | Median TTFT ms | Peak VRAM MiB | Mean wall s |
|---|---:|---:|---:|---:|---:|---:|
| short (~1K, out 300) | 1 | 140.0 | 271.0 | 864.8 | 23,772 | 1.71 |
| short | 2 | 198.4 | 272.9 | 1,018.8 | 23,766 | 2.71 |
| short | 4 | 148.1 | 274.2 | 4,165.8 | 23,768 | 8.61 |
| shared prefix (~63.2K, out 300) | 1 | 22.9 | 239.4 | 7,423.4 | 23,779 | 8.21 |
| shared prefix | 2 | 79.2 | 240.7 | 3,480.3 | 23,771 | 5.97 |
| shared prefix | 4 | 74.7 | 230.5 | 7,311.6 | 23,784 | 13.05 |

### Swift (GSQ-RCO-IQ3_S + MTP)

| Scenario | Concurrent | Aggregate tok/s (mean of 2 waves) | Avg per-req decode tok/s | Median TTFT ms | Peak VRAM MiB | Mean wall s |
|---|---:|---:|---:|---:|---:|---:|
| short (~1K, out 300) | 1 | 182.1 | 299.5 | 796.8 | 19,166 | 1.78 |
| short | 2 | 221.1 | 298.6 | 962.0 | 19,166 | 2.51 |
| short | 4 | 140.3 | 310.0 | 5,275.1 | 19,166 | 12.13 |
| shared prefix (~63.2K, out 300) | 1 | 29.5 | 277.0 | 7,375.0 | 19,172 | 8.25 |
| shared prefix | 2 | 74.2 | 259.9 | 3,477.6 | 19,172 | 5.61 |
| shared prefix | 4 | 67.5 | 271.6 | 7,327.8 | 19,172 | 15.12 |

**Test B observations:**

- **Single-slot queueing, not true parallel serving.** The server serializes
  requests (`serving: 1`); at concurrency 4 the queue inflates TTFT and wall
  time. One Swift short/4 wave was an outlier (TTFT 16,942.5 ms, aggregate
  52.2 tok/s) while the other wave reached 228.4 tok/s / 1,978 ms; the raw
  per-wave values are in the JSON. Do not read a single concurrency-4 row as a
  stable baseline.
- **Short prompts:** per-request decode stays flat (~271–274 base, ~299–310
  Swift), while aggregate output/s rises ~20–40% at concurrency 2 (short bursts
  benefit from overlapping queue/decode), then falls or becomes erratic at 4.
  Swift per-request decode is ~9–13% higher than base; aggregate differences
  are mostly queue timing.
- **Shared prefix:** at concurrency 2 each request reported ~51.4K cached
  prompt tokens (base and Swift), cutting median TTFT from ~7.4 s at
  concurrency 1 to **3.48 s** at concurrency 2, while aggregate throughput
  roughly tripled (base 22.9 → 79.2 tok/s; Swift 29.5 → 74.2 tok/s). At
  concurrency 4 TTFT returns to ~7.3 s and aggregate does not improve further.
- Peak VRAM is essentially constant across concurrency levels because the
  server runs one request at a time. For true multi-agent parallelism, test an
  explicit `--parallel N` config; these numbers characterize the tested
  single-slot configuration.

---

## Test C — Agentic prefix-cache loop (10 turns)

One session with a fixed system + handbook prefix (~63K tokens, session nonce)
and a growing tool-result file chunk (~10.7K tokens per turn) appended with the
assistant answer. The first turn is cold; turns 2–10 reuse the growing prefix.
`cached_tokens` is read from `usage.prompt_tokens_details.cached_tokens`; engine
log `reused` values agree.

### Per-turn results

| Turn | Base prompt | Base cached | Base TTFT ms | Base decode | Swift prompt | Swift cached | Swift TTFT ms | Swift decode |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 63,260 | 0 | 7,954.4 | 312.1 | 63,257 | 0 | 10,631.6 | 308.9 |
| 2 | 73,969 | 63,351 | 1,628.0 | 255.8 | 73,948 | 63,330 | 1,664.2 | 313.1 |
| 3 | 84,714 | 74,020 | 1,590.0 | 255.7 | 84,679 | 73,985 | 1,573.6 | 277.4 |
| 4 | 95,475 | 84,758 | 1,656.4 | 242.8 | 95,439 | 84,722 | 1,603.2 | 325.7 |
| 5 | 106,309 | 95,529 | 1,710.4 | 255.8 | 106,259 | 95,479 | 1,693.7 | 294.8 |
| 6 | 117,054 | 106,351 | 1,704.8 | 249.4 | 117,001 | 106,298 | 1,660.6 | 331.7 |
| 7 | 127,839 | 117,103 | 1,772.8 | 293.6 | 127,764 | 117,028 | 1,703.6 | 385.1 |
| 8 | 138,589 | 127,890 | 1,837.6 | 280.2 | 138,489 | 127,790 | 1,742.6 | 343.1 |
| 9 | 149,315 | 138,627 | 1,854.1 | 276.2 | 149,205 | 138,517 | 1,779.1 | 330.0 |
| 10 | 160,081 | 149,357 | 1,912.3 | 399.9 | 159,956 | 149,232 | 1,800.2 | 258.0 |

| Summary | Base Qwen4 | Swift |
|---|---:|---:|
| Median TTFT, turns 2–10 | **1,710.4 ms** | **1,693.7 ms** |
| Mean TTFT, turns 2–10 | 1,740.7 ms | 1,691.2 ms |
| Mean cached tokens, turns 2–10 | 106,331.8 | 106,264.6 |
| Mean cache-hit ratio, turns 2–10 | **90.3%** | **90.3%** |
| Mean decode tok/s | 282.1 | **316.8** (+12.3%) |
| Context growth | 63,260 → 160,081 | 63,257 → 159,956 |
| Peak VRAM MiB | 23,773 | 19,172 |

**Test C observations:**

- Prefix cache works as intended: cache hit rises from 85.6% at turn 2 to
  93.3% at turn 10; median TTFT stays flat at ~1.6–1.9 s as context grows from
  64K to 160K, versus 7.95 s (base) / 10.63 s (Swift) on the cold first turn.
- Swift and base have the same **90.3%** cache-hit ratio and nearly identical
  TTFT after warmup; Swift decode is **+12.3%** on average.
- The Swift cold turn was ~2.7 s slower than base in this run; this is one
  sample and not enough to attribute to prefill scaling (Test A prefill is only
  2–5% lower for Swift).

---

## Test D — Six-problem reasoning / thinking-token efficiency

Exact six-problem prompt and expected answers from `scripts/t5-reasoning.py` /
`scripts/ab-reasoning.py` and the README baseline: inclusion-exclusion (A),
LIS (B), CRT (C), divisor parity (D), digit sum of 2^100 (E), staircase (F).
Parameters: `temperature 0.7`, `top_p 0.9`, `seed 42`, thinking ON
(`reasoning_effort=high`, `reasoning_budget_tokens=20000`, `max_tokens=32768`),
2 runs per model. Scoring uses the same last-JSON-object parser.

| Arm | Correct | Mean reasoning tokens | Total reasoning tokens | Wall s (runs) | Mean wall s | Mean decode tok/s | Mean TTFT ms | Peak VRAM MiB |
|---|---|---:|---:|---|---:|---:|---:|---:|
| README baseline `high` (Strata 0.1.74, MTP, UD-IQ4_XS, 2026-12-07) | **6/6** | 1,783 | — | 4.9–5.4 | ~5.15 | 365 (engine) | — | — |
| Base Qwen4 here (UD-IQ4_XS, DFlash2, 0.1.83) | **6/6, 6/6** | 1,732 | 3,464 | 4.65, 3.66 | 4.15 | 501.1 | 606.6 | 23,796 |
| **Swift here (GSQ-RCO-IQ3_S, MTP, 0.1.83)** | **6/6, 6/6** | **1,399** | **2,798** | 4.44, 3.48 | **3.96** | 427.1 | 581.4 | **19,172** |

**Comparison:**

- **Accuracy:** both models scored **6/6 on both runs**, same as the README
  `high` baseline. Answers: `{"A":401,"B":4,"C":269,"D":385,"E":115,"F":89}` on
  every run.
- **Reasoning tokens:** README baseline 1,783 → base here 1,732 (**−2.9%**) →
  Swift **1,399** (**−21.5% vs README baseline**, **−19.2% vs base here**).
  Reasoning tokens are deterministic in both runs of each model (1,732 and
  1,399) at the same prompt/seed. This is a single six-problem workload, not a
  population benchmark; upstream UkisAI reports up to 54.2% median reduction on
  Terminal-Bench 2.1, which was not re-run here.
- **Wall time:** Swift mean 3.96 s vs README midpoint ~5.15 s (**−23.0%**) and
  vs base here 4.15 s (**−4.6%**, near the noise threshold). Base mean decode is
  higher (501.1 vs 427.1 tok/s with DFlash2), but base also generated more
  reasoning tokens (1,732 vs 1,399); with similar TTFT, Swift's smaller token
  count offsets its lower decode rate and gives the slightly lower wall time.
- **README baseline context:** in the README, six-problem `off` scored 4/6 with
  0 reasoning tokens and 1.3–1.7 s, `high` scored 6/6 with 1,783 tokens and
  4.9–5.4 s, and `xhigh` scored 6/6 with 6,046–11,760 tokens and 16.4–32.2 s.
  The `high` row is the closest reference for these runs.

---

## Test E — Long context 350K and 450K four-needle feasibility

Separate server sessions with `--max-context 524288`; 4-needle handbook from
`scripts/real-test.py` (`ap-southeast-3`, `47`, `Rahmawati`, `0x9F3A-B71C` at
5% / 30% / 62% / 93%); `temperature 0.0`, `reasoning_effort off`,
`max_tokens=512`; one request per size; unique nonce before the handbook.

| Model / config | Target | Prompt tokens | Retrieval score | Prefill tok/s | Decode tok/s | TTFT | Peak VRAM MiB | Peak RAM GiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Base Qwen4, UD-IQ4_XS, DFlash2, 524K | ~350K | 350,270 | **4/4** | 976.9 | 207.0 | 358,567.2 ms | 23,869 | 103.9 |
| Base Qwen4, UD-IQ4_XS, DFlash2, 524K | ~450K | 450,514 | **4/4** | 1,003.4 | 143.1 | 448,999.5 ms | 23,812 | 87.36 |
| **Swift, GSQ-RCO-IQ3_S, MTP, 524K** | ~350K | 350,270 | **4/4** | **6,262.8** | **267.9** | **55,928.4 ms** | **19,646** | **78.34** |
| **Swift, GSQ-RCO-IQ3_S, MTP, 524K** | ~450K | 450,515 | **4/4** | **5,619.6** | **227.8** | **80,168.0 ms** | **19,694** | **82.4** |

**Test E observations:**

- **Both models passed 4/4 at both lengths**, with 36-token answers
  (`finish_reason=stop`) and no OOM, crash, or FAIL. This is a feasibility test
  at ~350K and ~450K tokens, past Qwen's documented 262K reasoning + 131K answer
  envelope; it is not a production profile.
- **Swift is ~5.6–6.3K tok/s prefill at these lengths**, 5.6–6.4× faster than
  base in these sessions, and ~228–268 tok/s decode. Engine logs confirm the
  same client counts (`prompt 350270 tokens ... 6286.0 tok/s`, `prompt 450515
  tokens ... 5636.6 tok/s`).
- **VRAM headroom is the likely differentiator:** Swift leaves ~4.4–4.6 GiB
  free at load and peaks at 19.6–19.7 GiB; base loads with only ~0.35–0.9 GiB
  free and peaks at 23.8–23.9 GiB. Base KV-resident is 65,536 cells vs Swift
  32,768, and base uses UD-IQ4_XS + DFlash2 while Swift uses IQ3_S + MTP; this
  is not an isolated single-variable test, so the cause is stated as
  observation rather than proof.
- **Peak RAM** is total system RAM used (total minus available, matching
  `sample-resources.ps1`), including other processes and cache; base 350K
  recorded 103.9 GiB while base 450K recorded 87.36 GiB, so treat these as
  environment-inclusive peaks rather than model-attributed RAM. Swift recorded
  78.34 and 82.4 GiB. K/V pinned RAM at 524K is 5.16 GiB for both configs per
  engine logs.

---

## Direct comparison with the README baseline

| Metric | README baseline (Qwen4 standard) | Base Qwen4 here | Swift here | Notes |
|---|---|---|---|---|
| Best measured decode, 128K | **262.2 tok/s** (Strata q4-lite 0.1.74, vision on, MTP) | 232.7 prose / 396.6 JSON schema | 242.9 prose / 339.2 JSON schema | Different prompt shapes/output lengths; Test A prose is ~600–800 output tokens, baseline row is a 368-token prose cell; not a direct A/B |
| Six-problem `high` correctness | 6/6 | 6/6 (2/2 runs) | **6/6 (2/2 runs)** | Same prompt, seed 42, temp 0.7, top_p 0.9; engine/quant/drafter differ |
| Six-problem `high` reasoning tokens | 1,783 | 1,732 (−2.9%) | **1,399 (−21.5%)** | Swift also −19.2% vs base measured here |
| Six-problem `high` wall time | 4.9–5.4 s | 4.15 s mean | **3.96 s mean** | Swift −23.0% vs 5.15 s midpoint; base −19.4% |
| 384K–512K feasibility | Not pursued / outside envelope | 4/4 at 350K & 450K, but prefill ~977–1,003 tok/s at 524K | **4/4 at 350K & 450K, prefill 5,620–6,263 tok/s** | Test E configs: max-context 524288; base near-full VRAM |
| VRAM cost | Base T4 128K: 23,381 MiB (DFlash2), 23,922 MiB (MTP) | 23,772–23,823 MiB peak in Tests A–D; 23,812–23,869 MiB in E | **19,118–19,694 MiB peak** | Swift ~4.7 GiB lower; leaves room for long context |

**Reading the comparison:** the README baseline was measured on Strata 0.1.74
with MTP and a different prompt builder/date. Base here uses the same model
family and quant as the latest `T4` audit (UD-IQ4_XS, engine 0.1.83) but with
DFlash2; Swift here uses a different quant (GSQ-RCO IQ3_S) and its native MTP
drafter. The comparison is therefore useful for **direction and practical
magnitude**, not as an isolated quant/drafter A/B.

---

## Practical conclusion — best config for daily OpenCode multi-agent on 24 GB

1. **Primary recommendation for long-context / multi-agent work: Swift
   `UkisAI-GSQ-RCO-IQ3_S` on Strata 0.1.83 with native MTP** (`qwen4_mtp_mode:
   on`, `qwen4_mtp_spec: 3`, `--kv int8 --kv-resident 32768 --expert-cache auto
   --prefill 4096 --vram-reserve-mib 512`, vision on, `strict_model: true`).
   It keeps all 10,240 experts resident at **~19.1–19.7 GiB peak VRAM** (about
   4.4–5.0 GiB headroom), matches base on cache-hit TTFT (~1.7 s median in the
   10-turn loop), cuts six-problem reasoning tokens by **21.5%** vs README
   baseline with 6/6 accuracy, and is the only config that delivered
   **5.6–6.3K tok/s prefill at 350K–450K tokens** in Test E. Use the default
   262,144 context for daily sessions; raise `--max-context` to 524,288 only
   for deliberate long-context runs (Test E proved it fits on this machine).
2. **Keep base Qwen4 `UD-IQ4_XS` + DFlash2 as the structured-output/secondary
   profile** when all of these are true: context stays ≤262K, raw decode speed
   on JSON schema/code answers matters more than VRAM headroom, and you accept
   ~4.7 GiB higher VRAM use. Base was ~10–15% faster in decode on JSON/code
   Test A cells and ~17% faster on six-problem decode (501 vs 427 tok/s), but
   its 350K/450K Test E prefill collapsed to ~1,000 tok/s near the 24 GB limit.
3. **Multi-agent concurrency:** the tested server is single-slot
   (`concurrency.serving=1`); concurrency 2 gave useful overlap for short
   requests and strong shared-prefix reuse (~51K cached tokens per request,
   median TTFT ~3.48 s vs ~7.4 s at 1), but concurrency 4 mostly queued and
   produced high-variance TTFT/wall times. For a real multi-agent OpenCode
   session, either keep one active request per server and serialize agents, or
   explicitly start a `--parallel` config and re-measure; do not assume four
   simultaneous agents scale on the single-slot config.
4. **OpenCode prompting pattern:** keep a stable system/instructions prefix
   and append tool results/turns (Test C achieved **90.3% cache hit** and a flat
   ~1.7 s median TTFT from 64K to 160K). Do not put per-request nonces in the
   shared prefix; use unique nonces only for cold throughput cells. For JSON
   output, ask for the strict schema in the prompt and validate client-side
   (server `structured_output` is prompt-and-validate, `stream_buffered=true`,
   so measure throughput without `response_format`). For complete code files,
   raise `max_tokens` above 800—all Test A code runs hit the 800-token cap.
5. **Thinking effort:** use thinking ON (`reasoning_effort=high`,
   `reasoning_budget_tokens=20000`) for hard reasoning/agent tasks; Swift keeps
   6/6 with fewer reasoning tokens. For quick chat or structured bursts use
   `reasoning_effort=off` as in Tests A–C/E. The README guidance that `high` is
   the sweet spot still applies; Swift improves the token cost of that arm.
6. **Launchers:** the existing root `strata-*.ps1` scripts remain the
   baseline MTP/Q4_K_XL profiles and were not modified. New reproducible Swift
   helpers live in [`scripts/swift/start_strata_swift.ps1`](../scripts/swift/start_strata_swift.ps1)
   and [`scripts/swift/start_strata_dflash2.ps1`](../scripts/swift/start_strata_dflash2.ps1);
   the Swift server used model id `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`.

---

## Limitations

- **Cross-config, not a pure model A/B.** Swift and base differ in quantization
  (GSQ-RCO IQ3_S vs Unsloth UD-IQ4_XS), drafter (in-file MTP vs external
  DFlash2), and `--kv-resident` (32,768 vs 65,536). Same machine, engine
  binary, prompt builder, sampling, and measurement script were used.
- **Single machine, finite samples.** Test A: 2 runs per cell; Test B: 2
  waves per level; Test C: one 10-turn loop; Test D: 2 runs; Test E: one
  request per size. Differences below 5% are treated as noise.
- **Concurrency is bounded by the tested server config.** `concurrency.serving=1`
  in `/v1/status`; the B results show queueing/prefix-cache behavior, not a
  tuned `--parallel` deployment. Concurrency-4 rows have high variance (raw
  waves in JSON).
- **Test A code validation is a heuristic.** Every code run hit `max_tokens=800`
  (`finish_reason=length`); brace balance mostly reflects truncation, not Go
  correctness. No compiler was run.
- **Test E is feasibility only.** ~350K/450K exceeds the documented reasoning
  envelope; base vs Swift long-context cause is not isolated (VRAM headroom,
  kv-resident, quant, drafter all differ). Base peak RAM figures include
  other system usage and are not model-attributable.
- **No general quality benchmark.** Only the 6-problem arithmetic suite, the
  4-needle retrieval checks, and JSON-schema validation were run; upstream
  Swift claims (Terminal-Bench, LiveCodeBench, GPQA, etc.) are from the model
  card and were not reproduced here.
- **Storage/config differences:** Swift shards/trunk/pack live on
  `D:\StrataData`; base pack/model live on `C:\StrataModels` and the user
  Hugging Face cache. The base server started with 2,131–2,155 MiB idle VRAM
  (other desktop apps) versus 1,843–1,864 MiB for Swift; peak VRAM figures are
  total board usage.
- **Test E session timing:** base E requests took 358.6 s / 449.0 s to first
  token while Swift took 55.9 s / 80.2 s; engine logs agree with client counts.
  The cause of the base slowdown was not further isolated in this run.

---

## Artifacts and reproduction

Scripts (new, under `scripts/swift/`):

- [`scripts/swift/bench_swift_suite.py`](../scripts/swift/bench_swift_suite.py) —
  Tests A–E, OpenAI-compatible client, streaming metrics, resource sampler,
  metadata capture, incremental JSON + CSV output, FAIL recording.
- [`scripts/swift/start_strata_dflash2.ps1`](../scripts/swift/start_strata_dflash2.ps1) —
  dry-run-by-default Strata DFlash2 launcher (base UD-IQ4_XS).
- [`scripts/swift/start_strata_swift.ps1`](../scripts/swift/start_strata_swift.ps1) —
  dry-run-by-default Strata launcher for Swift GSQ-RCO IQ3_S with native MTP.

Raw results in `results/swift-2026-12/`:

| File | Content |
|---|---|
| `strata-0.1.83-dflash2-20261219-105902.json` / `.csv` | Base Qwen4 UD-IQ4_XS + DFlash2, Tests A–D (262,144 context) |
| `strata-0.1.83-dflash2-524k-20261219-110432.json` / `.csv` | Base Qwen4 + DFlash2, Test E (524,288 context) |
| `swift-gsq-rco-iq3_s-mtp-20261219-114053.json` / `.csv` | Swift UkisAI-GSQ-RCO-IQ3_S + MTP, Tests A–D (262,144 context) |
| `swift-gsq-rco-iq3_s-mtp-524k-20261219-114710.json` / `.csv` | Swift IQ3_S + MTP, Test E (524,288 context) |

Each JSON contains metadata (`endpoints` snapshots, engine config, server/engine
log key lines, hardware, resolved model), test methods, raw per-request/wave/turn
rows, validation details, error fields, and summaries; the CSV is a flat summary.
Local/gitignored artifacts: `logs/swift/*` (server logs, engine logs, configs,
PIDs, install log, console logs).

Example command used for a run:

```powershell
python scripts\swift\bench_swift_suite.py `
  --url http://127.0.0.1:18099 `
  --model qwen4-35b-a3b-ukisai-gsq-rco-iq3_s `
  --api-key local `
  --engine-label "strata-0.1.83-Swift-UKISAI-GSQ-RCO-IQ3_S-MTP-262k" `
  --config logs\swift\swift-mtp-262k.json `
  --server-log logs\swift\swift-mtp-262k-server.log `
  --engine-log logs\swift\swift-mtp-262k-engine.log `
  --tests A,B,C,D `
  --out results\swift-2026-12\swift-gsq-rco-iq3_s-mtp-YYYYMMDD-HHMMSS.json
```

Swift install command (download + prepare, `--no-start`):

```powershell
C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\python\python.exe `
  C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\setup.py `
  --family qwen4-35b-a3b --model UkisAI-GSQ-RCO-IQ3_S `
  --setup --no-start --yes `
  --data-dir D:\StrataData --models-dir D:\StrataData\models `
  --context 262144 --kv int8 --vision yes --mtp on --effort off `
  --ple default --vram-reserve-mib 512 --port 18099
```
