# Qwen4-35B-A3B — Local Audit, Optimization, and Benchmark

Machine: RTX 4090 24 GB · i9-13900K (24C/32T) · 128 GB RAM · Windows 11

Project: `C:\Users\MSI\qwen4-a3b-bench`

---

## Executive summary

| Target | Status | Evidence |
|---|---|---|
| **128K stable, no OOM** | **PASS** | 120,036 tokens fully filled (`truncated=0`), 4/4 retrieval tests correct, peak VRAM 23,398 MiB |
| **256K (stretch)** | **PARTIAL FAIL** | It loads (23,683 MiB) but prefill collapses to 277-320 tok/s with ~456 MiB VRAM left |
| **512K (feasibility test)** | **Not recommended** | Outside Qwen's design (reasoning ≤262K + answer ≤131K); KV alone is 7.7 GB |
| Best speed | **7,083 tok/s prefill, 165 tok/s decode** | UD-IQ4_XS + MTP, 128K, real chat API |

Main conclusion: **UD-IQ4_XS, not UD-Q4_K_XL, is the right quant for 24 GB.**
Q4_K_XL (33.75 GiB) forces ~20 GB of experts over PCIe on every token and
tops out at 75-87 tok/s. IQ4_XS puts 19,222 MiB of weights fully in VRAM →
145-175 tok/s.

---

## Stage 1 — Environment

| Item | Value |
|---|---|
| OS | Windows 11 Pro Education 26200 |
| Driver | 616.92 |
| GPU | RTX 4090, 24,563 MiB |
| CPU | i9-13900K, 24C/32T (8 P-core + 16 E-core) |
| RAM | 128 GB |
| Engine | llama.cpp **build 12966** (`8c5da94e7`), MSVC 19.44, "Compiled by the Unsloth team" |
| Studio | Unsloth Studio Desktop 0.1.929-beta |

### Idle VRAM usage

`nvidia-smi` does not report per-process numbers on WDDM, so the
`GPU Process Memory(*)\Local Usage` counter was used.

| Consumer | MiB |
|---|---|
| `llama-server.exe` | 22,621 |
| every other process (84 processes) | **569** |
| largest non-llama (`craft-anything`) | 97 |
| `dwm` | 83 |

**No non-llama process is over 300 MB.** The whole desktop is ±0.6-1.1 GB, and
that is the reserve used in every calculation.

### Model inventory

| File | Size |
|---|---|
| `UD-Q4_K_XL` shard 1 + 2 | 23.02 + 10.73 = **33.75 GiB** |
| `UD-IQ4_XS` shard 1 + 2 | 19.11 + 10.73 = **29.84 GiB** |
| `mmproj-F16.gguf` | 0.84 GiB |

Two notes:

* `blobs\513d029c…` looks like 0 bytes but is a **symlink into the shared-blob
  store** (`hub\blobs\bf\bf4ee…`, 19.11 GiB). Not a broken download.
* Shard 2 is shared by Q4_K_XL and IQ4_XS. This is **not** a bug: shard 2 is the
  engram (PLE) table, which is byte-identical across all quants. Strata's
  sources independently confirm the same.

### Architecture (read from GGUF metadata)

`qwen4exp` · 41 blocks · context 1,048,576 · embd 2,048 · 16 head / **2 KV head**
· key/value 256 · 256 experts (8 active) · expert FF 512.

Hybrid: **10 full-attention layers** (Qwen Sparse Attention, indexer `top_k 2048`)
+ 30 Gated DeltaNet layers (fixed state) + 1 MTP layer.

---

## Stage 2 — Flag verification (b12966)

Every flag name was verified through `llama-server.exe --help`, not guessed.
Full file: `llama-server-help.txt`.

| Requested | Exists? | Official form |
|---|---|---|
| single stream | yes | `-np, --parallel N` |
| context | yes | `-c, --ctx-size N` |
| KV quantization | yes | `-ctk/--cache-type-k`, `-ctv/--cache-type-v`; `f32 f16 bf16 f8_e4m3 q8_0 q4_0 q4_1 iq4_nl q5_0 q5_1` |
| cache RAM | yes | `-cram, --cache-ram N\|auto` |
| fit | yes | `-fit, --fit [on\|off]` (default on) |
| MoE cache | yes | `--moe-cache-mib N\|auto` |
| vision on CPU | yes | `--mmproj-offload / --no-mmproj-offload` |
| flash attention | yes | `-fa, --flash-attn [on\|off\|auto]` |
| thread | yes | `-t/--threads`, `-tb/--threads-batch` |
| `--no-context-shift` | yes | the `--context-shift` pair |
| `--ubatch-size` | yes | `-ub, --ubatch-size N` |
| `--ctx-checkpoints` | yes | `-ctxcp, --ctx-checkpoints N` + `--checkpoint-min-step` |
| `--defrag` | **no** | does not exist |
| `--mlock` / `--mmap` | **no** | removed in this fork |

Extras that were found and used: `--kv-unified`, `--moe-cache-cpu-share`,
`-ncmoe/--n-cpu-moe`, `-ot/--override-tensor`, `-C/-Cr` (CPU affinity),
`--fit-ctx`, `--load-mode`, `--lazy-mode`, `--spec-type` (accepts a
comma-separated list), `--spec-draft-n-max`.

---

## Stage 3 — Real memory and KV budget

### Measured buffers (not estimates)

`-c 149248 --parallel 4`, Q4_K_XL:

| Buffer | MiB |
|---|---|
| CPU model (engram, always host) | 10,986.57 |
| CUDA0 model (dense/attention) | 2,324.32 |
| CUDA_Host model (experts, pinned) | 20,672.81 |
| CUDA0 KV (main) | 2,915.00 |
| CUDA0 KV (indexer) | 728.75 |
| CUDA0 RS (SSM state, 4 slots) | 252.38 |
| CUDA0 compute @ ubatch 2048 | 2,681.93 |
| MoE cache (auto) | 13,082.72 of 20,400 |

### KV cost per token

```
main    = 10 layers × 2 KV head × (256 K + 256 V) × 2 B = 20.0 KiB/token  [f16]
indexer = 5.0 KiB/token                                  [f16, unaffected by -ctk/-ctv]
total   = 25.0 KiB/token
```

Cross-check: 149,248 × 20.0 KiB = 2,915 MiB — **exactly** the measured buffer.
149,248 × 5.0 KiB = 729 MiB — exact. The model is valid.

| Context | f16 | q8_0 | q4_0 |
|---|---|---|---|
| 128K | 3.20 GiB | 1.92 GiB | 1.28 GiB |
| 256K | 6.40 GiB | 3.84 GiB | 2.56 GiB |
| 512K | 12.80 GiB | 7.68 GiB | 5.12 GiB |

### Does 128K fit without excessive eviction?

**Yes, with margin.** On Q4_K_XL 128K f16, `--fit` put 2,324 MiB on the GPU,
20,673 MiB on the host, and gave the MoE cache 15,175 MiB of 20,400 — **74%
experts resident**. On IQ4_XS 128K, all 19,222 MiB of weights are resident on
the GPU (0% streaming).

---

## Benchmark results

Structured synthetic prompt (prose + Python/TypeScript/C++ + JSON + CSV), a
unique nonce on the first line, `cache_prompt:false` so `prompt_n` is real
prefill. `ignore_eos:true` so the whole decode window is measured.

### Context curve — Q4_K_XL, original Studio config (149K pool, f16, ubatch 2048)

| Filled prompt | Prefill tok/s | Decode tok/s | Peak VRAM |
|---|---|---|---|
| 2,000 | 2,189 | 101.7 | 23,746 |
| 7,964 | 2,315 | 101.4 | 23,746 |
| 32,000 | 2,395 | 95.8 | 23,746 |
| 63,832 | 2,334 | 88.8 | 23,830 |
| **120,036** | **2,235** | **86.6** | 23,834 |

Prefill is practically **flat** (sparse indexer + 30 recurrent layers). Decode
falls smoothly from 101.7 to 86.6 (-15%).

### Configuration comparison at ~120K filled

| Configuration | Prefill | Decode | Note |
|---|---|---|---|
| Q4_K_XL, f16, ub 2048, no MTP | 1,879 | 75.8 | `load-mode none` |
| Q4_K_XL, q8_0, ub 1024, **MTP** | 1,036 | 77.1 | MTP barely helps |
| **IQ4_XS, q8_0, ub 1024, MTP** | 5,207 | **119.0** | acceptance 0.808 |
| IQ4_XS + MTP + `ngram-mod` | 5,228 | 101.5 | **worse** |
| **IQ4_XS + MTP + `-ot` engram** | **7,083** | **145.0** | real chat API, 110K |

MTP does not help Q4_K_XL because the bottleneck is streaming experts over
PCIe: every draft still needs a full forward pass. On IQ4_XS (experts resident)
MTP works as it should.

### Real tests (not just throughput)

Long technical document, 4 facts planted at 5% / 30% / 62% / 93%, answered
through `/v1/chat/completions` with thinking enabled.

| Test | Prompt | Result | Prefill | Decode | Wall |
|---|---|---|---|---|---|
| Retrieve 4 facts | 110,056 | **4/4 correct** | 7,083 | 145.0 | 16.2 s |
| Order of appearance | 85,717 | **4/4 correct & in order** | 7,597 | 165.2 | 13.3 s |

Answer: `1: ap-southeast-3 / 2: 47 / 3: Rahmawati / 4: 0x9F3A-B71C` — the
requested format was followed without extra chatter.

---

## Codebase presets (64K – 256K), measured

One driver, one server at a time, `cache_prompt=false`.

| Preset | Quant | KV | Ctx | Filled prompt | Prefill tok/s | Decode tok/s | Peak VRAM |
|---|---|---|---|---|---|---|---|
| 64K | IQ4_XS | q8_0 | 65,536 | 56,164 | **7,538** | **202.5** | 21,947 |
| 96K | IQ4_XS | q8_0 | 98,304 | 88,231 | 7,387 | 136.6 | 22,743 |
| 128K | IQ4_XS | q8_0 | 131,072 | 120,042 | 7,101 | 126.1 | 23,555 |
| 128K quality | Q4_K_XL | f16 | 131,072 | 120,042 | 1,853 | 89.1 | 22,767 |
| 192K | Q4_K_XL | q8_0 | 196,608 | 183,611 | 1,803 | 52.5 | 22,097 |
| **256K** | Q4_K_XL | q8_0 | 262,144 | **248,041** | 1,754 | 61.3 | 23,167 |

Note: 192K decode at 52.5 tok/s is **below** the 60-80 target. That is a
context-length effect (183K), not the cache — the MoE cache is already active
at 11,995 MiB / 57% resident.

---

## The tuning findings that mattered

1. **`--load-mode none` is mandatory.** The default `auto` (= mmap) drops
   experts into a pageable `CPU_Mapped` buffer. Measured **61.3 → 75.8 tok/s**
   from this change alone.
2. **`-ot per_layer_token_embd=CPU`.** The 11 GB engram is pinned to the CPU
   explicitly. Prefill rises from 5,207 → 7,083 tok/s.
3. **MTP `draft-mtp`, `n-max 2`.** With the old MTP head, depth 3+ and
   `ngram-mod` were both slower (ngram-mod: 119 → 101 tok/s, acceptance
   0.81 → 0.52). The 2026-12-07 MTP head reverses the depth conclusion: n-max
   3-4 is now faster - see "MTP update 2026-12-09".
4. **CUDA 13 runtime from the Studio torch package.** `ggml-cuda.dll` in this
   build links CUDA 13; the `CUDA\v12.9` toolkit on PATH is the wrong major
   version. Without the torch directory the server **silently falls back to
   CPU** and still "looks healthy".
5. **`--fit` has coarse granularity for IQ4_XS at 256K.** Measured only
   2,054 MiB on the GPU + 17,501 MiB to the host. `-ngl 99` forces the full
   19,222 MiB. The opposite also happens: Q4_K_XL at 192K was pushed **entirely
   onto the GPU** (23,290 MiB, 88 MiB left), collapsing prefill to 68.9 tok/s.
   The fix is `--cpu-moe`.
6. **`--kv-unified` changes the meaning of `--parallel`.** The 149,248 pool is
   shared; a single request can already use the whole pool. The assumption
   "4 slots → 37K per request" does not hold for one request — proven by the
   120,036-token request that went through without a restart.
7. **`ubatch` decides whether IQ4_XS prefill lives or dies.** At 128K,
   `ubatch 2048` leaves ~300 MiB VRAM and prefill drops to 2,390 tok/s;
   `ubatch 1024` leaves ~1.9 GB and prefill stays at **7,101 tok/s**. For
   Q4_K_XL it is the opposite, because its experts live on the host.
8. **`--cpu-moe` + `--moe-cache-mib auto` allocates a ZERO-sized cache.**
   Measured only 7,096 MiB used, **13,902 MiB VRAM idle**, and no "MoE cache
   size" line in the log; decode 54.7 tok/s. With an explicit
   `--moe-cache-mib` → cache 11,995 MiB (57% experts resident), and at 128K
   decode rose **43.4 → 89.1 tok/s**.

---

## Failures that were reported, not forced

### 256K — my initial conclusion was wrong, and has been corrected

The first attempt with **IQ4_XS** did collapse: it loaded (23,683 MiB) but
left only ~456 MiB, and prefill fell to 277-320 tok/s from the start.

The cause was placement, not 256K itself. With **Q4_K_XL + `--cpu-moe` +
an explicit MoE cache**, 256K runs:

| Configuration | Filled prompt | Prefill | Decode | VRAM |
|---|---|---|---|---|
| IQ4_XS, `--fit` (first attempt) | 147,456 (0.61) | **277-320** | — | 23,683 |
| **Q4_K_XL, `--cpu-moe`, cache 11 GB** | **248,041** | **1,754** | **61.3** | 23,167 |

### 512K

KV q8_0 alone is 7.68 GB, leaving ~10 GB for experts out of 20.9 GB → only
~45% resident. Add Qwen's own guidance limiting reasoning to 262K + 131K
answer, and 512K sits **outside the model's design**. It is kept as a
feasibility script.

---

## Artifacts

| File | Contents |
|---|---|
| `run-speed.ps1` | speed profile (IQ4_XS 128K, MTP) |
| `run-balanced.ps1` | balanced profile (IQ4_XS 256K, MTP) |
| `run-quality.ps1` | quality profile (Q4_K_XL 128K, f16 KV) |
| `run-128k.ps1` / `run-256k.ps1` / `run-512k-feasibility.ps1` | profiles matching the original brief |
| `scripts/launch-profile.ps1` | launcher engine; prints the command, checks port, checks CUDA |
| `scripts/bench.py` + `bench.ps1` | throughput benchmark + VRAM/RAM sampler |
| `scripts/real-test.py` + `real-test-order.py` | retrieval & ordering tests through the chat API |
| `scripts/sample-resources.ps1` | VRAM/RAM sampler |
| `scripts/gguf_meta.py` | GGUF metadata reader |
| `scripts/estimate.py` | VRAM budget calculator |
| `scripts/aggregate.py` | aggregates results into a table |
| `llama-server-help.txt`, `model-meta.json` | raw evidence |
| `docs/profiles.md` | summary of the three profiles |
| `scripts/probe-dspine.ps1` | read-only DSpine2 support probe (no installs/downloads) |
| `scripts/bench-dspine.py` | SGLang `/generate` benchmark client for DSpine2 (mock-tested only) |
| `docs/engines/dspine.md` | DSpine2 upstream status and 24 GB feasibility (not benchmarked) |
| `docs/engines/polystrata.md` | PolyStrata Phase 0–1 report (strata-poly 0.1.66; throughput only; not promoted) |
| `docs/polystrata-plan.md` | PolyStrata Qwen4 bring-up plan and AI-agent handoff |
| `results/qwen4-2026-12/strata-update-check-2026-12-20.json` | local Strata version and v0.2.35 update-check evidence |
| `results/qwen4-2026-12/dspine-probe-2026-12-20.json` | DSpine2 read-only capability probe evidence |
| `results/`, `logs/` | result JSON and server logs |

All launcher scripts are **dry-run by default**; `-Run` executes.

---

## Notes on Strata

Strata (**`Niko1221/Strata`**, MIT, 51k stars) is real and already installed on
this machine, but the version here was **0.2.10** with only the DeepSeek engine
— Qwen4 only arrived in **0.2.26** with the `strata-q4-lite` engine.

What was done:

| Step | Result |
|---|---|
| Terminal 0.2.10 → **0.2.27** | installed, checksum + feed signature passed |
| `q4_lite` engine **0.1.74** (cuda13) | installed, 931 MB |
| SHA-256 verification of shard 1 & 2 | **passed** (24.72 GB + 11.52 GB) |
| `qwen4_split_gguf.py` | `trunk40.gguf`, 1,021 tensors, trunk 40 (+1 MTP excluded), **23.0 GB** |
| `iq_pack.py` | pack at `C:\StrataModels\packs\qwen4-35b-a3b-ud-q4_k_xl` |
| Model registered | `qwen4-35b-a3b-ud-q4_k_xl  present` |

Strata's sources confirm two things I also measured myself: shard 2 (engram)
is byte-identical across quants, and `UD-IQ4_XS` is described as "faster, fits
fully on a 24 GB card".

**Important correction:** the `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` sidecar (1.95 GB)
is **no longer used** by 0.2.27 — Strata builds its own `mtp-rt` (~923 MiB)
via `mtp_fetch → mtp_pack → mtp_rt`. I had downloaded that 1.914 MB file
(hash `397B01D2…` matched the table, so it is genuine), but the file is
**unused** and can be deleted from `qwen4-a3b-bench\strata-mtp\`.

### Strata results - measured matrix

Every number below uses a method **cross-validated against the engine log**
(`answering: ... tok/s`), not just trusting one script against another. Two
earlier methodology mistakes were discarded:

- decode from the difference of two output lengths is contaminated by prefill
  variation whose size is comparable to the decode duration itself;
- "first token" was counted from `content`, but with thinking active the first
  token is `reasoning_content`, so what was measured was actually the end of
  the thinking phase.

Method used: prefill = `prompt_tokens / time to first token (of any kind)`;
decode = `(completion_tokens - 1) / (total - time to first token)`.

| Build | Ctx | KV | MTP | Prompt | Prefill | Decode | VRAM |
|---|---|---|---|---|---|---|---|
| UD-IQ4_XS | 131,072 | int8 | off | 119,928 | 7,176 | 241.3 | 22,023 |
| **UD-IQ4_XS** | **131,072** | **int8** | **on** | 119,928 | 7,176 | **250.4** | 22,036 |
| UD-IQ4_XS | 131,072 | fp16 | on | 119,927 | 5,717 | 230.7 | 22,075 |
| UD-Q4_K_XL | 131,072 | int8 | on | 119,927 | 6,597 | 209.4 | 22,099 |
| UD-IQ4_XS | 262,144 | int8 | off | 233,815 | 6,744 | 209.0 | 22,098 |
| UD-IQ4_XS | 262,144 | int8 | on | 233,815 | 6,762 | 212.2 | 22,116 |
| **UD-IQ4_XS** | **262,144** | **q4_0** | **on** | 233,815 | 6,287 | **242.3** | 22,131 |

Four things that contradict the initial guesses:

1. **MTP is only +3.8% at 128K and +1.5% at 256K**, far from the ~1.3x claim.
   Strata's expert cache is already 99.8-99.9% hit, so the forward pass is no
   longer the bottleneck a drafter could help. (The 2026-12-07 MTP head changes
   this: 128K MTP-on is now 262.2 vs 188.4 MTP-off - see "MTP update 2026-12-09".)
2. **fp16 KV is slower than int8** (5,717 vs 7,176 prefill; 230.7 vs 250.4
   decode). The larger cache takes expert-cache room and bandwidth.
3. **q4_0 KV at 256K is in fact the fastest configuration** (242.3 tok/s, +14%
   over int8), because a smaller KV leaves more room for experts.
4. **Q4_K_XL is still viable at 128K** (6,597 / 209.4) because the expert cache
   absorbs the spill, far from what a plain mmap load does.

The run config the engine actually used is visible in
`%LOCALAPPDATA%\Strata\procs\<pid>.json`, and confirms MTP uses
`--spec 3 --spec-min-p 0.5` (not 2, as Unsloth recommends for llama.cpp).

### Strata vs llama.cpp, per quant

| Quant | Engine | Prompt | Prefill | Decode | Prefill/decode ratio |
|---|---|---|---|---|---|
| UD-IQ4_XS | llama.cpp b12966 (MTP) | 110,056 | 7,083 | 145.0 | - |
| UD-IQ4_XS | **Strata** (MTP) | 119,928 | **7,176** | **250.4** | **1.01x / 1.73x** |
| UD-Q4_K_XL | llama.cpp b12966 | 120,036 | 2,235 | 86.6 | - |
| UD-Q4_K_XL | **Strata** (MTP) | 119,927 | **6,597** | **209.4** | **2.95x / 2.42x** |

A more honest conclusion than before: on **IQ4_XS prefill is at parity**
(7,176 vs 7,083) and Strata wins decode (1.7x). Strata's big lead appears on
**Q4_K_XL**, where llama.cpp has to stream ~20 GB of experts over PCIe while
Strata keeps 99.9% in cache.

### MTP update 2026-12-09 (revision `252c8a4e`)

Unsloth re-released the MTP head on 2026-12-07. It was grafted into
`UD-IQ4_XS` and `UD-Q4_K_XL` shard 1 with the official `MTP/graft_mtp.py`; the
resulting sha256 matches Hugging Face (`9ac1d6d2…`, `df7f699d…`). Strata's
`mtp-rt` was rebuilt on 2026-12-08.

Re-measured 2026-12-09, same prompt builder, 368 output tokens:

| Engine | Arm | Decode | Acceptance per position |
|---|---|---|---|
| llama.cpp 32K | MTP off | 146.0 | - |
| llama.cpp 32K | old MTP, n-max 2 | 231.1 | 0.897 (1.000 / 0.794) |
| llama.cpp 32K | new MTP standalone, n-max 2 | 243.1 | 0.992 (1.000 / 0.984) |
| llama.cpp 32K | new MTP grafted, n-max 2 | 244.0 | 0.988 (1.000 / 0.976) |
| llama.cpp 32K | new MTP grafted, n-max 3 | 277.2 | 0.982 (0.989 / 0.978 / 0.978) |
| llama.cpp 32K | new MTP grafted, n-max 4 | **286.8** | 0.920 (1.000 / 0.962 / 0.886 / 0.797) |
| llama.cpp 128K | new MTP grafted, n-max 2 | 212.0 | 0.901 (0.939 / 0.863) |
| llama.cpp 128K | new MTP grafted, n-max 3 | 251.6 | 0.986 (1.000 / 0.978 / 0.968) |
| llama.cpp 128K | new MTP grafted, n-max 4 | 260.2 | 0.990 (1.000 / 0.986 / 0.986 / 0.986) |
| llama.cpp 32K | Q4_K_XL after graft, n-max 3 | 167.5 | 1.000 (1.000 / 1.000 / 0.989) |
| Strata 128K | MTP off | 188.4 | - |
| Strata 128K | new MTP | **262.2** | - |

The consequence: the old claims "MTP is only +3.8%" and "depth 3+ is slower"
apply to the old head. With the new head, draft position 2 acceptance jumps
**0.794 → 0.984**, and n-max 3-4 is now faster (243 → 277 → 287 tok/s).
Strata 128K MTP-on: 250.9 → 262.2. These are still single 368-token samples at
temperature 1.0; do not treat differences below ~5% as certain. At 128K the
curve is the same: 212.0 (n2) → 251.6 (n3) → 260.2 (n4) with identical peak
VRAM, so `run-speed.ps1` now uses n-max 3. The grafted `UD-Q4_K_XL` reaches
acceptance 1.000 at n-max 3 (32K, `--cpu-moe` + 12 GB expert cache;
2,348 / 167.5 tok/s) - without the forced layout the same file collapses to
100.4 / 27.0.

**Why Strata is faster.** Strata's own server telemetry answers it:
`expert cache 99.8-99.9% hit` on every run, while llama.cpp with
`--moe-cache-mib auto` keeps only some experts and reads the rest over PCIe on
every token.

**A trap that was found.** With a small `max_tokens`, Qwen4 can spend the
entire quota on *thinking* and never answer:
`the reply reached max tokens while still thinking, so it has no answer`.
Strata suggests `reasoning_budget_tokens` (per request or in
`strata-<model>.json`) so some room is left for the answer. For throughput
measurement this does not matter, but for real use it does.

---

## 2026-12-08 update - MTP Dec 7 and the Basalt RadixArk pack

**Strata (MTP Q8_0 Dec 7 vs Dec 5).** Identical prompts of ~119.9K tokens
(128K) or ~233.8K (256K), 6 runs per arm, spec 3, kv int8. Q4_K_XL:
227.6 -> 241.5 tok/s (+6.1%) at 128K and 205.1 -> 219.9 (+7.2%) at 256K;
IQ4_XS: 227.0 -> 256.6 tok/s (+13.0% including one stall; +6.6% without it)
at 128K and 219.1 -> 249.0 (+13.6%) at 256K. Prefill and MTP VRAM did not
change (928 -> 926 MiB). The acceptance rate fell because the new drafter
accepts longer chains (proposals per request rose 190 -> 217/282 at 128K).

**Basalt (RadixArk NVFP4 pack).** The RadixArk NVFP4 checkpoint was converted
to a 42.26 GiB `.basalt` pack (vision + MTP from the checkpoint, no DFlash2).
Without drafting the two packs are identical (164.3 tok/s), but the new pack's
MTP reaches 263.3 tok/s vs 196.3 tok/s for the old DFlash2 pack (+34%) at 128K,
and 200.2 -> 214.2 tok/s (+7.0%) at 256K. Basalt quality table: KLD 0.0196 vs
0.0230, top-1 95.69% vs 95.19%. Aider smoke: old pack 3/5, RadixArk 4/5
(different task sets, not paired).

**2026-12-07 matrix (smoke).** Overall 8% (Basalt) vs 22% (Strata); aider 20%
vs 80%, gpqa 20% vs 30%, arc_agi 40% vs 40%, hle/swe 0. Aider is the only cell
with a large gap and n=5 (Fisher p~0.21), so it is a signal, not proof.

Details: `docs/mtp-and-basalt.md`; data: `results/mtp-ab-*`,
`results/basalt-ab-*`, `results/aider-*`, `results/benchmark-matrix-2026-12-07.csv`.

---

## DSpine2 (upstream SGLang path — not benchmarked here)

**Status:** none of `llama.cpp b12966`/`b13029`/`b13400`, `Strata q4-lite
0.1.74` / Terminal `0.2.27` or main engine `0.1.83` / Terminal `0.2.33`, or
`Basalt-RTX40` (audited `v0.3.3` / local `v0.3.12`) supports DSpine2. The only
official path is SGLang 1.0.0 + `sglang-dspine` for
`tencent/Qwen4-35B-A3B-DSpine2-b8` (Apache-2.0, `model.safetensors`
1,217,486,672 bytes / ~1.13 GiB, 608.7M params, 5 layers, block 8 = 1 anchor +
7 proposals, 128K training, target config `Qwen/Qwen4-35B-A3B-FP8`).

Upstream mean accepted length (including target bonus token; not tok/s): 4.02
overall, 5.12 at 64K–128K; model card baselines Native MTP 2.50, DFlash2
RadixArk 3.07, DMTP 3.55. **Not measured in this repo.**

**24 GB blocker:** SGLang lists Qwen4-35B-A3B sizes ~106 GiB BF16 / ~56 GiB FP8
/ ~44 GiB NVFP4 including PLE; its smallest validated NVFP4 recipe is an RTX
5090 32 GB at ~27.9–29.6 GiB VRAM with PLE offloaded to host RAM. No 24 GB
DSpine2 recipe is validated, and the draft checkpoint is configured for FP8
weights.

**Local probe (2026-12-20):** probe result
[`../results/qwen4-2026-12/dspine-probe-2026-12-20.json`](../results/qwen4-2026-12/dspine-probe-2026-12-20.json)
records `supports_dspine=false` for the three engines, no SGLang / plugin /
torch in the checked Python, no DSpine2-b8 checkpoint in the local HF cache,
and `ready_for_benchmark=false`. Read-only probe:
[`../scripts/probe-dspine.ps1`](../scripts/probe-dspine.ps1); benchmark client
(mock-tested only): [`../scripts/bench-dspine.py`](../scripts/bench-dspine.py).
Full notes: [`engines/dspine.md`](engines/dspine.md).

---

## Strata update check (2026-12-20)

Checked local install and upstream release; **no new benchmark rows were run
by this check**. T3–T5 already measure local main engine 0.1.83 on Terminal
0.2.33; the legacy baseline matrix in this report remains Terminal 0.2.27 /
`q4-lite` 0.1.74.

| Item | Value |
|---|---|
| Local terminal | `strata 0.2.33` (build `0.1.83`; Python 3.12.15; Control bundle 0.1.83, commit `4f07a6b1821ddb9f367ed113d68341d7761b1ceb`, archive `strata-terminal-0.1.83-windows-x86_64.zip`) |
| Local q4-lite engines | `0.1.83` in use/newest (`800 MB` reported) and `0.1.74` still installed (`931 MB`) |
| Initial default update check | feed `v0.2.33` sequence `158` (generated `2026-12-16T11:53:22Z`): `q4-lite` 0.1.83 and Control 0.1.83 current, app 0.2.33 unknown-installed |
| Upstream latest release | **Strata 0.2.35**, published 2026-12-19 (`v0.2.35`): app 0.2.35, Control 0.1.85, new `strata-nemochonk` 0.1.85 engine; new 0.1.85 Qwen4 engines for AMD and Mac; Windows NVIDIA q4-lite offered **0.1.84** |
| Update check against v0.2.35 feed | feed sequence `160` (generated `2026-12-19T13:39:46Z`): `q4-lite` installed `0.1.83` -> offered `0.1.84` (`available`, download `539,093,894` bytes); Control `0.1.83` -> `0.1.85` (`available`, `63,938,706` bytes); app offered `0.2.35` (`104,797,682` bytes); top-level `strata-engine` offered `0.1.84` Windows CUDA 13 (`build_id debef41f5c88+cuda13.0`, `532,961,619` bytes). After this check the CLI's default feed resolves to `v0.2.35` (the feed used last) and reports the same offers. |
| Benchmark status | **Not re-run** on 0.1.83 / 0.1.84 / 0.1.85 by this check. At check time a Muse Glimmer `llama-server` on `:18097` used `17,905 MiB` VRAM (`6,234 MiB` free); it was not stopped. |
| Evidence | [`../results/qwen4-2026-12/strata-update-check-2026-12-20.json`](../results/qwen4-2026-12/strata-update-check-2026-12-20.json) |

Release notes say `strata update` should be run twice for a terminal update
(first run brings the new Control; the second brings the engines it picks);
`strata update --check --feed <url>` is read-only. Launcher flags, presets and
`scripts/` paths were not changed by this check.

---

## PolyStrata (`strata-poly` 0.1.66 / `v0.2.20-poly.16`) — Phase 0–1, 2026-12-20

Phase 0 smoke passed and Phase 1 throughput matrix completed (22 arms × 3
runs = 66 runs, 0 failures: `UD-IQ4_XS`, `UD-Q4_K_XL` and custom-`--custom-gguf`
`GSQ-RCO-Q4_K_S`) on isolated `D:\polystrata`; Muse Glimmer on `:18097` was
stopped with user approval and not restarted. Full detail:
[`engines/polystrata.md`](engines/polystrata.md). Summary:

- **Setup:** Windows CUDA 13 archive 121,854,879 bytes, SHA-256 `0c88edbc…`
  verified; local `UD-IQ4_XS` / `UD-Q4_K_XL` shards reused via hardlinks and
  verified against the pinned Unsloth revision `3260a77d…` (no 32–36 GB
  download); `--kv q8_0 --vram-reserve-mib 1280 --threads 15`, vision off.
  GSQ-RCO-Q4_K_S (ISTA-DASLab local file) installed via `--custom-gguf` as
  custom size Q4_K_S (this release's `--family qwen4-gsq` lists only IQ2_S/
  Q2_K_XL/IQ3_XXS/IQ3_S; header-matched, no pinned SHA check), sharing the PLE
  table shard via hardlinks (no 40 GB download).
- **Phase 0:** loaded `UD-IQ4_XS` at context 131,072 on `127.0.0.1:18096`
  (`/health` `loaded=true`, `api_key=false`), ready in ~15.7 s wall, engine
  log 11.1 s; one chat reply `OK` (HTTP 200, 15 prompt / 2 completion tokens,
  0.458 s); 18,251 MiB startup-poll VRAM peak; server stopped after smoke.
- **Phase 1 (3-run means, prefill / decode tok/s):** 128K `UD-IQ4_XS` MTP
  **4,810.4 / 181.3**, DFlash2 **5,116.4 / 195.8**, `--no-draft`
  **5,171.8 / 145.9**; 256K `UD-IQ4_XS` MTP **4,819.5 / 169.7**, DFlash2
  **5,033.1 / 170.0**; 128K `UD-Q4_K_XL` MTP **5,084.0 / 162.6**, DFlash2
  **5,491.6 / 190.2**; 256K `UD-Q4_K_XL` MTP **5,347.5 / 147.8**, DFlash2
  **5,670.0 / 166.8**; 128K `GSQ-RCO-Q4_K_S` MTP **5,443.0 / 175.6**, DFlash2
  **5,617.0 / 184.4**, `--no-draft` **5,465.4 / 137.4**; 256K
  `GSQ-RCO-Q4_K_S` MTP **5,035.2 / 151.5**, DFlash2 **5,359.1 / 170.7**; full
  32K/64K/128K/256K table in the report.
- **Comparison:** below current Strata 0.1.83 T3/T4/T5 rows at the primary
  128K/256K cells and below the legacy matrix; Q4_K_XL is closer but decode is
  still lower than T3, and GSQ-RCO-Q4_K_S is below T5 (120K 7,455 / 242.7;
  233K 6,872 / 222.2). Lower VRAM peak (~18.1–18.5 GiB) comes from
  PolyStrata's ~17.5 GiB WDDM cliff cap leaving ~6 GiB free, not a leaner
  footprint (IQ4_XS MTP 8,849/10,496 experts in VRAM, later shrank to 8,574;
  Q4_K_XL MTP 7,092/10,496, 4,051 outside in 8.1 GiB pinned RAM;
  GSQ-Q4_K_S MTP 8,882/10,496).
- **Caveats:** request omitted `reasoning_effort`, so PolyStrata default
  thinking (`high`) applied (285–1,657 reasoning chars/run; 4 UD runs ended
  `answer_chars=0`, none GSQ); DFlash2 loaded as engine-reported `Q4_0`;
  GSQ-RCO-Q4_K_S was header-matched custom input; prefill declined from run 1
  to run 3 in every arm (cause not isolated).
- **Verdict:** not promoted; Phase 2 quality/lossless checks and Phase 3
  experimental switches were not run. Raw: `results/polystrata-2026-12/`
  (preflight, smoke, `phase1/` 66 run JSONs, summary JSON; logs under
  `D:\polystrata\logs\phase1\`).
