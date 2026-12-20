# DSpine2 for Qwen4-35B-A3B — upstream SGLang path (not measured on this RTX 4090)

> [!IMPORTANT]
> **Status: not benchmarked in this repository.** DSpine2 has **no support** in
> the three audited engines (`llama.cpp` b12966/b13029/b13400, `Strata`
> q4-lite 0.1.74 / Terminal 0.2.27 and main engine 0.1.83 / Terminal 0.2.33,
> `Basalt-RTX40` v0.3.3/v0.3.12) and its official target does not fit a
> 24 GB RTX 4090 as a validated SGLang deployment. Everything in this page is
> either (a) verified upstream documentation/config or (b) a read-only local
> probe result.

## 1. Upstream artifact

| Item | Value |
|---|---|
| Draft checkpoint | [`tencent/Qwen4-35B-A3B-DSpine2-b8`](https://huggingface.co/tencent/Qwen4-35B-A3B-DSpine2-b8) |
| Revision checked | `52c91fbb36fb9e9e6de6300869b931fd9b18c97e` (2026-12-18) |
| License | Apache-2.0 |
| Format / size | `model.safetensors`, **1,217,486,672 bytes (~1.13 GiB)**, 244 tensors, 608,683,518 params, BF16 |
| Architecture | `Qwen4DSpine2DraftModel` (`model_type: qwen3` in `config.json`); 5 layers, hidden 2048, intermediate 6144, 16 heads / 2 KV heads, head dim 256, vocab 248,320 |
| Block | **block 8** (`block_size 8`): 1 anchor + **7 proposals**; mask token id 248077 |
| Target hooks | target layers `[19, 23, 27, 31, 35]`; QSA target layers `[23, 27, 31, 35, 39]`; rope theta 10,000,000; max position 1,048,576 |
| Training target | `base_model_name_or_path: Qwen/Qwen4-35B-A3B-FP8`, `use_fp8_weights: true`; trained on 128K-token sequences |
| Draft components | CLSM (shares target QSA KV cache + GDN states via learned gate), SDCB (fixed shortlist + dynamic vocabulary clusters), Causal Tail Corrector |

The model card describes DSpine2 as a **0.6B** drafter. The official code is
[`Tencent/DSpine`](https://github.com/Tencent/DSpine) (Apache-2.0), with the
Qwen4 implementation under `sglang_dspine/qwen4/` (config, kernels,
`tail_and_commit.py`, `worker.py`).

## 2. Upstream results (mean accepted length, not tok/s)

From the DSpine2 model card, evaluated on 3,000 prompts at `temperature=0.6`,
`top_p=0.95`, `top_k=20`, max context 128K, with `Qwen/Qwen4-35B-A3B` as target.
The metric is **Mean Accepted Length** per verification step, **including the
target's bonus token** — not decode tok/s, and not measured in this repo.

| Draft | Block | Overall | 64K–128K |
|---|---:|---:|---:|
| Native MTP | 4 | 2.50 | — |
| DFlash2 (RadixArk) | 8 | 3.07 | — |
| DFlash2 (incoai) | 8 | 3.14 | — |
| DFlash2 (dymoo) | 16 | 3.22 | — |
| DMTP (Piggy12) | 8 | 3.55 | — |
| **DSpine2 (b8)** | **8** | **4.02** | **5.12** |

DSpine2 per task: Code Gen 4.11, Code Editing 4.82, Tool Calling 4.73,
Math 4.19, Knowledge QA 3.56, Long-Doc QA 3.96, JSON & SQL 4.02,
Chat & Writing 3.37.

The model card notes the full evaluation suite and reproduction scripts will
be released; no Qwen4 DSpine2 tok/s figure is published there.

## 3. Engine compatibility on this repository

| Engine | Version checked | DSpine2 support | Evidence |
|---|---|---|---|
| `llama.cpp` | build `b12966` (audited help); local `b13029`; newer `b13400` | **No** | `llama-server-help.txt` `--spec-type` list has no `draft-dspine`; upstream PR [#31941](https://github.com/ggml-org/llama.cpp/pull/31941) (`draft-dspine`, DSpine v1 for Qwen3-8B/Qwen3.8-27B) is open/unmerged and does not cover the Qwen4 `Qwen4DSpine2DraftModel` architecture. |
| `Strata` | local `q4-lite 0.1.83` / Terminal `0.2.33` (audited `0.1.74` / `0.2.27`) | **No** | Local CLI/serve sources expose drafting modes `auto`, `mtp`, `dflash2`, `off`; zero `dspine` mentions. |
| `Basalt-RTX40` | audited `v0.3.3`; local `v0.3.12` | **No** | Local `docs/models/qwen4-35b-a3b.md` lists `--drafter` values `mtp`/`dflash2` and `--spec`; zero `dspine` mentions. `.basalt` packs cannot load the DSpine2 `model.safetensors`. |
| **SGLang 1.0.0 + `sglang_dspine`** | not installed here | **Official path** | `Qwen4DSpine2Worker` in `sglang_dspine/qwen4/worker.py`; requires Python 3.11+, CUDA. |

### Upstream launch reference

The Tencent/DSpine README gives the Qwen4 command using
`--speculative-algorithm DSPINE` and target `/path/to/Qwen4-35B-A3B-FP8`; the
Hugging Face model card quickstart uses `--speculative-algorithm DSPINE2`,
`--model-path Qwen/Qwen4-35B-A3B` and `--port 30000`. That naming difference
must be verified against the plugin source before any launcher is added; this
repo deliberately ships **no DSpine launcher**.

## 4. RTX 4090 24 GB feasibility

- **Target size (SGLang cookbook):** Qwen4-35B-A3B weights including PLE are
  approximately **106 GiB BF16 / 56 GiB FP8 / 44 GiB NVFP4**.
- **SGLang's smallest validated NVIDIA recipe (RTX 5090 32 GB):** BF16 and FP8
  are disabled because they do not fit 32 GB; NVFP4 runs with PLE offloaded to
  host RAM (~25 GiB host RAM) and peaks at **~27.9–29.6 GiB VRAM**.
- **RTX 4090 24 GB:** above both the 32 GB NVFP4 peak and the 56 GiB FP8
  official target; SGLang has no validated 24 GB DSpine2 recipe. The 16 GB
  paged-experts recipe keeps only 32/256 experts on GPU, was measured on an
  RTX PRO 6000 96 GB (the cookbook explicitly notes it does not validate a
  physical 16 GB GPU), and is not a 24 GB profile.
- **Draft overhead:** the draft checkpoint is 1.13 GiB on disk; the plugin
  worker reserves ~1.45 GB for packed draft weights + FP8 LM head + static
  workspace (`preloaded_weights_bytes`). FP8 draft weights are enabled on CUDA
  compute capability ≥ 9.0 or 8.9, so an RTX 4090 (cc 8.9) passes that gate,
  but the target memory blocker remains.
- **Training mismatch caveat:** the checkpoint config targets **FP8** weights.
  The plugin worker can read NVFP4 QSA KV pools, but running the FP8-trained
  drafter beside an NVFP4 target on 24 GB is unvalidated upstream.

## 5. What this repository now includes

- [`scripts/probe-dspine.ps1`](../../scripts/probe-dspine.ps1) — read-only
  capability probe (no installs, downloads, server starts or benchmark):
  llama.cpp `--spec-type`, Strata drafting modes, Basalt docs, Python
  `sglang`/`sglang_dspine`/`torch`, GPU capability/free VRAM, HF cache draft
  config/weights; writes JSON evidence.
- [`scripts/bench-dspine.py`](../../scripts/bench-dspine.py) — benchmark client
  for SGLang's native `/generate` endpoint (also `--endpoint chat` for the
  OpenAI-compatible endpoint). It streams one request and records prefill/decode
  tok/s plus `spec_accept_length` from `meta_info` (the field the model card
  says includes the target bonus token). Mock-tested only; not yet run against
  SGLang.
- Raw probe snapshot:
  [`results/qwen4-2026-12/dspine-probe-2026-12-20.json`](../../results/qwen4-2026-12/dspine-probe-2026-12-20.json).

### Probe result on this machine (2026-12-20)

| Check | Result |
|---|---|
| GPU | NVIDIA GeForce RTX 4090, 24,564 MiB total, 6,254 MiB free at probe time (another server was running), cc 8.9, driver 616.92 |
| `llama.cpp` DSpine | `false` (help checked from the audited b12966 help file) |
| `Strata` DSpine | `false` (modes `auto, mtp, dflash2, off`; 0 mentions) |
| `Basalt-RTX40` DSpine | `false` (0 mentions in local v0.3.12 Qwen4 docs) |
| SGLang / plugin / torch | `false` / `false` / `false` (checked Python 3.11.11) |
| DSpine2-b8 checkpoint in local HF cache | `false` (no snapshots/weights/config) |
| Local Qwen4 caches | `models--unsloth--Qwen4-35B-A3B-GGUF` (snapshot `85a51187…`, GGUF only); `models--RadixArk--Qwen4-35B-A3B-NVFP4` (empty ref, no snapshots) |
| `ready_for_benchmark` | `false` |

Note: the raw JSON was generated in the earlier working copy before the
repository cleanup, so its `help_source` string reads
`meta/llama-server-help.txt (audited b12966)`. This repo keeps the same
evidence file at the repository root (`llama-server-help.txt`); the probe
script now resolves the root path. The raw JSON itself is preserved verbatim.

### Running the benchmark client later

If SGLang 1.0.0 + `sglang_dspine` and a target/draft are later available on a
suitable GPU, the client can be run without changing the other benchmark
clients:

```powershell
python .\scripts\bench-dspine.py --url http://127.0.0.1:30000 `
  --target-chars 615000 --max-tokens 368 --nonce <NONCE> `
  --label dspine-128k --out results\qwen4-2026-12\dspine-128k.json
```

On this 24 GB machine the recommended status remains **blocked / not
recommended for daily use**; see [comparisons.md](../comparisons.md) for the
compatibility summary and backlog row 12, and
[comparison-matrix.md](comparison-matrix.md).
