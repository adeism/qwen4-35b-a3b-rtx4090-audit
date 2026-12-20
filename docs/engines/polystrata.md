# PolyStrata (`strata-poly`) — Qwen4-35B-A3B Phase 0–1, 2026-12-20

**Status:** **Phase 0 smoke PASSED; Phase 1 core throughput matrix COMPLETE**
(22 arms × 3 runs = 66 runs, 0 failures: 13 arms for `UD-IQ4_XS`/`UD-Q4_K_XL`
plus 9 arms for `GSQ-RCO-Q4_K_S`). **Phase 2 quality/lossless checks and
Phase 3 experimental switches were NOT run.** PolyStrata is **not promoted**
to a recommended engine: its measured prefill and decode on the primary
128K/256K cells are below the current Strata 0.1.83 rows (T3–T5, including
T5's GSQ-RCO-Q4_K_S) and the legacy matrix, and no unique throughput benefit
was reproduced here. Upstream PolyStrata numbers are claims, not data from
this repo.

## 1. Provenance and setup

| Item | Value |
|---|---|
| Upstream | `simplexai-labs/PolyStrata` (MIT), release **`v0.2.20-poly.16`** (published `2026-12-17T15:43:51Z`) |
| Source archive | `PolyStrata-v0.2.20-poly.16-src.zip` from the GitHub tag (`v0.2.20-poly.16` -> commit `bb3381bda362cfac82dd15ae5ff791f95672f9ce`), 65,052,299 bytes, SHA-256 `4eaa3a224f472fc6ecd076299e1290011bbdb9b6c7f3c10b568e54f8eb7c478e` |
| Windows CUDA 13 engine asset | `strata-poly-windows-x64-5b8b827ef8390f97.zip`, **121,854,879 bytes**, SHA-256 `0c88edbc21f0799761a8595c37563d5f97d3b65fa5aa2673dd0377ed8925df5e` (downloaded and verified; setup's own checksum check agreed) |
| `BUILD.json` (`engine-poly/`) | `source: release`, **version `0.1.66`**, `cuda: 13.0`, `archs: [75,80,86,89,120]`, `src: 9116f14677184588`, `polystrata: v0.2.20-poly.16`, `commit: fceeef8f1690585e328ec9bfbfb4643c7b6b27b1`, `vision: gpu` |
| Install folder | `D:\polystrata` (isolated); source tree `D:\polystrata\src\PolyStrata-0.2.20-poly.16`; private Python 3.12.9 venv at `terminal\.venv`; engine `terminal\engine-poly\strata-poly.exe` (290,558,464 bytes) |
| Data folder | `D:\polystrata\PolyStrata-data` (`packs\qwen4-ud-iq4_xs`, `packs\qwen4-ud-q4_k_xl`, `drafters\qwen4-dflash2`) |
| Setup | `setup.py --family qwen4 --model UD-IQ4_XS --gguf-dir C:\Users\MSI\polystrata-models\UD-IQ4_XS --context 131072 --kv q8_0 --vision no --port 18096 --host 127.0.0.1 --no-browser --data-dir D:\polystrata\PolyStrata-data --yes --no-start --output jsonl` -> exit 0 in 64.6 s; same for `UD-Q4_K_XL` (`C:\Users\MSI\polystrata-models\UD-Q4_K_XL`) -> exit 0 in 43.4 s. Installed pip packages and CUDA libs (`nvidia-cublas==13.0.2.14`, `nvidia-cuda-runtime==13.0.96`) stayed inside the venv. |

**Local GGUF reuse (no 32–36 GB re-download).** Clean folders
`C:\Users\MSI\polystrata-models\UD-IQ4_XS` and `...\UD-Q4_K_XL` contain NTFS
hardlinks to the existing HF cache blob files (same C: volume); the HF cache
snapshot itself was not modified. Setup verified both tiers' shard SHA-256
values against the pinned Unsloth revision `3260a77d…`:

| File | Bytes | SHA-256 |
|---|---:|---|
| `Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf` | 20,516,282,464 | `9ac1d6d207656af457571f7acd06896f0af1a71c40cd14ea1c99d2c1d2bd1832` |
| `Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf` | 11,520,258,240 | `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4` |
| `Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` | 24,719,106,144 | `df7f699db92f4950ec820c89925eb40d912ea6a4c3f0388610b37ffe8a9421e6` |
| `Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf` | 11,520,258,240 | `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4` |

Tokenizer packs were extracted from shard 1: vocab 248,320, merges 247,587,
`pre qwen4`. Vision was **off** for all Phase 0–1 runs.

**DFlash2 drafter:** local RadixArk files copied into
`D:\polystrata\PolyStrata-data\drafters\qwen4-dflash2\`
(`model.safetensors` 790,326,352 bytes SHA-256 `50dd263ecee4e8e8ec26c1a7c3d3b9630450305483c35cad2f4b60cb7ad3dc9d`,
`config.json` 2,072 bytes SHA-256 `62812584d0cb5a1824a8141d7996cd546a97df952fe785a8e6e0c07e96a0801f`;
both match PolyStrata's pinned hashes and RadixArk commit `cb9d9b21…`). The
engine log on every DFlash2 arm confirmed
`DFlash2 drafter loaded (Q4_0, 5 layers, block=8, taps=5/block-input, head=native, head_vocab=131072/248320, causal=1, early_commit=1, 230.7 MiB VRAM, capture=…)`.
Note the engine reports **Q4_0**, whereas the upstream RTX 4090 D Linux table
label for its DFlash2 rows is `Q8_0`.

**GSQ-RCO-Q4_K_S (installed later on 2026-12-20).** PolyStrata
`v0.2.20-poly.16`'s `--family qwen4-gsq` setup offers only `IQ2_S`,
`Q2_K_XL`, `IQ3_XXS`, `IQ3_S`; the audit's local ISTA-DASLab
`GSQ-RCO-Q4_K_S` file was therefore installed through
`--custom-gguf C:\Users\MSI\polystrata-models\GSQ-RCO-Q4_K_S` (same
`--context 131072 --kv q8_0 --vision no --port 18096 --host 127.0.0.1
--no-browser --data-dir D:\polystrata\PolyStrata-data --yes --no-start
--output jsonl`), exit 0 in 6.1 s. `setup.py --inspect` reported
`architecture qwen4exp, geometry q4_lite`, 35.90 B weights, 4.66 bits/weight,
routed experts 4.22 bits/weight, MTP/nextn present, and *"PolyStrata runs it
on the strata-poly engine"*. Setup accepted it as custom size `Q4_K_S` with a
warning that this quant is not one setup offers (header-matched custom file,
no pinned SHA-256 check), run config
`terminal\strata-qwen4-qwen4-35b-a3b-gsq-rco-q4_k_s.json`, served model id
`qwen4-35b-a3b-gsq-rco-q4_k_s`. Clean folder
`C:\Users\MSI\polystrata-models\GSQ-RCO-Q4_K_S` holds NTFS hardlinks to
`C:\StrataModels\models\qwen4-35b-a3b\Qwen4-35B-A3B-GSQ-RCO-Q4_K_S-00001-of-00002.gguf`
(20,924,383,520 bytes) and the shared PLE table
`Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf` (21,760,487,616 bytes) renamed
as `…-00002-of-00002.gguf`; no 40 GB re-download, source files untouched.
T5's earlier GSQ-RCO-Q4_K_S results (Strata 0.1.83) are in
[`gsq-rco.md`](gsq-rco.md).

## 2. Machine state and method

- **Rig:** RTX 4090 24,564 MiB, driver 616.92; i9-13900K 24C/32T; 128 GB RAM;
  Windows 11. `AGENTS.md` (checked 2026-12-19): display on the RTX 4090, RAM
  running 4000 MT/s. Muse Glimmer on `:18097` (PID 63828, 17,935 MiB VRAM) was
  stopped with explicit user approval before Phase 0 and **has not been
  restarted**. Idle VRAM before Phase 0: 972 MiB used / 23,167 MiB free
  (1,242–1,245 MiB idle after the later 256K arms).
- **Method (Phase 1):** `scripts/bench-strata.py` (repo prompt builder
  `scripts/real-test.py::build_document`; prose question "Ignore the handbook.
  Write roughly 350 words…"; unique random 12-hex **nonce first**; `max_tokens
  368`; `temperature 0.0` explicit; no other sampling fields sent). One fresh
  PolyStrata server per arm on `127.0.0.1:18096`; 3 sequential runs per arm;
  server stopped and idle VRAM checked between arms. 39/39 runs completed with
  368 completion tokens and `0 reused` in every engine log line.
- **Prefill** = `prompt_tokens / t_first_token` (first delta of any kind);
  **decode** = `(completion_tokens - 1) / (total - t_first_token)`; token
  counts from server `usage`. VRAM was polled with `nvidia-smi` every 1.0 s
  during each run; RAM peak is system-wide (total minus available, not
  model-attributable).
- **Server flags (both quants):** `--kv q8_0 --vram-reserve-mib 1280 --threads
  15 --conversation-cache-mib auto --expert-profile …`; derived per-cell
  configs changed only `--max-context` (32K/64K/128K/256K) and the drafting
  keys. MTP arm: no `drafting` key (embedded MTP default; engine log
  `MTP window 8`, confidence threshold 0.35 for IQ4_XS and 0.40 for Q4_K_XL).
  DFlash2 arm: `drafting: dflash2` + `--draft-model
  D:\polystrata\PolyStrata-data\drafters\qwen4-dflash2\model.safetensors`.
  `--no-draft` arm: `drafting: off` (server appends `--no-draft`).
- **THINKING CAVEAT:** `bench-strata.py` sends no `reasoning_effort`, so
  PolyStrata's default thinking effort (documented default `high`) applied to
  every Phase 1 run. All runs produced reasoning text (285–1,657 chars), and
  **4 runs ended with `answer_chars=0`** (32K DFlash2 run 1, 64K DFlash2 run 1,
  Q4_K_XL 128K MTP run 2, Q4_K_XL 128K DFlash2 run 2) while
  `completion_tokens` stayed 368 — the model spent the budget while thinking.
  Strata T4 rows used effort `off` (0 reasoning chars), so cross-engine ratios
  to T4 are indicative with this confound; PolyStrata arms share the same
  default effort among themselves.
- **Inter-run drift:** in every arm prefill was highest on run 1 and declined
  on runs 2–3 (e.g., 128K IQ4_XS MTP 5,369.8 → 4,567.2 → 4,494.3; 256K MTP
  5,335.1 → 4,746.8 → 4,376.5). GPU clocks/temperature were not sampled, so
  the cause was not isolated; treat ranges and the 5% noise rule accordingly
  (n = 3).

## 3. Phase 0 smoke load (PASS)

- Server started on `127.0.0.1:18096` from the generated
  `UD-IQ4_XS` config (`--max-context 131072 --kv q8_0 --vram-reserve-mib 1280
  --threads 15`, embedded MTP default, vision off). `/health`:
  `loaded=true`, `max_context=131072`, `model=qwen4-35b-a3b-ud-iq4_xs`,
  `api_key=false`, `images=false`. Ready in ~15.7 s wall (engine log: loaded in
  11.1 s); startup-poll peak 18,251 MiB; after load 18,253 MiB used / 5,886
  MiB free.
- Chat smoke: `POST /v1/chat/completions` ("Reply with exactly: OK",
  `max_tokens 64`, `temperature 0`, `reasoning_effort off`) -> HTTP 200 in
  0.458 s, `content="OK"`, reasoning empty, 15 prompt / 2 completion tokens;
  engine log `prompt 15 tokens = 0 reused + 15 read in 374 ms (40.1 tok/s),
  2 generated in 16 ms (126.0 tok/s), drafts accepted 0 of 1`.
- Server stopped after smoke; ports 18096/18097 clear; idle VRAM returned to
  972 MiB used / 23,167 MiB free. Raw: `results/polystrata-2026-12/polystrata-preflight-2026-12-20.json`,
  `results/polystrata-2026-12/polystrata-smoke-2026-12-20.json`.

## 4. Phase 1 throughput results (22 arms × 3 runs, 0 failures)

Mean (min–max) over 3 runs per arm; token counts are actual server `usage`.
"VRAM peak / after" = max 1 s-polled `nvidia-smi` during the run / after the
request (MiB). `Acc` = engine-log accepted/offered drafts summed over runs.

| Quant | Ctx / fill target | Arm | Prompt tok | Prefill tok/s | Decode tok/s | Acc | VRAM peak / after | Reasoning chars (answer=0 runs) |
|---|---|---|---:|---|---|---:|---|---|
| `UD-IQ4_XS` | 32,768 / ~30K | MTP | 29,974 | 5,321.0 (5,083.3–5,675.3) | 207.7 (193.9–221.1) | 64.6% (628/972) | 18,180 / 17,310 | 631–866 (0) |
| `UD-IQ4_XS` | 32,768 / ~30K | DFlash2 | 29,974 | 5,474.9 (5,168.9–5,845.7) | 244.6 (228.2–263.9) | 54.2% (640/1181) | 18,164 / 17,311 | 470–1657 (run 1) |
| `UD-IQ4_XS` | 65,536 / ~60K | MTP | 60,000 | 5,282.2 (4,948.9–5,690.9) | 198.2 (186.2–205.9) | 64.3% (620/964) | 18,241 / 17,370 | 617–861 (0) |
| `UD-IQ4_XS` | 65,536 / ~60K | DFlash2 | 59,999 | 5,430.7 (4,934.7–5,950.6) | 207.2 (183.5–219.7) | 52.1% (622/1193) | 18,189 / 17,347 | 523–1647 (run 1) |
| `UD-IQ4_XS` | 131,072 / ~120K | MTP | 119,927 | 4,810.4 (4,494.3–5,369.8) | 181.3 (155.8–196.3) | 62.1% (594/956) | 18,161 / 17,226 | 290–681 (0) |
| `UD-IQ4_XS` | 131,072 / ~120K | DFlash2 | 119,927 | 5,116.4 (4,713.4–5,461.1) | 195.8 (164.1–223.6) | 51.6% (620/1202) | 18,146 / 17,249 | 458–527 (0) |
| `UD-IQ4_XS` | 131,072 / ~120K | `--no-draft` | 119,927 | 5,171.8 (4,622.1–5,734.3) | 145.9 (133.4–154.9) | 38.8% (99/255, lookup) | 18,119 / 17,170 | 412–734 (0) |
| `UD-Q4_K_XL` | 131,072 / ~120K | MTP | 119,926 | 5,084.0 (4,960.2–5,294.1) | 162.6 (144.1–178.9) | 66.6% (612/919) | 18,187 / 17,157 | 389–1644 (run 2) |
| `UD-Q4_K_XL` | 131,072 / ~120K | DFlash2 | 119,928 | 5,491.6 (4,805.7–6,172.9) | 190.2 (146.7–212.8) | 53.4% (635/1190) | 18,188 / 17,165 | 507–1626 (run 2) |
| `UD-IQ4_XS` | 262,144 / ~233K | MTP | 233,817 | 4,819.5 (4,376.5–5,335.1) | 169.7 (139.2–185.1) | 65.1% (607/932) | 18,105 / 17,174 | 285–796 (0) |
| `UD-IQ4_XS` | 262,144 / ~233K | DFlash2 | 233,816 | 5,033.1 (4,613.9–5,504.8) | 170.0 (130.1–197.0) | 49.2% (590/1200) | 18,347 / 17,444 | 410–822 (0) |
| `UD-Q4_K_XL` | 262,144 / ~233K | MTP | 233,815 | 5,347.5 (4,897.1–6,090.1) | 147.8 (126.2–159.2) | 67.2% (585/871) | 18,463 / 17,433 | 289–553 (0) |
| `UD-Q4_K_XL` | 262,144 / ~233K | DFlash2 | 233,815 | 5,670.0 (5,381.2–6,175.7) | 166.8 (128.8–195.5) | 50.4% (597/1185) | 18,456 / 17,432 | 303–439 (0) |
| `GSQ-RCO-Q4_K_S` | 32,768 / ~30K | MTP | 29,974 | 5,569.8 (5,331.0–5,741.7) | 199.2 (179.1–209.3) | 65.9% (632/959) | 18,423 / 17,543 | 422–536 (0) |
| `GSQ-RCO-Q4_K_S` | 32,768 / ~30K | DFlash2 | 29,974 | 5,883.7 (5,745.5–6,005.4) | 204.5 (194.8–213.6) | 51.6% (581/1127) | 18,412 / 17,549 | 502–503 (0) |
| `GSQ-RCO-Q4_K_S` | 65,536 / ~60K | MTP | 60,000 | 5,643.0 (5,215.9–6,167.3) | 182.7 (163.8–196.1) | 66.2% (623/941) | 18,413 / 17,549 | 500–580 (0) |
| `GSQ-RCO-Q4_K_S` | 65,536 / ~60K | DFlash2 | 59,998 | 5,997.3 (5,694.2–6,318.6) | 190.5 (167.7–205.7) | 52.0% (611/1176) | 18,394 / 17,542 | 571–847 (0) |
| `GSQ-RCO-Q4_K_S` | 131,072 / ~120K | MTP | 119,927 | 5,443.0 (4,850.2–5,917.8) | 175.6 (152.8–192.0) | 64.8% (647/998) | 18,378 / 17,454 | 485–821 (0) |
| `GSQ-RCO-Q4_K_S` | 131,072 / ~120K | DFlash2 | 119,927 | 5,617.0 (5,177.6–6,040.6) | 184.4 (157.1–206.2) | 52.2% (589/1129) | 18,413 / 17,506 | 418–515 (0) |
| `GSQ-RCO-Q4_K_S` | 131,072 / ~120K | `--no-draft` | 119,928 | 5,465.4 (5,061.0–6,110.8) | 137.4 (124.6–144.9) | 41.3% (86/208, lookup) | 18,367 / 17,408 | 297–533 (0) |
| `GSQ-RCO-Q4_K_S` | 262,144 / ~233K | MTP | 233,815 | 5,035.2 (4,661.2–5,650.9) | 151.5 (124.3–171.5) | 62.3% (650/1044) | 18,371 / 17,447 | 532–1041 (0) |
| `GSQ-RCO-Q4_K_S` | 262,144 / ~233K | DFlash2 | 233,815 | 5,359.1 (4,856.8–5,864.0) | 170.7 (138.2–187.0) | 52.7% (611/1159) | 18,399 / 17,486 | 327–593 (0) |

Raw per-run JSON (66 files) and the aggregate summary with full ranges, RAM
peaks, acceptance counts and per-run reasoning/answer lengths:
`results/polystrata-2026-12/phase1/` and
`results/polystrata-2026-12/polystrata-phase1-summary-2026-12-20.json`.
System-wide RAM peak (total minus available) was 62,580–82,795 MiB across all
66 runs (mean per arm 63,539–78,975 MiB).

### 4.1 Comparison with current repo baselines (indicative)

| Cell | PolyStrata 0.1.66 | Current repo baseline |
|---|---|---|
| 128K IQ4_XS, MTP | **4,810.4 / 181.3** | Strata 0.1.83 T4: 7,860.5 / 218.6; legacy q4-lite 0.1.74: 7,242 / 250.9 (retest 7,029 / 262.2) |
| 128K IQ4_XS, DFlash2 | **5,116.4 / 195.8** | Strata 0.1.83 T4: 8,219.4 / 263.0; llama.cpp b13400 128K n-max 3/4: 7,096 / 204.0 and 7,067 / 201.7 (T1) |
| 256K IQ4_XS, MTP | **4,819.5 / 169.7** | Strata 0.1.83 T4: 7,240.6 / 222.1 all runs (full-368 subset 7,243.4 / 221.1); legacy 6,562 / 227.0 |
| 256K IQ4_XS, DFlash2 | **5,033.1 / 170.0** | Strata 0.1.83 T4: 7,234.4 / 238.4 all runs (full-368 subset 7,517.0 / 232.0) |
| 128K Q4_K_XL, MTP | **5,084.0 / 162.6** | Strata 0.1.83 T3: 5,345.1 / 193.0; legacy 7,117 / 216.4 |
| 128K Q4_K_XL, DFlash2 | **5,491.6 / 190.2** | Strata 0.1.83 T4 did not test Q4_K_XL |
| 256K Q4_K_XL, MTP | **5,347.5 / 147.8** | Strata 0.1.83 T3: 5,294.2 / 169.8; legacy 6,512 / 186.8 |
| 256K Q4_K_XL, DFlash2 | **5,670.0 / 166.8** | not measured by T4 |
| 128K GSQ-RCO-Q4_K_S, MTP | **5,443.0 / 175.6** | Strata 0.1.83 T5 (120K/233K): 7,455 / 242.7 |
| 128K GSQ-RCO-Q4_K_S, DFlash2 | **5,617.0 / 184.4** | T5 did not test DFlash2 on GSQ-RCO |
| 128K GSQ-RCO-Q4_K_S, `--no-draft` | **5,465.4 / 137.4** | — |
| 256K GSQ-RCO-Q4_K_S, MTP | **5,035.2 / 151.5** | Strata 0.1.83 T5 (233K): 6,872 / 222.2 |
| 256K GSQ-RCO-Q4_K_S, DFlash2 | **5,359.1 / 170.7** | T5 did not test DFlash2 on GSQ-RCO |

**Reading (within this repo's 5% noise rule and the thinking caveat):**
PolyStrata's IQ4_XS prefill at 128K/256K is far below both Strata 0.1.83 and
the legacy matrix, and decode is below Strata 0.1.83 (MTP −17%, DFlash2 −26%
at 128K; all-run numbers at 256K) and below llama.cpp b13400 at 128K. On
Q4_K_XL the two engines are closer: Strata 0.1.83 T3 had higher decode at
128K/256K; PolyStrata 256K prefill mean is slightly higher but its range
overlaps and run-to-run drift dominates. On GSQ-RCO-Q4_K_S, PolyStrata's
128K MTP/DFlash2 5,443 / 175.6 and 5,617 / 184.4 and 256K 5,035 / 151.5 and
5,359 / 170.7 are also well below Strata 0.1.83 T5's 120K 7,455 / 242.7 and
233K 6,872 / 222.2 (T5 had no DFlash2 GSQ arm). Some PolyStrata runs spent
their 368-token budget thinking (`answer_chars=0` in the UD arms; none in the
GSQ arms), so these cross-engine ratios are indicative, not a pure controlled
A/B.

**Drafting comparisons inside PolyStrata (same defaults, n=3, noisy):**
DFlash2 vs MTP decode: +17.8% (32K), +4.5% (64K), +8.0% (128K IQ4_XS), +17.0%
(128K Q4_K_XL), +0.2% (256K IQ4_XS), +12.9% (256K Q4_K_XL), and for
GSQ-RCO-Q4_K_S +2.7% (32K), +4.3% (64K), +5.0% (128K), +12.7% (256K);
prefill deltas (+2.8% to +8.0%) overlap the inter-run drift. MTP vs
`--no-draft` at 128K IQ4_XS: 181.3 vs 145.9 tok/s (+24.3%); for GSQ-Q4_K_S
at 128K: 175.6 vs 137.4 (+27.8%); the `--no-draft` engine log still reports
prompt-lookup drafts (IQ4_XS 99/255 accepted; GSQ 86/208). Treat single-arm
gaps near 5% as noise and DFlash2 labels as Q4_0 at the engine default.

**Why the VRAM numbers are lower but not a win:** PolyStrata's engine chose a
WDDM VRAM cliff cap of about 17.5 GiB (`WDDM VRAM cliff at 17658 MiB … cap=17530 MiB,
arena=14400 MiB`) and left ~5.9–6.5 GiB VRAM free. With IQ4_XS MTP it loaded
**8,849 of 10,496** routed experts into VRAM (14.1 GiB) and the pressure guard
later shrank the cache to 8,574 (13.62 GiB), with 3.6–3.9 GiB pinned RAM for
the rest; Q4_K_XL MTP loaded **7,092 of 10,496** experts in VRAM (13.7 GiB)
and kept **4,051** outside in 8.1 GiB pinned RAM (DFlash2 arms: 8,731/10,240
IQ4_XS and 6,949/10,240 Q4_K_XL in VRAM). GSQ-RCO-Q4_K_S loaded **8,882 of
10,496** experts in VRAM (13.7 GiB) on the MTP arm, **8,759 of 10,240**
(13.5 GiB) on DFlash2 and **8,955 of 10,240** (13.8 GiB) with `--no-draft`
(WDDM cliff ~17.6 GiB, cap ~17.5 GiB). Strata T4 ran at ~23.4–23.9 GiB VRAM.
PolyStrata's lower peak is a different default ceiling, not evidence that it
is more efficient.

### 4.2 Upstream claims vs what was measured

Upstream `docs/models/qwen4.md` quotes (RTX 4090 D 24 GB, Linux CUDA 13,
short/8K prompts unless noted) include `UD-Q4_K_XL`: `--no-draft` 161.3–166.1,
embedded MTP 207.2–224.6, DFlash2 `Q8_0` 245.4 tok/s; `UD-IQ2_XS` DFlash2
314.0–399.1; and NIAH 8K–256K 100% with `--no-draft --kv q8_0`, peak 23.7 GiB.
Those use a different card variant, OS, quant (`UD-IQ2_XS` is 24.5 GB, not
this audit's `UD-IQ4_XS` 29.84 GiB / `UD-Q4_K_XL` 33.75 GiB), prompt lengths
and Linux build. This audit measured only Windows CUDA 13, filled-context
128K/256K prose at temperature 0.0 with default thinking, and did not
reproduce upstream's headline numbers as a same-methodology A/B; no Phase 2
NIAH/quality claim has been tested yet.

## 5. Acceptance gate status and next steps

- **Loads exact audit GGUF without OOM/crash:** yes (Phase 0 + Phase 1: 22/22
  arms loaded and ran, 66/66 runs completed; `UD-IQ4_XS` / `UD-Q4_K_XL`
  SHA-256 verified against pinned Unsloth files, `GSQ-RCO-Q4_K_S` installed as
  header-matched `--custom-gguf` because the pinned `qwen4-gsq` family list in
  this release covers only IQ2_S/Q2_K_XL/IQ3_XXS/IQ3_S).
- **Reproducible prefill/decode advantage or unique benefit on primary 128K
  cells:** **no** on throughput vs current Strata 0.1.83 / legacy rows;
  VRAM peak is lower only because PolyStrata caps its arena and leaves ~6 GiB
  free. Not promoted.
- **Quality gate (4/4 retrieval, 4/4 ordering, 3-depth needle 32K–256K,
  greedy MTP/DFlash2/off parity, cross-engine eval):** **not run** (Phase 2).
- **Peak VRAM/RAM and stability reported:** Phase 1 has n=3 per arm, VRAM/RAM
  ranges and engine logs; inter-run drift noted.
- **Clear separation from official Strata/llama.cpp/Basalt and flags:** yes in
  this document and `docs/comparisons.md` / `docs/engines/comparison-matrix.md`.

**Verdict so far:** not recommended / experimental only; Phase 2 quality
checks and Phase 3 switches (`--basinkv`, `--kv-block-cache`, QSA env A/B,
batching) remain open. Full plan and handoff: `docs/polystrata-plan.md`.

## 6. Artifacts

- `results/polystrata-2026-12/polystrata-preflight-2026-12-20.json` — release,
  archive hashes, install, run config, local model reuse, DFlash2/Q4_K_XL/GSQ
  model prep, custom-gguf note.
- `results/polystrata-2026-12/polystrata-smoke-2026-12-20.json` — Phase 0
  smoke evidence.
- `results/polystrata-2026-12/phase1/*.json` — 66 combined per-run JSONs
  (about 7.4–8.6 KB each, 3 runs × 22 arms: 39 for UD-IQ4_XS/UD-Q4_K_XL + 27
  for GSQ-RCO-Q4_K_S) with `bench_result`, `resources`, engine-log lines,
  config/health/start metadata.
- `results/polystrata-2026-12/polystrata-phase1-summary-2026-12-20.json` —
  aggregate table for all 22 arms, acceptance, reasoning/RAM stats, notes,
  failures (`[]`).
- Local, gitignored: `D:\polystrata\logs\phase1\` (driver, derived configs,
  engine/server/bench logs), `D:\polystrata\logs\setup-install*.log`,
  `D:\polystrata\logs\phase1\analysis.txt`; install `D:\polystrata`,
  `D:\polystrata\PolyStrata-data`,
  `C:\Users\MSI\polystrata-models\{UD-IQ4_XS,UD-Q4_K_XL,GSQ-RCO-Q4_K_S}`.
