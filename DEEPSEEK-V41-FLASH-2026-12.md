# DeepSeek-V4.1-Flash-1214 on 128 GB RAM + RTX 4090 24 GB — feasibility, quant choice, and measured speed (2026-12-19)

**Verdict:** `UD-IQ3_XXS` (394.7 GB download) is the highest-quality
DeepSeek-V4.1-Flash-1214 quant whose documented memory footprint fits this PC,
and it **loads and answers correctly** on llama.cpp b13400. On this machine it
is **extremely slow**: decode **1.32–1.44 tok/s** (mean 1.39, 3 runs) and
prefill **9.6–16.8 tok/s** (419 and 1,488-token prompts), because 209 GiB of
host experts must stream from RAM/NVMe while only 8.1 GiB of VRAM cache and
61.0 GiB of pinned RAM experts are fast. A short thinking-on probe drove RAM to
127.7 GiB used (0.0 GiB available). It is a **correctness/feasibility demo, not
an interactive daily driver** on this hardware. Keep Swift-Qwen4-35B-A3B + MTP
for daily OpenCode work.

Machine state at measurement: **4×32 GB DDR5-4000** (not the 5200 audit
baseline), **display on the RTX 4090** 1920×1080@60 (Intel UHD 770 idle), idle
desktop VRAM **1.6–1.9 GiB**; i9-13900K 24C/32T, 127.7 GiB visible RAM,
Windows 11 build 26200, driver 616.92.

## Model and quant choice

Source: <https://unsloth.ai/docs/models/deepseek-v4.1-flash> and
`unsloth/DeepSeek-V4.1-Flash-1214-GGUF` at HF revision
`d84dcdef7b153330554f89c54070152486b12b8f` (last modified 2026-12-15).
Architecture `deepseek41`: 40 blocks, 384 experts, 6 used per token, 1M
training context, 196.6B-value Engram table (`per_layer_token_embd.weight`,
153,813 MiB for UD-IQ3_XXS's Q6_K table), 552B backbone + 196B Engram
("748B-A16B" in the GGUF metadata).

| Quant | Download | Engram / other weights | Docs RAM+VRAM estimate | Upstream top-1 / KLD | Decision |
|---|---:|---|---:|---|---|
| `UD-IQ1_S` | 233.0 GB | IQ4_NL 110.6 GB / 122.4 GB | ~64 GB | 88.51% / 0.1609 | Rejected: large quality drop; not tested |
| `UD-IQ1_M` | 250.4 GB | IQ4_NL 110.6 GB / 139.8 GB | ~64 GB | 91.03% / 0.1033 | Rejected: lower quality; not tested |
| `UD-IQ2_XXS` | 300.5 GB | Q5_K 135.2 GB / 165.3 GB | ~92 GB | 92.93% / 0.0635 | Not selected: lower quality than IQ3_XXS at same stated RAM tier; not tested |
| `UD-Q2_K_XL` | 334.8 GB | Q5_K 135.2 GB / 199.6 GB | ~92 GB | 94.52% / 0.0369 | Not selected: lower quality; not tested |
| **`UD-IQ3_XXS`** | **394.7 GB (7 shards)** | **Q6_K 161.3 GB / 233.5 GB** | **~92 GB** | **95.98% / 0.0200** | **Selected and tested** — best quality within 128 GB RAM + 24 GB VRAM and D: free space (498.2 GiB) |
| `UD-IQ3_S` | 423.6 GB | Q6_K 161.3 GB / 262.3 GB | ~128 GB | 97.02% / 0.0102 | Rejected: ~128 GB estimated, at the absolute RAM limit on Windows (127.7 GiB visible); untested |
| `UD-Q3_K_XL` | 491.2 GB | Q8_0 208.9 GB / 282.3 GB | ~128 GB | 97.60% / 0.0066 | Rejected: does not fit D: free space; untested |
| `UD-Q4_K_XL` / Q8 / BF16 | 506.9–698.8 GB | various | ~128–256 GB | higher | Rejected: disk/RAM; untested |

The upstream top-1/KLD columns are Unsloth's published figures and were **not**
re-verified here. Upstream requirement numbers are planning estimates and say
nothing about speed; the measurement below shows why that matters.

Download: `hf download unsloth/DeepSeek-V4.1-Flash-1214-GGUF --include "UD-IQ3_XXS/*" --local-dir D:\llm-models\DeepSeek-V4.1-Flash-1214-GGUF`,
14:55:05–15:53:46 (**58 min 41 s**, ≈112 MB/s average), **367.63 GiB / 394.7 GB**
on disk. D: free went from 498.2 GiB to **130.6 GiB**. Files are kept outside
the repo at `D:\llm-models\DeepSeek-V4.1-Flash-1214-GGUF\UD-IQ3_XXS\` (7 shards,
first shard `DeepSeek-V4.1-Flash-1214-UD-IQ3_XXS-00001-of-00007.gguf`).
`.cache\huggingface` inside the model directory holds only tiny metadata/lock
files now (no `.incomplete` leftovers).

## Runtime and launch configuration

- Engine: **llama.cpp b13400**, `llama-server.exe` at
  `C:\Users\MSI\qwen4-a3b-bench\llama-b13400\llama-server.exe`,
  `version: 1.2.0-dev (build 13400, commit e14727229)`, built with Clang 22.1.8
  for Windows x86_64. CUDA 13 runtime DLLs (`cudart64_13.dll`,
  `cublas64_13.dll`, etc.) from
  `C:\Users\MSI\.unsloth\studio\unsloth_studio\Lib\site-packages\torch\lib`
  must be on `PATH`; without them the run fails with `MoE cache requires a GPU
  backend` (observed).
- Server launcher: `scripts/deepseek/start_deepseek_v41.ps1`.
- One server at a time: the leftover Swift server on `:18099` (idle, no
  requests for 243 s) was stopped; idle VRAM baseline before DeepSeek load was
  **1,882 MiB** used / 22,257 MiB free.

Exact command (also in `logs/deepseek/deepseek-v41-iq3xxs-32k-launch.json`):

```text
llama-server.exe
  --model D:\llm-models\DeepSeek-V4.1-Flash-1214-GGUF\UD-IQ3_XXS\DeepSeek-V4.1-Flash-1214-UD-IQ3_XXS-00001-of-00007.gguf
  --alias deepseek-v4.1-flash-1214 --host 127.0.0.1 --port 18097
  --ctx-size 32768 --parallel 1 --threads 16 --threads-batch 16
  --batch-size 2048 --ubatch-size 512
  --load-mode auto --lazy-mode on
  --override-tensor per_layer_token_embd.weight=CPU
  -cmoe --moe-cache-mib 8192 --moe-cache-cpu-share 0
  --jinja --reasoning-format deepseek --cache-ram 0
  --temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0 --seed 42
  --metrics -lv 4
```

Why these flags:

- `--load-mode auto` (not explicit `mmap`): b13400 still logs
  `(load_mode = mmap)`, but on CUDA/Windows `auto` lets the MoE cache pins up
  to `RAM/2 − 4 GiB` of hot host experts in place (measured 60,952.5 MiB); it
  improved decode by 64% over explicit `--load-mode mmap` in the probe below.
- `--lazy-mode on` + `-ot per_layer_token_embd.weight=CPU` keeps the 153,813
  MiB Engram table on the NVMe shard, read per token; without lazy/mmap the
  table cannot fit.
- `-cmoe --moe-cache-mib 8192`: experts stay in host memory (mmap) and an
  8,149 MiB LRU expert cache lives in VRAM. Upstream `--moe-cache-mib auto` is
  rejected by b13400; pass an explicit value.
- `--cache-ram 0` and `cache_prompt: false` in every request: avoids the known
  upstream llama.cpp Engram/prefix-cache reuse corruption class
  (ggml-org/llama.cpp#30944); b13400 is likely fixed, but disabling costs
  nothing because the protocol measures cold requests.
- `--parallel 1`: single slot, single-user benchmark; matches the single active
  request protocol.
- `--reasoning-format deepseek` puts thoughts in `reasoning_content`;
  `chat_template_kwargs` selects thinking (`{"reasoning_effort": 75}`) or
  disables it (`{"enable_thinking": false}`).
- No speculative decoding: the repository's `dspark-DeepSeek-V4.1-Flash-1214-Q8_0.gguf`
  drafter (7.43 GB) was not downloaded or tested; all numbers are plain decode.
- Startup: ~16 s to HTTP ready (`listening on http://127.0.0.1:18097` at
  16.20 s with `-lv 4`).

## Method

Same repository audit rules as the Qwen reports: one server at a time, explicit
sampling, `cache_prompt:false`, timings from llama.cpp's server
`timings` object cross-checked against client wall clock, `nvidia-smi` VRAM and
psutil RAM sampled at 1 s, raw JSON/CSV kept, FAIL rows would be recorded
verbatim (none occurred), 5% considered noise.

Protocol deviations forced by the measured speed and RAM ceiling:

- Decode cell: **3 runs × 128 output tokens** (not the 368-token protocol cell),
  thinking off, temperature 1.0, top_p 1.0, top_k 0, min_p 0.0, seed 42, unique
  nonce in the prompt. Each 128-token run takes ~2 minutes, so 368 tokens × 3
  would have added ~14 min without changing the conclusion.
- Prefill/needle cells: 419 actual prompt tokens (target ~512) and 1,488 actual
  tokens (target ~2,048); no 8K/32K prefill was run. At the measured 16.8 tok/s,
  a 32K prefill would take ~32 min by itself. Needle answer `48217` was checked.
- Six-problem reasoning: thinking-off arm only (1 run, temp 0.7, top_p 0.9,
  seed 42). Thinking-on six-problem was skipped because a single thinking
  request had already reached 0.0 GiB available RAM and ~1.4 tok/s decode;
  instead a short thinking-on arithmetic probe (`17 × 23`) verified the
  thinking path.
- One sample per short cell; decode has n=3.
- Sampling: temperature 1.0 / top_p 1.0 / top_k 0 / min_p 0.0 (DeepSeek's
  recommended settings) for smoke/identity/decode/prefill; reasoning cells used
  0.7 / 0.9 / seed 42 for consistency with the earlier six-problem runs.

## Results (final config, 2026-12-19 16:29–16:43)

Raw: `results/deepseek-2026-12/deepseek-v41-iq3xxs-b13400-20261219-162917.json`
(+ `.csv`, `-samples.csv`). VRAM figures are total board `memory.used`,
including the ~1.5–1.9 GiB desktop. RAM is `total − available` from psutil.

| Cell | Prompt / completion tokens | TTFT (prefill speed) | Decode tok/s | Wall | Result | Peak VRAM | Peak RAM used |
|---|---:|---|---:|---:|---|---:|---:|
| `smoke` (thinking off) | 15 / 8 | 10.11 s (1.48 tok/s) | 1.668 | 14.31 s | **OK** — exact `DEEPSEEK_V41_OK` | 23,147 MiB | 105.0 GiB |
| `identity` (thinking off) | 19 / 17 | 10.72 s (1.77 tok/s) | 1.447 | 21.78 s | `I am DeepSeek, developed by DeepSeek (深度求索).` | 23,161 MiB | 109.1 GiB |
| `decode` run 1 | 48 / 128 | 27.78 s (1.73 tok/s) | **1.323** | 123.73 s | OK, `finish=length` | 23,163 MiB | 109.7 GiB |
| `decode` run 2 | 47 / 128 | 27.07 s (1.74 tok/s) | **1.417** | 116.68 s | OK, `finish=length` | 23,163 MiB | 109.7 GiB |
| `decode` run 3 | 48 / 128 | 27.45 s (1.75 tok/s) | **1.443** | 115.47 s | OK, `finish=length` | 23,163 MiB | 109.7 GiB |
| `prefill` target ~512 | 419 / 3 | 43.58 s (**9.614 tok/s**) | 0.842 | 45.96 s | Needle `48217` ✓ | 23,163 MiB | 109.2 GiB |
| `prefill` target ~2048 | 1,488 / 3 | 88.36 s (**16.842 tok/s**) | 1.044 | 90.28 s | Needle `48217` ✓ | 23,167 MiB | 110.3 GiB |
| `reasoning` six-problem, thinking off | 239 / 37 | 44.81 s (5.33 tok/s) | 1.365 | 71.18 s | **3/6** (D, E, F) | 23,167 MiB | 111.6 GiB |
| `thinking` 17×23, effort 75 | 48 / 21 | 62.24 s (0.77 tok/s) | 1.398 | 76.54 s | **391 ✓** (59 reasoning chars) | 23,167 MiB | **127.7 GiB (0.0 avail)** |
| `json` strict array, thinking off | 72 / 82 | 32.46 s (2.22 tok/s) | 1.320 | 93.84 s | **Valid** 3-object array, exact keys/types, no fences, `finish=stop` | 23,093 MiB | 109.8 GiB |
| `code` `is_prime`, thinking off | 41 / 78 | 24.90 s (1.65 tok/s) | 1.362 | 81.45 s | **6/6 test cases**, `finish=stop`, no fences, 237 chars | 23,093 MiB | 110.2 GiB |

### Decode summary

- Runs: 1.323, 1.417, 1.443 tok/s → **mean 1.394 tok/s**, range 1.323–1.443,
  SD (sample) ≈ 0.064. Server `timings.predicted_per_second` matches the
  client-wall numbers within rounding.
- Each decode run also shows the small-prompt prefill cost: 47–48 tokens took
  27.1–27.8 s (1.73–1.75 tok/s) because a tiny prompt cannot amortise loading
  the experts it touches.
- Chunks/token streaming was continuous; no stalls timeouts, no FAIL rows.

### Quality observations

- **Six-problem, thinking off:** answers
  `{"A": 400, "B": 5, "C": 779, "D": 385, "E": 115, "F": 89}` against expected
  `{A:401, B:4, C:269, D:385, E:115, F:89}` → **3/6**. (Qwen's thinking-off
  README baseline was 4/6; not a controlled comparison.)
- **Thinking on:** a short 17×23 request at effort 75 returned the right final
  answer with only 59 reasoning characters. This proves thinking mode works,
  but does not establish how this quant performs on hard reasoning; the
  thinking-on six-problem cell was not run.
- **Instructions/format:** both strict JSON and code-following cells passed
  cleanly with thinking off.
- **Needle retrieval:** correct at the two tested sizes (419 and 1,488 tokens).

### Memory, VRAM, RAM, and power observations

| State | GPU used / free | RAM used / available | llama WS |
|---|---|---|---|
| Desktop idle before DeepSeek (after Swift stopped) | 1,882 / 22,257 MiB | 50.8 / 76.9 GiB | — |
| Loaded idle before suite | 23,101 / 1,038 MiB | 100.9 / 26.8 GiB | 69.8 GiB |
| Suite peaks | **23,167** / **972** MiB | **127.7** / **0.0** GiB | **82.8 GiB** |
| Idle after suite | 23,093 / 1,046 MiB | 110.2 / 17.5 GiB | 33.8 GiB (Windows trimmed WS) |

- During the thinking probe, RAM reached 127.7 GiB used (0.0 GiB available)
  and the next cells still completed; Windows trimmed llama-server's working
  set from 82.8 GiB to 33.8 GiB afterwards. This is a real near-OOM edge; do
  not run other memory-heavy apps alongside.
- GPU power peaked at **119.3 W**, temperature 46 °C, average utilisation
  **12–37%** per cell (brief 99–100% bursts), so the bottleneck is expert
  storage/transfer, not GPU compute.
- KV cache is small (DeepSeek V4.1 compressed KV): CUDA0 KV buffers total
  **130 MiB** total across the three cache types at 32K context, so context
  memory is not the constraint at 32K; expert weights are.

## Tuning probes and why `auto` + 8 GiB cache + ub 512 won

All probes are single-sample and use different prompt lengths; treat them as
direction indicators, not final A/B numbers. Raw JSONs are in
`results/deepseek-2026-12/`.

| Probe file | Load mode | MoE cache | ubatch | Decode | Prefill 419 tokens | Notes |
|---|---|---|---:|---|---|---|
| `deepseek-v41-probe-20261219-161652.json` | explicit `mmap` | 8,192 MiB | 512 | 0.810 tok/s (64 tok) | — | no RAM pinning; RAM used 53.3 GiB; `--load-mode mmap` disables Windows pinning |
| `deepseek-v41-probe-auto-20261219-162148.json` | `auto` | 8,192 MiB | 512 | 1.325 tok/s (64 tok) | — | pins 60,952.5 MiB experts; RAM used 100.5 GiB |
| `deepseek-v41-probe-pre512-20261219-162421.json` | `auto` | 8,192 MiB | 512 | — | 9.544 tok/s | needle OK |
| `deepseek-v41-probe-ub1024-20261219-162551.json` | `auto` | 6,144 MiB | 1024 | 1.068 tok/s (32 tok) | 9.664 tok/s | VRAM 19,137 MiB used / 5,002 free; lower cache hurt decode; 419-token prompt fits one ubatch either way |
| **final suite** `deepseek-v41-iq3xxs-b13400-20261219-162917.json` | `auto` | 8,192 MiB | 512 | **1.323–1.443 (128 tok ×3)** | **9.614 tok/s** | selected config |

Other choices left untested: larger `--moe-cache-mib` (the ub 1024 probe showed
~5 GiB VRAM headroom was available, so a 10–12 GiB cache might be possible with
the right fit/ubatch combination); `--moe-cache-cpu-share` (documented as not
used with mmap'd experts); DSpark/MTP drafter (7.4 GB extra download);
quantised KV; contexts above 32K. These are candidates if someone wants to
push this further, not validated recommendations.

## Engine log evidence

From `logs/deepseek/deepseek-v41-iq3xxs-32k-server.err` (gitignored; final
config run):

```text
load_tensors: loading model tensors, this can take a while... (load_mode = mmap)
add: tensor per_layer_token_embd.weight (size = 153813 MiB) lazy read enabled
load_tensors:        CUDA0 model buffer size =  8053.24 MiB
llama_kv_cache:      CUDA0 KV buffer size =    30.00 MiB
llama_kv_cache:      CUDA0 KV buffer size =    60.00 MiB
llama_kv_cache:      CUDA0 KV buffer size =    40.00 MiB
impl:      CUDA0 MoE cache size =  8148.96 MiB for 213907.50 MiB of host experts, 0% of the misses on the CPU
pin: pinning 61285.95 MiB of mmap'd weights in place...
pin: pinned 60952.50 of 213907.50 MiB of mmap'd weights, uploads from the others are slower
impl: 149.37 GiB of unpinned mmap'd host experts, 7.48 GiB of memory available, direct I/O on
moe_cache_reader: reading the uploaded experts with direct I/O, 8 threads, 32 pinned slots of 2 MiB per device
borrow_create: CUDA0: moved 7 layers (mxfp4) to the compute buffer, 290 slots, for ubatches of up to 31 tokens
sched_reserve:      CUDA0 compute buffer size =  4725.76 MiB
sched_reserve: graph (pp bs=512, tg bs=1): nodes = 4950 / 5085, splits = 122 / 42, input objects = 5 / 6, input tensors = 20 / 20
srv    load_model: initializing, n_slots = 1, n_ctx_slot = 32768, kv_unified = 'false'
srv  server_on_li: listening on http://127.0.0.1:18097
slot print_timing: id  0 | task 0 | prompt eval time =   10108.92 ms /    15 tokens (  673.93 ms per token,     1.48 tokens per second)
slot print_timing: id  0 | task 0 |        eval time =    4195.88 ms /     8 tokens (  599.41 ms per token,     1.67 tokens per second)
slot print_timing: id  0 | task 31 | prompt eval time =   27772.22 ms /    48 tokens (  578.59 ms per token,     1.73 tokens per second)
slot print_timing: id  0 | task 31 |        eval time =   95958.37 ms /   128 tokens (  755.58 ms per token,     1.32 tokens per second)
```

The log shows the whole trade-off in one screen: only 8,053 MiB of
non-Engram weights plus 150 MiB KV fit in VRAM alongside the 8,149 MiB cache;
61.0 of 213.9 GiB of host experts are pinned in RAM; the remaining 149.4 GiB
use direct I/O from all 7 shards; `borrow_create` keeps 7 layers' experts in
the compute buffer for tiny ubatches (≤31 tokens), which is why one-token
decode still reads heavily from the unpinned pool.

## Practical conclusion

1. **It works, correctly.** DeepSeek-V4.1-Flash-1214 UD-IQ3_XXS loads with
   Engram lazy on SSD, produces valid answers, follows JSON/code instructions,
   passes the needle test, and supports thinking mode on this PC.
2. **It is not usable for interactive work here.** 1.39 tok/s decode means a
   128-token reply takes ~2 minutes; prefill 9.6–16.8 tok/s means a 32K prompt
   would take tens of minutes; RAM hits 0.0 GiB available on a thinking
   request. The 24 GB GPU is mostly idle waiting on expert data
   (avg util 12–37%, peak power 119 W).
3. **Quant choice for this PC:** `UD-IQ3_XXS` is the best-quality quant that
   *runs* within 128 GB RAM + 24 GB VRAM (fits disk with 130.6 GiB to spare
   after download), verified end to end. If "best" means usable speed rather
   than maximum quality, the smaller 1-bit/2-bit quants (`UD-IQ1_S`,
   `UD-IQ1_M`, `UD-IQ2_XXS`) would put more experts in pinned RAM/VRAM and
   cut direct-I/O traffic, but they were **not measured**, their upstream
   top-1/KLD is lower (88.51–92.93% vs 95.98%), and testing one requires
   deleting the 367.63 GiB IQ3_XXS set first because D: now has only 130.6 GiB
   free. No tested alternative beats it on quality; no measured data supports
   calling any DeepSeek-V4.1 quant fast on this machine.
4. **Daily driver:** keep Swift-Qwen4-35B-A3B IQ3_S + MTP on Strata (roughly
   300 tok/s class decode) and leave OpenCode's default remote model as is.
   DeepSeek-V4.1-Flash is worth using locally only for offline quality
   experiments or if you later add RAM (256 GB would reduce direct-I/O
   traffic substantially).
5. **State left on the machine:** DeepSeek server was stopped after the suite
   (`scripts/deepseek/stop_deepseek_v41.ps1`), the Swift 262K server for
   OpenCode was restarted on `:18099`, and VRAM returned to the Swift profile
   (~19 GiB). The model files remain at
   `D:\llm-models\DeepSeek-V4.1-Flash-1214-GGUF\UD-IQ3_XXS\`.

## Limitations

- Single machine, single server, no direct comparison to base Qwen4 in the
  same test; cross-model numbers are different classes/configs.
- Decode cell is 128 tokens × 3, not the 368-token protocol cell; prefill
  cells are 419 and 1,488 tokens, not 8K/32K; 32K context was configured but
  no long prefill was actually run.
- Six-problem was thinking-off only; thinking on was probed only with a short
  arithmetic question. Upstream quality numbers were not re-verified.
- Probe tuning cells are single-sample with differing token counts and are
  indicative only; the 5% noise rule was not applied to them.
- The machine was at DDR5-4000 with the RTX 4090 driving the display, not the
  audit's DDR5-5200 + iGPU baseline.
- `UD-IQ3_XXS` is the only quant downloaded/tested; no 1-bit/2-bit measurement.
- DSpark spec decoding, longer contexts, concurrency, and quantised KV were
  not tested.
- Windows working set/RAM can be trimmed under pressure; RAM peak 127.7 GiB
  used / 0.0 GiB available is a single sample showing the machine at its
  limit, not a controlled OOM test.

## Artifacts and reproduction

Model (outside repo): `D:\llm-models\DeepSeek-V4.1-Flash-1214-GGUF\UD-IQ3_XXS\*.gguf`
(7 shards, 367.63 GiB).

Scripts (tracked):

- `scripts/deepseek/start_deepseek_v41.ps1` — dry-run by default; add `-Run`.
  Prepends the CUDA 13 torch DLL directory, refuses a busy port, waits for
  `model loaded` + `listening on` + `/health` + VRAM ≥ 5,000 MiB, writes
  `logs/deepseek/<Label>.pid`, `-launch.json`, `-server.log`,
  `-server.err`. Defaults now `-LoadMode auto -MoeCacheMiB 8192
  -UbatchSize 512 -Context 32768 -Parallel` is hard-coded to 1.
- `scripts/deepseek/stop_deepseek_v41.ps1 -Label <label> -Port 18097` — verifies
  the PID is `llama-server.exe` running the DeepSeek model before stopping;
  waits for port clear + VRAM idle.
- `scripts/deepseek/bench_deepseek_v41.py` — SSE benchmark client with
  per-cell sampler, needle builder, six-problem scorer, JSON schema and code
  execution checks; writes JSON/CSV/samples incrementally.

Raw results (tracked):

- `results/deepseek-2026-12/deepseek-v41-iq3xxs-b13400-20261219-162917.json`
  (+ `.csv`, `-samples.csv`) — final suite.
- `results/deepseek-2026-12/deepseek-v41-probe-*.json` (+ CSVs) — tuning probes
  listed above.
- Logs (gitignored): `logs/deepseek/download-iq3_xxs.log`,
  `logs/deepseek/deepseek-v41-iq3xxs-32k-launch.json`,
  `logs/deepseek/deepseek-v41-iq3xxs-32k-server.err`,
  `logs/deepseek/deepseek-v41-iq3xxs-probe*.err`.

Reproduce:

```powershell
cd D:\Github\qwen4-35b-a3b-rtx4090-audit
# stop whatever holds the GPU (e.g. Swift server) first; one server at a time
.\scripts\deepseek\start_deepseek_v41.ps1 -Label deepseek-v41-iq3xxs-32k `
  -Port 18097 -Context 32768 -MoeCacheMiB 8192 -Threads 16 -LoadMode auto -Run
$srvPid = [int](Get-Content logs\deepseek\deepseek-v41-iq3xxs-32k.pid -Raw).Trim()
python .\scripts\deepseek\bench_deepseek_v41.py --url http://127.0.0.1:18097 `
  --model deepseek-v4.1-flash-1214 `
  --config logs\deepseek\deepseek-v41-iq3xxs-32k-launch.json `
  --server-log logs\deepseek\deepseek-v41-iq3xxs-32k-server.err `
  --llama-pid $srvPid --tests smoke,identity,decode,prefill,reasoning,thinking,json,code `
  --decode-reps 3 --decode-max-tokens 128 --prefill-targets 512 2048 `
  --reasoning-arms off --thinking-max-tokens 512 `
  --out results\deepseek-2026-12\deepseek-v41-iq3xxs-b13400-<timestamp>.json
.\scripts\deepseek\stop_deepseek_v41.ps1 -Label deepseek-v41-iq3xxs-32k -Port 18097
```
