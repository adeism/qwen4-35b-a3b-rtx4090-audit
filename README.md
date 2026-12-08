# Qwen4-35B-A3B on one RTX 4090 — measured audit and tuned configs

An audit of Qwen4-35B-A3B (hybrid SSM + sparse-attention MoE, 41 blocks,
1M native context) on a single 24 GB card, comparing **llama.cpp b12966**
against **Strata q4-lite 0.1.74**. Every number here was measured on the
machine below. Where something could not be proven, it is marked as such.

**Hardware:** RTX 4090 24,563 MiB (driver 616.92) · i9-13900K 24C/32T ·
128 GB RAM · NVMe 2 TB · Windows 11 build 26200
**Models:** `unsloth/Qwen4-35B-A3B-GGUF` @ `85a51187…` — `UD-IQ4_XS` 29.84 GiB,
`UD-Q4_K_XL` 33.75 GiB

---

## Headline

| Target | Result |
|---|---|
| 128K, stable, no OOM | **Pass** — 120,042 tokens filled, `truncated=0`, 4/4 retrieval correct |
| 256K | **Pass with the right placement** — 248,041 tokens (llama.cpp), 233,815 (Strata) |
| 512K | **Not pursued** — outside Qwen's own envelope (262,144 reasoning + 131,072 answer) |
| Best measured | **7,538 tok/s prefill**, **250.4 tok/s decode** |

The short version: on 24 GB the quant decides everything. `UD-IQ4_XS` keeps all
19.2 GB of weights in VRAM. `UD-Q4_K_XL` (33.75 GiB) cannot, and where the
experts end up — VRAM cache or PCIe stream — is worth **2.4x to 2.9x** decode.

---

## Results

### Strata `q4-lite` 0.1.74 — configuration matrix

Prefill = `prompt_tokens / t_first_token` (first token of any kind);
decode = `(completion_tokens - 1) / (total - t_first_token)`. Cross-checked
against the engine's own `answering: … tok/s` log line.

| Build | Ctx | KV | MTP | Prompt | Prefill | Decode | VRAM |
|---|---|---|---|---|---|---|---|
| UD-IQ4_XS | 131,072 | int8 | off | 119,928 | 7,176 | 241.3 | 22,023 |
| **UD-IQ4_XS** | **131,072** | **int8** | **on** | 119,928 | 7,176 | **250.4** | 22,036 |
| UD-IQ4_XS | 131,072 | fp16 | on | 119,927 | 5,717 | 230.7 | 22,075 |
| UD-Q4_K_XL | 131,072 | int8 | on | 119,927 | 6,597 | 209.4 | 22,099 |
| UD-IQ4_XS | 262,144 | int8 | off | 233,815 | 6,744 | 209.0 | 22,098 |
| UD-IQ4_XS | 262,144 | int8 | on | 233,815 | 6,762 | 212.2 | 22,116 |
| **UD-IQ4_XS** | **262,144** | **q4_0** | **on** | 233,815 | 6,287 | **242.3** | 22,131 |

Three results contradict the usual advice:

* **MTP buys only +3.8% at 128K and +1.5% at 256K.** The expert cache already
  hits 99.9%, so the forward pass is not the bottleneck a drafter can fix.
* **fp16 KV is *slower* than int8** (7,176 → 5,717 prefill). The larger cache
  displaces expert-cache room. Do not pick fp16 "for quality" on 24 GB.
* **`q4_0` KV at 256K is the fastest configuration measured**, +14% over int8,
  because the smaller K/V leaves more room for hot experts.

### llama.cpp b12966 — context curve

`UD-Q4_K_XL`, f16 KV, ubatch 2048, 149,248-token pool.

| Prompt filled | Prefill | Decode | Peak VRAM |
|---|---|---|---|
| 2,000 | 2,189 | 101.7 | 23,746 |
| 7,964 | 2,315 | 101.4 | 23,746 |
| 32,000 | 2,395 | 95.8 | 23,746 |
| 63,832 | 2,334 | 88.8 | 23,830 |
| 120,036 | 2,235 | 86.6 | 23,834 |

Prefill is flat: only 10 of 41 layers keep a growing KV cache.

### llama.cpp vs Strata, same quant

| Quant | Engine | Prompt | Prefill | Decode | Ratio |
|---|---|---|---|---|---|
| UD-IQ4_XS | llama.cpp + MTP | 110,056 | 7,083 | 145.0 | — |
| UD-IQ4_XS | **Strata** + MTP | 119,928 | **7,176** | **250.4** | 1.01x / **1.73x** |
| UD-Q4_K_XL | llama.cpp | 120,036 | 2,235 | 86.6 | — |
| UD-Q4_K_XL | **Strata** + MTP | 119,927 | **6,597** | **209.4** | **2.95x / 2.42x** |

On IQ4_XS prefill is **at parity** and Strata wins decode 1.7x. The large gap
appears on Q4_K_XL, where llama.cpp streams ~20 GB of experts over PCIe while
Strata holds 99.9% of them in a GPU cache.

### Real chat-API tests (not just throughput)

A long technical document with four facts planted at 5% / 30% / 62% / 93%,
answered through `/v1/chat/completions` with thinking enabled.

| Test | Prompt | Result | Prefill | Decode | Wall |
|---|---|---|---|---|---|
| Retrieve 4 facts | 110,056 | **4/4 correct** | 7,083 | 145.0 | 16.2 s |
| Report them in order | 85,717 | **4/4 in correct order** | 7,597 | 165.2 | 13.3 s |

### Vision

`--vision yes` with `mmproj-BF16.gguf` in the model folder.

| Test | Image | Prompt | First token | Result |
|---|---|---|---|---|
| Invoice number, total, shape count, region | 13.3 KB PNG | 362 tok | 1.27 s | **4/4 correct** |

Cost for text work, same 131,072 configuration:

| | Prefill | Decode | VRAM |
|---|---|---|---|
| text only | 7,176 | 250.4 | 22,036 |
| vision loaded | 6,972 | 253.4 | 22,107 |

Effectively free: ~1–3% (inside noise) and +71 MiB.

Catch: Strata's own fetch of the picture reader failed here
(`the picture reader could not be fetched: pictures are off`), so the file has
to be placed manually — `mmproj-BF16.gguf`, 902,822,144 bytes,
sha256 `db3ccef7…`.

### Codebase presets, 64K – 256K

Workload shape: one large prompt (many files), short answer — so **prefill
dominates** and llama.cpp is the natural default below 128K.

| Preset | Engine | Quant | Ctx | Filled | Prefill | Decode | VRAM |
|---|---|---|---|---|---|---|---|
| 64K | llama.cpp | IQ4_XS | 65,536 | 56,164 | **7,538** | **202.5** | 21,947 |
| 96K | llama.cpp | IQ4_XS | 98,304 | 88,231 | 7,387 | 136.6 | 22,743 |
| 128K | llama.cpp | IQ4_XS | 131,072 | 120,042 | 7,101 | 126.1 | 23,555 |
| 128K quality | llama.cpp | Q4_K_XL f16 | 131,072 | 120,042 | 1,853 | 89.1 | 22,767 |
| 192K | llama.cpp | Q4_K_XL | 196,608 | 183,611 | 1,803 | 52.5 | 22,097 |
| 256K quality | llama.cpp | Q4_K_XL | 262,144 | **248,041** | 1,754 | 61.3 | 23,167 |
| **256K speed** | **Strata** | IQ4_XS | 262,144 | 233,815 | **6,762** | **212.2** | 22,116 |

192K decode (52.5) is below the 60–80 target. That is context length, not the
cache: the MoE cache is active at 11,995 MiB / 57% resident.

---

## What was actually wrong (and how it was found)

Every one of these looked like "the model is slow" and was not. All were found
in the per-buffer breakdown of the server logs.

1. **`--load-mode auto` silently uses pageable expert memory.** mmap leaves
   experts in a `CPU_Mapped` buffer instead of pinned `CUDA_Host`. Measured
   **61.3 → 75.8 tok/s** from `--load-mode none` alone.
2. **The engram must be pinned.** `-ot per_layer_token_embd=CPU` keeps the
   ~11 GB PLE table off the GPU: prefill 5,207 → 7,083 tok/s.
3. **Automatic placement fails in both directions.** For a resident build it
   once left 2,054 MiB on the GPU and pushed 17,501 MiB to host; for a spilling
   build it packed 23,290 MiB onto the GPU and left 88 MiB free, collapsing
   prefill to 68.9 tok/s. Fix: force the layout (`-ngl` vs `--cpu-moe`).
4. **`--cpu-moe` + `--moe-cache-mib auto` allocates a zero-sized cache.**
   13,902 MiB idle, no "MoE cache size" line. With an explicit size, cache
   11,995 MiB and decode at 128K went **43.4 → 89.1 tok/s**.
5. **Ubatch is a cliff, not a dial.** For an all-resident build, ubatch 2048 at
   128K leaves ~300 MiB free and prefill falls to 2,390 tok/s; ubatch 1024
   keeps it at 7,101. For a spilling build the opposite is true.
6. **The CUDA runtime matters.** `ggml-cuda.dll` links CUDA 13, but the toolkit
   on PATH was CUDA 12.9. Without the CUDA 13 directory, llama-server **falls
   back to CPU silently** and still looks healthy.
7. **MTP is not a free win here.** `ngram-mod` stacked on MTP made it worse
   (119.0 → 101.5 tok/s). On Strata, MTP returned only +3.8%.

---

## Use it

| Need | Command |
|---|---|
| Fast chat, 128K | `.\strata-speed.ps1 -Run` |
| 256K | `.\strata-balanced.ps1 -Run` |
| Best quality | `.\strata-quality.ps1 -Run` |
| Read a codebase, 64K–256K | `.\run-codebase.ps1 -Kb 128 -Run` |
| llama.cpp daily 128K | `.\run-speed.ps1 -Run` |

All launchers are **dry-run by default**: they print the exact command and
exit. Add `-Run` to start. They refuse to start when the port is busy.

Full configuration guide: **[PROFILES.md](PROFILES.md)**
Full audit (Indonesian): **[REPORT.md](REPORT.md)**

---

## Not proven

* **Vision** — one image check (4/4), not a vision benchmark.
* **Quality beyond retrieval** — one needle test at 256K, no scored codebase
  benchmark. The quant-quality claims come from upstream KLD tables.
* **`--ple q8`** (21.8 GB engram) — untested; upstream reports ~6% lower KLD.
* **UD-IQ3_XXS** — would add ~2 GB headroom for 192K+ at a quality cost.
* **512K**, on any engine.

---

## Repo layout

```
run-*.ps1, strata-*.ps1   launchers (llama.cpp and Strata profiles)
scripts/                  benchmark clients, resource sampler, GGUF reader,
                          VRAM estimator, preset drivers
results/                  raw JSON for every run in this document
llama-server-help.txt     the actual --help of the installed build
model-meta.json           parsed GGUF metadata
```

---

## 2026-12-08 update — MTP Dec 7 and the RadixArk Basalt pack

- **Strata MTP Q8_0 (Dec 7)** vs Dec 5: decode **+6.1%** for UD-Q4_K_XL
  (227.6 -> 241.5 tok/s), **+6.6% to +13.0%** for UD-IQ4_XS at 128K (up to
  256.6 tok/s), **+13.6% at 256K** for IQ4_XS (219.1 -> 249.0 tok/s) and
  **+7.2% at 256K** for Q4_K_XL (205.1 -> 219.9 tok/s); prefill and MTP
  VRAM unchanged. The rate metric falls because the new drafter accepts longer
  chains (drafts 2-3), not because it is worse.
- **Basalt rebuilt from RadixArk NVFP4**: weights equivalent (164.3 tok/s without
  drafting on both), but its MTP drafter reaches **263.3 tok/s** vs 196.3 tok/s for
  the old pack's DFlash2 (**+34%**) at 128K, and **+7.0% at 256K**
  (200.2 -> 214.2 tok/s). The quality table is closer to BF16
  (KLD 0.0196 vs 0.0230, top-1 95.69% vs 95.19%).
- **2026-12-07 matrix** (smoke subset): overall **8% (Basalt) vs 22% (Strata)**;
  aider 20% vs 80%, gpqa 20% vs 30%, arc_agi 40% vs 40%, hle/swe both 0.
  Aider is the only large gap and n=5, so it is a signal, not proof.

Details, tables and caveats: [MTP-AND-BASALT-2026-12-08.md](MTP-AND-BASALT-2026-12-08.md).
Raw data: `results/mtp-ab-*`, `results/basalt-ab-*`, `results/aider-*`,
`results/benchmark-matrix-2026-12-07.csv`.
