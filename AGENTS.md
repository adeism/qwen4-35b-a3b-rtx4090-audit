# AGENTS.md — repository and workspace guide

## Purpose

This repository is the local audit of **Qwen4-35B-A3B** on one **RTX 4090
24 GB** (Windows 11, driver 616.92, i9-13900K 24C/32T, 128 GB DDR5, Intel UHD
770 iGPU present). It records measured benchmark results, engine/quant/config
comparisons, Swift-Qwen4-35B-A3B follow-ups, reproducible scripts, and caveats.
Every number in the docs was measured on this machine unless explicitly cited
as upstream; conclusions must stay tied to logs and raw JSON.

Sibling audit repositories on the same RTX 4090: Muse Glimmer 1.5 30B
(<https://github.com/adeism/muse-glimmer-1.5-30b-rtx4090-audit>), DeepSeek-V4.1-Flash-1214
(<https://github.com/adeism/deepseek-v4.1-flash-1214-rtx4090-audit>) and Mistral 5 Nano /
NemoChonk Nano 95B-A7B (<https://github.com/adeism/mistral-5-nano-nemochonk-95b-rtx4090-audit>).

**Audit baseline hardware:** 128 GB DDR5-5200, display on the Intel UHD 770
iGPU. **Current status (checked 2026-12-19):** 4×32 GB Corsair
CMK64GX5M2B5200C40 running at **4000 MT/s**, display on the **RTX 4090**
(1920×1080@60; iGPU present but idle), so idle VRAM is ~1.9 GiB. The user plans
to restore 5200 MT/s + iGPU later; do not change BIOS/display/RAM settings
yourself, and state which machine state a measurement came from.

## Language and style

- **All tracked repository content must be in English**: Markdown docs,
  reports, scripts, comments, user-facing strings, JSON keys/text, and CSV
  headers. Chat replies may be in Indonesian (the user's language); keep code,
  docs, identifiers, commit messages, and report text in English.
- Preserve every measured number, table, link, artifact path, and caveat when
  translating or editing. Use English number formatting in prose (decimal
  point, e.g. `263.0`, `23,804 MiB`).
- Keep reports tied to raw logs/JSON; never invent or "fix" a measured value.

## Hardware and software context (as of 2026-12-19)

- **llama.cpp:** Unsloth build b13029 at
  `C:\Users\MSI\.unsloth\llama.cpp\build\bin\Release\llama-server.exe`
  (1.1.1-dev) and upstream build b13400 at
  `C:\Users\MSI\qwen4-a3b-bench\llama-b13400\llama-server.exe` (v1.2.0).
  CUDA 13 runtime must be on PATH (from Unsloth's torch package) or
  llama-server silently falls back to CPU.
- **Strata (updated 2026-12-22):** Terminal **0.2.37**, Control **0.1.89**,
  main Qwen4 engine **0.1.89** (`components\control\0.1.89\...` and
  `components\shapes\q4_lite\engine\0.1.89-windows-x86_64-cuda-cuda13\`);
  old terminal `0.1.83`, engines `0.1.83` and `0.1.74` remain installed
  (`strata components use 0.1.83` switches back). Launch server with
  `C:\Users\MSI\AppData\Local\Strata\components\control\0.1.89\python\python.exe`
  and `serve\server.py --engine strata --config <json> --port <port>`.
  Update note: default feed was stale at sequence 162/v0.2.36; use
  `strata update --feed https://github.com/Niko1221/Strata/releases/download/v0.2.37/strata-feed.json` (sequence 163).
  See T14 report `docs/engines/strata-0.1.89.md` for 0.1.89 measurements and caveats.
- **Base Qwen4 models/packs:** `C:\StrataModels\packs\qwen4-35b-a3b-ud-iq4_xs`,
  `...ud-q4_k_xl`, `...gsq-rco-q4_k_s`, `...gsq-rco-q3_k_xxs`; models/trunks in
  `C:\StrataModels\models\qwen4-35b-a3b` and the Unsloth HF cache snapshot
  `85a51187…`; DFlash2 pack in `C:\StrataModels\dflash2\`.
- **Swift-Qwen4-35B-A3B:** installed in **`D:\StrataData`** via `setup.py`
  0.1.83 from `ukisai/Swift-Qwen4-35B-A3B-GSQ-RCO-GGUF` revision
  `e7d39139…`: build `UkisAI-GSQ-RCO-IQ3_S` (3.50 bpw), pack
  `D:\StrataData\packs\qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`, trunk
  `D:\StrataData\models\qwen4-35b-a3b\trunk40-UkisAI-GSQ-RCO-IQ3_S.gguf`,
  MTP runtime `...\mtp-rt-blk40`, shared Q8_0 PLE table + mmproj from the
  existing cache. Setup config:
  `C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\strata-qwen4-35b-a3b-ukisai-gsq-rco-iq3_s.json`.
  Model name in API: `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`.
- **Basalt-RTX40:** v0.3.3 and v0.3.12 binaries under `D:\basalt-rtx40\`;
  RadixArk NVFP4 pack `D:\basalt-rtx40\models\Qwen4-35B-A3B-RadixArk-NVFP4.basalt`;
  port 18098; served model id from `/v1/models` is
  `Qwen4-35B-A3B RadixArk NVFP4` (a single loaded Basalt model accepts any
  non-blank model name).
- **OpenCode:** CLI/desktop v2.6.4 (desktop `opencode-cli.exe`), user config at
  **`C:\Users\MSI\.config\opencode\opencode.jsonc`** (plus `opencode.json`
  for MCP/plugins). Latest backup before the Swift edit:
  `opencode.jsonc.bak-before-swift-20261219`.
- **Models/packs live outside the repo** (never commit or delete them):
  `C:\Users\MSI\qwen4-a3b-bench\`, `C:\StrataModels\`, `D:\StrataData\`,
  `D:\StrataModels\`, `D:\basalt-rtx40\models\`,
  `D:\Github\qwen3.8\Strata\` configs/legacy logs. `logs/` in the repo is
  gitignored; local server/engine logs stay there.

## Repository layout / where to look first

- `README.md` - main audit summary, historic baselines, T1-T6 update, T14
  2026-12-22 Strata 0.1.89 update, live 2026-12-20 validation, quick links and
  repository map.
- `docs/full-audit.md`, `docs/comparisons.md`, `docs/profiles.md`,
  `docs/mtp-and-basalt.md` - baseline material (moved from root; history kept
  via `git mv`).
- `docs/engines/llama-ab.md`, `dflash-ab.md`, `strata-rebaseline.md`,
  `strata-dflash2.md`, `gsq-rco.md`, `basalt-rtx40.md` - T1-T6 follow-up
  reports; `docs/engines/comparison-matrix.md` cross-engine matrix;
  `docs/engines/strata-bringup.md` Strata/Qwen4 setup playbook.
- `docs/additional-testing.md` - upstream snapshot and backlog T1-T12
  (T1-T6 done; T7-T12 open).
- `docs/swift-benchmark.md` - Swift vs base Qwen4 multi-agent benchmark
  (Tests A-E, best per-use-case recommendations, caveats).
- `docs/visual-qa.md` - 2-round autonomous visual QA loop (Three.js page,
  Playwright screenshots, local vision evaluation, metrics).
- `patches/README.md` - patch conventions/index (no local patches stored;
  prebuilt/vendor binaries and stock setup were used).
- `LICENSE` - MIT for scripts/patches; CC BY 4.0 for reports/measurement data.
- `results/` - raw per-run/aggregate JSON (existing files untouched);
  `results/swift-2026-12/` holds Swift/base benchmark JSON and CSV;
  `results/qwen4-2026-12/` holds live 2026-12-20 harness outputs (eval,
  calibrated sweep, copied Swift launch/engine/server logs).
- `scripts/` - benchmark clients/helpers plus portable config
  (`config.example.json`, `config-resolve.ps1`; copy example to
  `config.local.json`, gitignored) and unified harnesses
  (`run_cross_engine_eval.py`, `run_context_sweep.py`).
- `scripts/swift/` - Swift suite: `bench_swift_suite.py` (Tests A-E),
  `start_strata_swift.ps1` (Swift MTP), `start_strata_dflash2.ps1` (base
  UD-IQ4_XS + DFlash2), `visual_qa_eval.py` (image QA client).
- `scripts/run_*` / `strata-*.ps1` root launchers delegate to
  `scripts/launch-profile.ps1` / `scripts/strata-profile.ps1`; dry run by
  default; `-Run` starts. Config resolution: CLI > env > local config > error.
- `visual-qa/` - `round1.html`, `round2.html`, `vendor/three.min.js` (r128),
  `round1.png`/`round2.png`, vision/shot JSONs, `results.json`.
- `assets/vision-test.png` - vision QA image (moved from root).
- `logs/` (gitignored) - generated configs, server/engine logs, PID files.
- `llama-server-help.txt`, `model-meta.json` - raw evidence.

## Use-case playbook and current recommendations

Measured data lives in `docs/swift-benchmark.md`, `docs/visual-qa.md`,
and `results/swift-2026-12/`. This is the decision guide for future sessions.

**2026-12-22 T14 update:** local stack is **Strata 0.2.37 / engine 0.1.89**
(engine 0.1.83 retained as rollback). T14 measured prefill +5.4-10.5% vs
0.1.83 on comparable matrix MTP arms; DFlash2 is the decode pick on
`UD-Q4_K_XL` (+22.8% @128K) and `UD-IQ4_XS` 128K (+10.7%), par on IQ4_XS 256K
and GSQ-RCO. Swift prefill improved +3.7-10.9% at 64K-256K and native
`/tokenize` calibration works, but Swift decode is lower than 0.1.83 (gate
296.9 vs 328.5) and sweep VRAM peaks at 20,295 MiB / 3,844 MiB free. Full
report: [docs/engines/strata-0.1.89.md](docs/engines/strata-0.1.89.md).
Rows below keep their original measured evidence; the T14 row adds the
current quality-first pick and engine-0.1.89 caveats.

| Use case | Recommended stack / model | OpenCode option / variant | Key settings | Measured evidence | Caveats |
|---|---|---|---|---|---|
| **Daily OpenCode multi-agent, long context, general coding** | **Swift `UkisAI-GSQ-RCO-IQ3_S` + native MTP**, Strata 0.1.83 (0.1.89 available: +prefill, lower decode) | `strata-qwen4/qwen4-swift-iq3s-262k`; default `#high`, quick `#off` | `--kv int8 --kv-resident 32768 --expert-cache auto --prefill 4096 --vram-reserve-mib 512 --vision`; 262,144 context default, 524,288 for deliberate long-context runs | Peak VRAM **19.1–19.7 GiB** (~4.7 GiB below base); 10-turn cache hit **90.3%**, median TTFT **1.69–1.71 s**; six-problem **6/6**, **1,399** reasoning tokens; 350K/450K 4/4 with **5,620–6,263 tok/s** prefill; T14 0.1.89: prefill 8,579 @128K, warm TTFT 1.67 s, 7/7 sweep + needles PASS | Native MTP, not DFlash2; Swift-vs-base is cross-config; 350K–450K is feasibility outside the documented envelope; 0.1.89 Swift decode lower (-9.6% gate) and VRAM 20.3 GiB peak |
| **Structured JSON / JSON Schema / code bursts ≤256K** | **Base Qwen4 `UD-IQ4_XS` + DFlash2** | `strata-qwen4/qwen4-iq4xs-262k` (launch base DFlash2 config; use `reasoning_effort=off`) | modelID `qwen4-35b-a3b-ud-iq4_xs`; DFlash2 (`--spec 6 --draft-conf 0.35`); `--kv int8 --kv-resident 65536`; peak ~23.8 GiB | JSON decode **396.6–419.2** vs Swift 339.2–367.4 tok/s (**+10–15%**); code decode **~+10%**; strict JSON schema **4/4** on both models; T14 0.1.89: 128K DFlash2 8,795.5/257.0 vs MTP 8,635.6/232.1 (+10.7% decode), 256K 7,900.0/230.0 vs 7,704.2/219.8 (+4.7% noise) | Uses ~4.7 GiB more VRAM (only ~0.35–0.9 GiB free at load); base prefill at 350K/450K collapsed to **977–1,003 tok/s**; all code runs hit the 800-token test cap (raise output limit for real files) |
| **Quality-first / long-context ≤262K** | **GSQ-RCO-Q4_K_S (all 10,240 experts resident) + DFlash2**, Strata 0.1.89 | `strata-qwen4/qwen4-gsq4ks-262k` (default `#high`, `#off` for throughput) | modelID `qwen4-35b-a3b-gsq-rco-q4_k_s`; `--kv int8 --kv-resident 32768`, `--vision`, 262,144 context | T14 0.1.89: DFlash2 128K 8,284.7/240.8, 256K 7,312.4/222.4; MTP 128K 8,058.5/241.4, 256K 7,383.8/215.5; VRAM 22.5–22.7 GiB post-run; T5 quality high/xhigh 6/6, needle 4/4, upstream KLD 0.021 | Q4_K_XL is now legacy/prefill-heavy: T14 0.1.89 DFlash2 6,529.7/208.3 @128K; GSQ-RCO-Q4_K_S is faster and lower VRAM; use `qwen4-q4kxl-262k` only when Q4_K_XL is specifically needed |
| **Chat / prose, 128K–256K** | **Swift IQ3_S + MTP** | `strata-qwen4/qwen4-swift-iq3s-262k#off` for short replies, `#high` for thoughtful replies | Same Swift server config; context 262,144 | Prose decode **+4–8%** vs base at 32K/128K (242.9 vs 232.7 tok/s @128K); lower VRAM; cache hit 90.3% | Within-noise differences below 5%; keep stable prefix for repeated turns |
| **Hard reasoning / thinking ON** | **Swift IQ3_S + MTP, effort high** | `strata-qwen4/qwen4-swift-iq3s-262k` default `#high`; `#xhigh` for deepest reasoning, `#off` for speed | Benchmark used `reasoning_effort=high`, `reasoning_budget_tokens=20000`, temp 0.7/top_p 0.9/seed 42; OpenCode default body budget is 8192 (a cap, not a floor) | 6/6 on both runs; **1,399** reasoning tokens vs 1,732 base and 1,783 README baseline (**−21.5%**); mean wall 3.96 s vs 4.15 s base / ~5.15 s baseline | One six-problem suite is not general quality; upstream 54.2% claim is a different benchmark (Terminal-Bench) and not reproduced here |
| **384K–512K long context / retrieval** | **Swift IQ3_S + MTP at 524,288 only** | `strata-qwen4/qwen4-swift-iq3s-262k` after raising OpenCode `limit.context` to 524288 (or adding a separate 524K alias) while the 524K server config runs | `start_strata_swift.ps1 -Label swift-mtp-524k -MaxContext 524288 -Run`; `--kv int8 --kv-resident 32768`; engine warns past trained 262,144 without rope scaling | 4/4 at 350K (350,270 tokens) and 450K (450,515 tokens); prefill **6,263 / 5,620 tok/s**, decode **268 / 228 tok/s**, VRAM **19.6 / 19.7 GiB**, RAM peak 78–82 GiB | Feasibility only, outside the documented reasoning envelope; base DFlash2 also got 4/4 but only ~977–1,003 tok/s prefill near-full VRAM |
| **Multi-agent concurrency / shared context** | **Swift primary, but keep one active request unless `--parallel` is benchmarked** | One active request per server (OpenCode subagents inherit and serialize on the single slot) | Default server `concurrency.serving=1`; stable system/handbook prefix + append turns; unique nonce only for cold benchmark cells | Test C: **90.3%** cache hit, flat ~1.7 s TTFT over 64K→160K; shared-prefix conc=2 median TTFT **3.48 s** vs 7.41 s conc=1; short conc=2 aggregate rose (Swift 182→221, base 140→198 tok/s) | Conc=4 mostly queued with high variance (Swift short wave outlier TTFT 16.9 s; conc=4 median TTFT 5.3 s short / 7.3 s shared); true parallelism requires explicit `--parallel N` config and a fresh benchmark |
| **Vision / screenshot QA / image tasks** | **Swift IQ3_S + MTP, vision on** | `strata-qwen4/qwen4-swift-iq3s-262k` with image attachment; script `scripts/swift/visual_qa_eval.py` for local evaluation | Config has `--vision`, BF16 mmproj, vision runner on CPU; server `/v1/status` `vision.enabled=true` | 2-round visual QA: 2 vision requests HTTP 200, 4.847 s total; Round 2 passed all 4 requirement checks | Vision adds small CPU/VRAM overhead; no dedicated vision benchmark; only screenshot QA loop tested |
| **Basalt fallback / prefill-heavy experiments** | **Basalt-RTX40 v0.3.12 + RadixArk NVFP4** | `basalt-qwen4/qwen4-basalt-coding` or `qwen4-basalt-fast` | Port 18098; `serve <pack> ... --max-context 131072/262144 --kv int8 --ple-io ram --vision dynamic --max-running 1 --spec 8 --resident-experts`; stop Strata first | T6: 120K/233K decode **221.3/200.3 tok/s**, prefill **10,758/10,577 tok/s**; v0.3.12 +14.4%/+19.9% decode vs v0.3.3 | Not primary; old `D:\basalt-rtx40\run-basalt.ps1` defaults to v0.3.3, use v0.3.12 binary for T6 parity; needs GPU exclusively; pack/quant differs from Strata |

### Quick rules of thumb

- **Default local model in OpenCode:** Swift
  `strata-qwen4/qwen4-swift-iq3s-262k`; default `#high`, `#off` for quick
  chat/structured bursts, `#xhigh` for hardest reasoning.
- **Switch to base `qwen4-iq4xs-262k` + DFlash2 only** when structured
  JSON/code decode at ≤256K matters more than VRAM headroom or long context.
  Launch the base DFlash2 config (`scripts/swift/start_strata_dflash2.ps1 -Run`)
  and stop the Swift server first.
- **Quality-first / long-context ≤262K:** use `qwen4-gsq4ks-262k`
  (GSQ-RCO-Q4_K_S, all experts resident, DFlash2 recommended); Q4_K_XL is
  legacy/prefill-heavy and loses to GSQ in speed and VRAM.
- **Engine 0.1.89 (T14):** prefill is faster across the matrix and Swift
  (Swift prefill +3.7–10.9% at 64K–256K, native `/tokenize` works), but Swift
  decode is lower than 0.1.83 (gate 296.9 vs 328.5) and sweep VRAM peaks at
  20,295 MiB / 3,844 MiB free. Engine 0.1.83 remains installed; `strata
  components use 0.1.83` switches back. Re-check greedy parity and T11
  concurrency before changing latency-sensitive defaults.
- **Structured output pattern:** ask for the strict JSON Schema in the prompt
  and validate client-side; Test A had no server-side `response_format` so
  streaming timings stayed intact (Strata `structured_output` is
  prompt-and-validate with `stream_buffered=true`). Both models produced valid
  20-object arrays 4/4.
- **Code-generation pattern:** raise requested `max_tokens` above 800 (e.g.
  1600–2400) for complete Go/TS files; every Swift-suite code run hit the
  800-token cap by test design, so brace-balance validation marked them
  truncated, not necessarily wrong.
- **Prefix-cache pattern:** keep system instructions + handbook prefix stable,
  append tool results/turns, and do not put per-request nonces in the shared
  prefix. Use a unique nonce at the start only for cold throughput cells.
- **Thinking pattern:** use `reasoning_effort=off` for Test A/C-style quick
  turns and structured bursts; use `high` for correctness on reasoning tasks;
  `reasoning_budget_tokens` is a cap, not a floor.
- **Concurrency pattern:** the tested server is single-slot; do not assume
  multiple simultaneous OpenCode subagents scale. Concurrency 2 helps
  short/shared-prefix bursts, while concurrency 4 queues and has high variance.
  Test an explicit `--parallel` config before enabling real multi-agent
  parallelism.
- **Long-context pattern:** default OpenCode entry advertises 262,144 context;
  for >262K, run the 524K config and update the OpenCode limit/alias so the
  client knows the larger context. Do not mix old 262K build numbers with 524K
  runs without labelling provenance.
- **One model per :18099 server:** OpenCode options are static, and our Strata
  configs use `strict_model: true`; the loaded model must match the selected
  modelID. Stop the current server before switching Swift ↔ base.
- **Basalt** is a separate engine on :18098 and needs the whole GPU; see T6.

### OpenCode option ↔ required server

| OpenCode option | Config modelID (router -> backend) | Required server / launch |
|---|---|---|
| `strata-qwen4/qwen4-swift-iq3s-262k` | `qwen4-swift-iq3s-262k` -> `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s` | auto via router option 1 (`start_strata_swift.ps1 -Label swift-mtp-262k -MaxContext 262144 -Run`) |
| `strata-qwen4/qwen4-swift-iq3s-524k` | `qwen4-swift-iq3s-524k` -> `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s` | auto via router option 2 (`-MaxContext 524288`) |
| `strata-qwen4/qwen4-iq4xs-262k` | `qwen4-35b-a3b-ud-iq4_xs` -> same | auto via router option 3 (DFlash2, 262K) |
| `strata-qwen4/qwen4-gsq4ks-262k` | `qwen4-35b-a3b-gsq-rco-q4_k_s` -> same | auto via router option 4 (DFlash2, 262K) |
| `strata-qwen4/qwen4-q4kxl-262k` | `qwen4-35b-a3b-ud-q4_k_xl` -> same | auto via router option 5 (DFlash2, 262K; legacy/prefill-heavy) |
| `strata-qwen4/qwen4-fast-64k` | `qwen4-fast-64k` -> `qwen4-35b-a3b-ud-iq4_xs` | auto via router option 21: UD-IQ4_XS + DFlash2, `--max-context 65536`, `--kv-resident 65536` (fastest 64K) |
| `strata-qwen4/qwen4-fast-128k` | `qwen4-fast-128k` -> `qwen4-35b-a3b-ud-iq4_xs` | auto via router option 22: UD-IQ4_XS + DFlash2, `--max-context 131072`, `--kv-resident 65536` (fastest 128K) |
| `basalt-qwen4/qwen4-basalt-coding` / `qwen4-basalt-fast` | `qwen4-basalt-coding` / `qwen4-basalt-fast` -> `Qwen4-35B-A3B` | auto via router option 6 (Basalt-RTX40 v0.3.12, RadixArk NVFP4, port 18098) |
| `strata-muse/*` (8 entries) | llama.cpp: `muse-q4kxl-32k`, `muse-q4kxl-262k`, `muse-q5kxl-32k`, `muse-q5kxl-131k` -> Muse alias; **Strata 0.2.44 (added 2026-12-29): `muse-strata-q4kxl-262k`, `muse-strata-q4kxl-vision-262k`, `muse-strata-q4kxl-64k` -> `glimmer-ud-q4_k_xl`; `muse-strata-gsq-iq3s-262k` -> `glimmer-gsq-rco-iq3_s`** | llama.cpp via router options 8/10/9/11 (port 18097); **Strata via options 24/25/26/27 (`start_muse_strata.ps1 -Preset strata-chat|strata-vision|strata-fast|strata-gsq -Run`, port 18097)** |
| `strata-nemochonk/*` (4 entries) | `nemochonk-compact-128k`, `-256k`, `-256k-mtp` -> `nemochonk-compact`; **`nemochonk-gsq-rco-iq3s-256k` -> `nemochonk-gsq-rco-iq3_s`** | auto via router options 13/14/15 (port 18096) and **option 23 (`nemochonk.ps1 gsq`: Strata 0.2.44 GSQ-RCO-IQ3_S 256K, MTP on, reserve 4.0; added 2026-12-29)** |
| `llamacpp-nemochonk/nemochonk-q8kxl-32k` | `nemochonk-nano-95b-a7b-ud-q8_k_xl` -> same | auto via router option 16 |
| `llamacpp-loyal/loyal-6gb` | `loyal-6gb` -> same | auto via router option 17 |

All local providers use `http://127.0.0.1:18095/v1` (the router); manual
`choose-model.bat` or `scripts/swift` launchers remain available as fallback.

## OpenCode integration

- Config is **JSONC with comments** at
  `C:\Users\MSI\.config\opencode\opencode.jsonc`; back it up before edits
  (existing backup pattern: `.bak-...`). `.json` is loaded too; both merge.
- Active local options in the model picker (`opencode models`; config updated
  2026-12-22, backups `opencode.jsonc.bak-before-t14-20261222` and
  `opencode.jsonc.bak-before-router-20261222`):
  - `strata-qwen4/qwen4-swift-iq3s-262k` → config modelID
    `qwen4-swift-iq3s-262k`, 262,144 context, 32,768 output, vision/tools,
    `reasoningField: reasoning_content`, default `reasoning_effort: high` +
    budget 8192, variants `#off/#low/#high/#xhigh` (router -> backend
    `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`).
  - **Fastest Qwen4 contexts:** `strata-qwen4/qwen4-fast-64k` (config modelID
    `qwen4-fast-64k`, 65,536 context, IQ4_XS+DFlash2, KV all within
    `--kv-resident 65536`) and `qwen4-fast-128k` (modelID `qwen4-fast-128k`,
    131,072 context, T14 128K 8,795.5 prefill / 257.0 decode); default `#off`.
  - `strata-qwen4/qwen4-iq4xs-262k` (base IQ4_XS + DFlash2; limit 262,144),
    `strata-qwen4/qwen4-gsq4ks-262k` (GSQ-RCO-Q4_K_S quality-first, limit
    262,144, default `#high`), `strata-qwen4/qwen4-swift-iq3s-524k` (524,288),
    and `strata-qwen4/qwen4-q4kxl-262k` (legacy Q4_K_XL, 262,144).
  - `basalt-qwen4/qwen4-basalt-coding`, `qwen4-basalt-fast`;
    `strata-muse` 8 entries (4 llama.cpp: `muse-q4kxl-32k`, `muse-q4kxl-262k`,
    `muse-q5kxl-32k`, `muse-q5kxl-131k`; **4 Strata added 2026-12-29:
    `muse-strata-q4kxl-262k` (option 24, `strata-chat`), `muse-strata-q4kxl-vision-262k`
    (option 25, `strata-vision`), `muse-strata-q4kxl-64k` (option 26, `strata-fast`),
    `muse-strata-gsq-iq3s-262k` (option 27, `strata-gsq`, GSQ-RCO-IQ3_S best 24 GB quant);
    backups `opencode.jsonc.bak-before-strata-muse-20261229` and
    `opencode.jsonc.bak-before-strata-gsq-20261229`**); `strata-nemochonk` 4 entries
    (`nemochonk-compact-128k`, `-256k`, `-256k-mtp`, and
    `nemochonk-gsq-rco-iq3s-256k` added 2026-12-29 via router option 23 /
    `nemochonk.ps1 gsq`; backup `opencode.jsonc.bak-before-nemochonk-gsq-rco-20261229`);
    `llamacpp-nemochonk/nemochonk-q8kxl-32k`; `llamacpp-loyal/loyal-6gb`.
  - All local providers point `baseURL` at the router
    `http://127.0.0.1:18095/v1` (`scripts/local_model_router.py`);
    `scripts/start-local-model-router.ps1` starts/stops/inspects it; Startup
    shortcut `Local Model Router.lnk` runs it hidden at logon; log
    `logs/local-model-router.log`. Changing the model in OpenCode stops the
    running backend and starts the matching one on the first request (first
    load after a switch waits 15-75 s).
  - **Switch and performance logs:** `logs/model-switch.log` receives
    BEGIN/END lines from both `bat` (`choose-model.bat`) and `router`
    (`scripts/switch_log.py`): timestamp, option, description, OpenCode ref,
    exit/status, duration, `serving_before`/`serving_after`.
    `scripts/perf_logger.py` runs continuously (single instance via lock;
    started by router and `choose-model.bat`) and appends one row per second
    to `logs/model-perf-1s-YYYYMMDD.csv`: timestamp, active profile, serving
    port/model, GPU util %, memory util %, VRAM used/free MiB, power W, temp C,
    graphics/memory clocks MHz. `choose-model.bat 18` prints the last rows;
    do not delete `logs/` while a server is running. Switches from the bat and
    the router are serialized by a cross-process lock (`logs/.model-switch.lock`);
    `logs/active-model.json` records the active option so same-modelID profiles
    (Swift 262K/524K, Muse 32K/262K, NemoChonk 128K/256K/MTP) are not confused.
    Verified 2026-12-22: 524K now loads successfully after fixing a race where
    an OpenCode request for 262K killed an in-progress bat 524K start.
- **Removed** from OpenCode: the legacy **`local-router` provider** (LiteLLM
  port 1919 and its 43 dead local model entries) and the dead
  `strata-qwen4/qwen4-abliterated` option (missing pack/tokenizer). Do not
  re-add dead local models; remove/disable others only after verifying files or
  endpoint.
- OpenCode model options are static; with the router the matching local model
  is started automatically on the first request (no manual server required).
  Keep one active local model at a time (all backends share the 4090). Do not
  change the default `model` (`opencode-go/deepseek-v4.1-flash`) unless asked.
- Validate config edits with:
  - `opencode debug config` (must exit 0; effective config path should appear)
  - `opencode models` (Swift listed, `local-router` absent)
  - `opencode reload` (updates background service; prints `Configuration reloaded`)
  - End-to-end smoke via router:
    `opencode run --standalone --auto -m strata-qwen4/qwen4-swift-iq3s-262k "Reply with exactly: OK"`.
    PowerShell may surface ANSI output from `opencode.cmd` as a
    `NativeCommandError` stream; check exit code and actual response text.
  - Variant syntax example: `-m strata-qwen4/qwen4-swift-iq3s-262k#off`.
  - Validated 2026-12-22 on Strata 0.2.37/engine 0.1.89: `opencode debug
    config` exit 0, `opencode models` lists all local entries, `opencode
    reload` prints `Configuration reloaded`, and live `opencode run` through
    the router auto-switched Swift 262K -> GSQ -> Basalt -> Muse -> Swift 524K
    -> NemoChonk 256K-MTP -> Loyal and returned `OK` for each (direct smoke
    without router also passed for Swift, IQ4_XS+DFlash2 and GSQ).

## Local server start/stop (Strata)

- **Swift MTP server** (recommended, port 18099, 262K default):
  ```powershell
  cd D:\Github\qwen4-35b-a3b-rtx4090-audit
  .\scripts\swift\start_strata_swift.ps1 -Label swift-mtp-262k -MaxContext 262144 -Run
  ```
  For Test E/long-context use a separate label with `-MaxContext 524288`.
  The script derives `logs\swift\<Label>.json` from the setup Swift config,
  refuses if the port is busy, waits for the server log `ready:` line, engine
  MTP line (`draft layer loaded`/`mtp-rt-blk40`) and VRAM ≥ 15,000 MiB, then
  pauses 2 s. Writes `logs\swift\<Label>.pid`, `-server.log`, `-engine.log`.
- **Base Qwen4 UD-IQ4_XS + DFlash2** (port 18099):
  `.\scripts\swift\start_strata_dflash2.ps1 -Label strata-dflash2-262k -MaxContext 262144 -Run`.
- **Stop only the server you started:** read `logs\swift\<Label>.pid`; stop
  child `strata.exe`/`strata-vision.exe` matching that parent/`ukisai-gsq-rco-iq3_s`
  or `qwen4-35b-a3b-ud-iq4_xs` as appropriate, then stop the Python PID; wait
  for port 18099 to clear and VRAM to return to desktop idle (~1.9 GiB here).
  Do not kill unrelated desktop/OpenCode/WSL processes.
- Existing root `strata-*.ps1` / `run-*.ps1` are baseline launchers; prefer
  `scripts/swift/` helpers for the new Swift/base-DFlash2 configs.
- **One-file menu launcher:** `choose-model.bat` in the repo root lists all
  local models (7 Strata Qwen4 options, Basalt v0.3.12, 6 Muse presets,
  4 NemoChonk profiles, Loyal 6GB) plus Status/Stop-all/OpenCode mapping. It
  stops any running local model server before starting the selected one;
  non-interactive use: `choose-model.bat 1` .. `22`. Smoke-tested 2026-12-22
  for Swift, GSQ-RCO-Q4_K_S, Basalt v0.3.12, Muse chat-fast, NemoChonk 256K
  and Loyal 6GB (status/stop verified; port 18096-18099 clear, GPU idle after).
- **Always check live state before assuming:** `git status --short`,
  `Get-NetTCPConnection -LocalPort 18099 -State Listen`,
  `http://127.0.0.1:18099/v1/status` (model/engine/context/concurrency/vision),
  `nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader`.
  Port 8080/18080 on this PC is a WSL-relayed web app (`hafalan-quran`), not an
  LLM API. A prior task may leave the Swift server running; do not stop it if
  the user is using it, and never start a second server on the same port.
- Long downloads/starts/benchmarks can exceed the foreground timeout: run them
  in the background and wait for the completion notification; do not poll
  output files or sleep in a loop.

## Live validation 2026-12-20 (new harnesses)

- Portable config: `scripts/config.example.json` -> `scripts/config.local.json`
  (gitignored); `scripts/config-resolve.ps1` used by
  `launch-profile.ps1`, `strata-profile.ps1`, and both
  `scripts/swift/start_strata_*.ps1`. CLI > env > config > error.
- Swift MTP server (`qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`, port 18099,
  262,144 ctx) live eval all checks pass; decode 322.5/331.9/331.2 tok/s
  (3x1024); identity "I am Qwen, a large language model developed by Alibaba
  Group."; raw `results/qwen4-2026-12/strata-swift/`.
- Calibrated full sweep 4K-256K: 7/7 OK, 3-depth needle all pass, cold
  cache_n=0; actual prompts 2,034/14,313/30,116/60,316/120,549/180,905/241,211;
  filled-context decode 327.3/319.1/320.1/311.5/279.2/275.5/268.1 tok/s;
  warm TTFT 13.73/1.98/1.81/1.75/1.81/4.28/17.20 s; VRAM peak 18,195/5,944 MiB;
  cold prefill 4,873.0/8,282.0/2,239.0/8,529.6/7,990.4/7,502.3/7,140.1 tok/s
  (4K/32K outliers recorded verbatim). Failed calibration attempt retained at
  `context-sweep-20261220-014855.json` (fixed by unique nonce + persistent
  fallback correction in `run_context_sweep.py`); successful run
  `context-sweep-20261220-015134.json`.
- Server stopped after validation (port 18099 clear, port 18097 clear,
  port 18098 clear); no Qwen4 server left running.

## Live validation 2026-12-22 (T14 - Strata 0.2.37 / engine 0.1.89)

- Official Strata updated from 0.2.33/0.1.83 to **0.2.37 / Control 0.1.89 /
  engine 0.1.89** using explicit v0.2.37 feed (sequence 163; default feed was
  stale at sequence 162/v0.2.36); engine 0.1.83 kept for rollback. NemoChonk
  `:18096` stopped with approval before testing, left stopped.
- T14 matrix (n=3/cell/arm): 3 quants x 128K/256K x DFlash2/MTP, all 36 runs
  368 tokens, `0 reused`. IQ4_XS 128K DFlash2 8,795.5/257.0 vs MTP
  8,635.6/232.1 (+10.7% decode); Q4_K_XL 128K DFlash2 6,529.7/208.3 vs MTP
  5,904.9/169.6 (+22.8% decode); GSQ-RCO-Q4_K_S 128K 8,284.7/240.8 vs
  8,058.5/241.4 (parity). Prefill +5.4-10.5% vs 0.1.83 comparable MTP rows.
- Swift IQ3_S + MTP eval all checks passed, decode 303.5/290.7/296.6 (mean
  296.93 vs 328.5 on 0.1.83); calibrated full sweep 7/7 OK, needles all PASS,
  native `/tokenize` calibration on attempt 1 for every tier; prompts
  2,076/14,435/30,154/60,064/120,005/179,940/239,551; cold prefill
  4,967.7/8,595.3/8,597.7/8,847.4/8,579.4/8,316.8/7,700.6; filled decode
  287.1/273.6/265.8/296.7/248.7/259.4/237.0; warm TTFT 0.50/1.86/1.75/1.78/
  1.67/3.52/3.25 s; VRAM peak 20,295/3,844 MiB. Raw
  `results/qwen4-2026-12/t14-strata-0.1.89-2026-12-22.json`,
  `results/qwen4-2026-12/strata-0.1.89/strata-swift/`; report
  `docs/engines/strata-0.1.89.md`.
- Not run in T14: Basalt v0.3.16, llama.cpp b13586, greedy parity re-check on
  0.1.89, T8/T9/T11 on 0.1.89. Ports 18096/18099 clear, GPU idle after tests.

## Context standard for all testing (updated 2026-12-19)

All new tests in the three audit repos (`qwen4-35b-a3b-rtx4090-audit`,
`deepseek-v4.1-flash-1214-rtx4090-audit`,
`muse-glimmer-1.5-30b-rtx4090-audit`) use one canonical context ladder and
reporting rule:

- **Canonical tiers (tokens):** `32,768` (32K fallback), `65,536` (64K),
  `131,072` (128K), `262,144` (256K); optional extension **`524,288` (512K)**
  only when the model/engine documents 512K+ support and VRAM/RAM fits with
  headroom.
- **Default test context:** use **262,144** wherever the model fits on this
  24 GB RTX 4090 with at least ~1 GiB VRAM free after load and the engine
  supports it. If it does not fit, use the highest canonical tier that fits,
  record the chosen tier and reason (`standard_context_tier`), and never
  silently downgrade context inside a comparison.
- **Long-context sweep:** every new model/engine validation must test the
  available canonical depths at approximately **64K, 128K and 256K actual
  prompt tokens** (512K only for a 524,288 config), using the same
  needle-in-a-haystack / code-QA prompt set and recording actual
  prompt/completion tokens. Configured `--max-context` is a cap, not a tested
  depth: record both.
- **Same context across arms:** all quants, engines, presets or settings in a
  comparison table or A/B must run at the same canonical context tier and the
  same KV/sampling settings. If one arm needs a lower tier to fit, split the
  table, label the difference, and do not call it single-variable.
- **Metadata/artifacts:** every launch config, raw JSON/CSV and report row
  records configured context, canonical tier, actual prompt tokens, KV type
  and max output. Historical results keep their original measured contexts and
  are not rewritten or relabelled.
- **Repo exception (measured/current):** this repo's daily Swift server and
  `iq4xs-262k` option run **262,144**; `524,288` is only the explicit
  long-context extension (`swift-mtp-524k`, Test E 350K/450K) and must stay
  labelled separately. Legacy T-series rows retain their recorded 131,072 /
  262,144 / 524,288 contexts and OpenCode `limit.context` must match the
  launched server's context tier. Basalt fallback uses 262,144/131,072 per T6
  config; record the exact tested prompt tokens there.

## Benchmark protocol (mandatory for new measurements)

1. **One server at a time.** Check target port free; stop leftover
   servers/engines first; stop newly started servers/engines afterwards unless
   the task is to leave one running for use. Verify idle VRAM (normally
   `< 2,000 MiB`; desktop may sit ~1.9–2.0 GiB when the RTX drives the display)
   and record it. Do not start servers or run benchmarks unless the task asks.
2. **Controlled A/B.** Change one variable at a time where possible; keep
   prompt builder, sampling, server flags, and machine identical across arms.
   Never compare across methods/packs as direct A/B; label cross-method numbers
   as indicative.
3. **Throughput cells:** 368 output tokens, `cache_prompt:false` (Strata has no
   such flag: defeat reuse with a unique random 12-hex nonce before the
   handbook and verify engine log `0 reused`), `ignore_eos:true` where supported
   (or explicitly record `max_tokens`/early stop), explicit sampling parameters
   in the payload, and record prompt/completion tokens and early stops.
4. **Readiness:** wait for explicit log readiness (`ready:` / `weights loaded`
   / `session is up`) and VRAM threshold where used (Strata: ≥ 15,000 MiB then
   2 s; Basalt T6 same). Do not use `/v1/models` alone as readiness; it can
   answer before weights/drafter/table load.
5. **Cross-check engine logs:** prefill/decode, `drafts accepted a of b`,
   expert-cache hit vs prompt cache (`0 reused`), KV streaming/residency,
   placement, and intended drafter path. Strata DFlash2:
   `DFlash2 drafter on ... no MTP layer is loaded`; Swift MTP:
   `strata mtp: draft layer loaded ...` + `mtp-rt-blk40`; Basalt:
   `basalt mtp: draft layer loaded`; llama.cpp: `--list-devices` shows CUDA0.
6. **Measure acceptance per draft position**, not only tok/s, especially for
   MTP/DFlash2 comparisons; record `accepted / offered`.
7. **VRAM/RAM:** sample `nvidia-smi --query-gpu=memory.used` after load, before
   and after each generate, and at idle. Report whether figures are post-generate
   observations vs time-series averages. RAM peaks from the Swift suite are
   total system RAM used (total minus available), not model-attributable.
8. **Noise rule:** differences below **5%** are noise. Single-sample rows are
   not proof; report ranges/SD/Welch t (n≥3) as indication. If below 5%, say so
   explicitly (e.g. T4 256K full-368 subset +4.9%).
9. **Keep log evidence/artifacts:** save raw per-run JSON in `results/` (or
   `results/swift-2026-12/`), cite exact logs/config paths, never modify
   measured values to match prose. If correcting, update report + aggregate
   JSON + README consistently and state what changed.
10. **Failure honesty:** OOM/crash/failed scenarios are recorded as `FAIL`
    with error text and last sampled VRAM/RAM; never fabricate numbers.

## Benchmark/report/script conventions

- Reports: `T{n}-<NAME>-<date>.md` or dated topic reports; include provenance/
  versions, exact method, tables (mean/range/raw), engine-log evidence,
  quality/identity checks if any, limitations, conclusions, artifact paths.
- Swift suite usage:
  `python scripts\swift\bench_swift_suite.py --url http://127.0.0.1:18099 --model <id> --engine-label "<label>" --config logs\swift\<label>.json --server-log ... --engine-log ... --tests A,B,C,D --out results\swift-2026-12\<name>-<timestamp>.json`
  (`--tests E --test-e-targets 350000 450000` needs `-MaxContext 524288`).
  It writes JSON incrementally + flat CSV and handles metadata/FAIL rows.
- Visual QA evaluation:
  `python scripts\swift\visual_qa_eval.py --url http://127.0.0.1:18099 --model qwen4-35b-a3b-ukisai-gsq-rco-iq3_s --image visual-qa\round.png --round N --out visual-qa\roundN-vision.json`.
  Playwright screenshots used installed Chrome via temp harness
  (`C:\Users\MSI\AppData\Local\Temp\opencode\visual-qa-harness\shot.mjs`),
  SwiftShader flags, viewport 1440×900; `GPU stall due to ReadPixels` console
  warnings are benign readback notices. Three.js r128 is vendored in
  `visual-qa/vendor/three.min.js` (do not fetch CDN for offline tests).
- PowerShell scripts: `$ErrorActionPreference = 'Stop'`, dry run by default,
  `-Run` to execute, refuse if port busy, reuse profile helpers; parse with
  PowerShell's parser before commit.
- Python clients live in `scripts/` and write JSON results; keep parsing
  deterministic and record exact command/config. When translating/formatting
  scripts, change only comments/strings, not logic/params/keys.
- Verify flags against `llama-server --help` / `strata install --help` /
  `setup.py --help`; document breaking changes (e.g. `--moe-cache-mib auto`
  rejected by b13400; pass explicit value).

## Pre-commit checks

1. Parse every `results/**/*.json` (and `visual-qa/*.json`) file.
2. Parse modified PowerShell files with PowerShell's parser
   (`[System.Management.Automation.Language.Parser]::ParseFile(...)`).
3. `python -m py_compile` modified Python scripts.
4. Scan tracked `.md`, `.ps1`, `.py`, `.json`, `.csv`, `.txt` files for
   residual Indonesian words; all tracked content must be English.
5. Run `git diff --check` (and `git diff --cached --check` after staging);
   confirm no models, packs, `logs/`, or gitignored artifacts are staged.
6. Confirm `git status` shows only intended changes; commit on `main` and push
   to `origin main`; verify the pushed hash with `git ls-remote`.

## Git

- Branch `main`; remote `origin`
  (`https://github.com/adeism/qwen4-35b-a3b-rtx4090-audit.git`).
- **Always use GitHub account `adeism` for this repo.** A repo-local credential
  helper (`.git/gh-adeism-credential.ps1`, wired through repo-local
  `credential.https://github.com.helper`) requests a token with
  `gh auth token --user adeism`. This keeps pushes authenticated as `adeism`
  even when the global active `gh` account differs; do not switch/rely on the
  global active account.
- Commit messages in English, concise and descriptive. Do not force-push or
  rewrite published history.
- Do not restart/stop unrelated user processes or modify VRAM/system/BIOS
  settings outside the requested task.

## Working efficiently in future conversations

- Start by reading this file and the relevant report/raw JSON; check
  `git status --short`, current endpoint(s), and `nvidia-smi` instead of
  re-discovering the stack. Reuse `docs/swift-benchmark.md`,
  `docs/visual-qa.md`, `results/`, and existing scripts before writing new
  code. Do not re-run benchmarks unless the task asks.
- Prefer new timestamped files/directories over overwriting old artifacts; keep
  existing launchers/results intact unless explicitly asked.
- Do not leave hidden state: record launch config, model id, port, logs, and
  whether the server remains running in the final reply. If a server is left
  running for the user, say so explicitly (label/PID/port).
- Chat in Indonesian if the user writes Indonesian; write repository artifacts
  in English per the language rule.
