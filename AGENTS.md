# AGENTS.md — repository and workspace guide

## Purpose

This repository is the local audit of **Qwen4-35B-A3B** on one **RTX 4090
24 GB** (Windows 11, driver 616.92, i9-13900K 24C/32T, 128 GB DDR5, Intel UHD
770 iGPU present). It records measured benchmark results, engine/quant/config
comparisons, Swift-Qwen4-35B-A3B follow-ups, reproducible scripts, and caveats.
Every number in the docs was measured on this machine unless explicitly cited
as upstream; conclusions must stay tied to logs and raw JSON.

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
- **Strata:** terminal **0.2.33**, main `strata` engine **0.1.83**
  (`C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\...`); engine 0.1.74 is
  still installed (`strata components use 0.1.74` switches back). Launch server
  with `C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\python\python.exe`
  and `serve\server.py --engine strata --config <json> --port <port>`.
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

- `README.md` — main audit summary, historic baselines, T1–T6 update (at top).
  `REPORT.md`, `COMPARISONS.md`, `PROFILES.md`,
  `MTP-AND-BASALT-2026-12-08.md` hold baseline material.
- `T1-*.md` … `T6-*.md` — follow-up audit reports (llama.cpp b13029 vs
  b13400, DFlash2 in llama.cpp, Strata 0.1.83 re-baseline, Strata DFlash2 vs
  MTP, GSQ-RCO Q4_K_S/Q3_K_XXS, Basalt v0.3.3 vs v0.3.12).
- `ADDITIONAL-TESTING-2026-12-17.md` — upstream snapshot and backlog T1–T12
  (T1–T6 done; T7–T12 open).
- `SWIFT-BENCHMARK-2026-12.md` — Swift vs base Qwen4 multi-agent benchmark
  (Tests A–E, best per-use-case recommendations, caveats).
- `VISUAL-QA-2026-12.md` — 2-round autonomous visual QA loop (Three.js page,
  Playwright screenshots, local vision evaluation, metrics).
- `results/` — raw per-run/aggregate JSON (263+ files); `results/swift-2026-12/`
  holds Swift/base benchmark JSON and CSV (`strata-0.1.83-dflash2-*`,
  `swift-gsq-rco-iq3_s-mtp-*`). Never overwrite/delete old results; add new
  timestamped descriptive files.
- `scripts/` — baseline benchmark clients/helpers (`bench-strata.py`,
  `real-test.py`, `t5-reasoning.py`, `sample-resources.ps1`, etc.).
- `scripts/swift/` — new Swift suite: `bench_swift_suite.py` (Tests A–E),
  `start_strata_swift.ps1` (Swift MTP), `start_strata_dflash2.ps1` (base
  UD-IQ4_XS + DFlash2), `visual_qa_eval.py` (image QA client).
- `visual-qa/` — `round1.html`, `round2.html`, `vendor/three.min.js` (r128),
  `round1.png`/`round2.png`, vision/shot JSONs, `results.json`.
- `logs/swift/` (gitignored) — generated configs, server/engine logs, PID files,
  install log, console logs.
- Root `run-*.ps1` / `strata-*.ps1` — user-facing baseline launchers; all are
  **dry run by default** and start only with `-Run`.
- `llama-server-help.txt`, `model-meta.json` — raw evidence.

## Current recommendations / quick results

- **Primary daily/local choice for long context and multi-agent work:** Swift
  `UkisAI-GSQ-RCO-IQ3_S` + native MTP on Strata 0.1.83 (`reasoning_effort` per
  need; peak VRAM 19.1–19.7 GiB, ~4.7 GiB less than base; 10-turn cache hit
  90.3%, median TTFT 1.69–1.71 s; 6-problem 6/6 with 1,399 reasoning tokens vs
  1,732 base and 1,783 README baseline; 350K/450K four-needle 4/4 with prefill
  5,620–6,263 tok/s).
- **Structured JSON/code bursts ≤256K when raw decode matters:** base
  `UD-IQ4_XS` + DFlash2 at 23.8 GiB peak; JSON/code decode ~10–15% faster than
  Swift; long-context 524K was ~1,000 tok/s prefill with base (near-full VRAM).
- **Basalt v0.3.12** on the RadixArk NVFP4 pack is validated by T6; needs the
  whole GPU, so only one engine (Strata or Basalt) at a time.
- All Swift-vs-base figures are **cross-config** (different quant, drafter,
  kv-resident), not a pure A/B; see `SWIFT-BENCHMARK-2026-12.md`.
- 512K / 350K–450K is outside Qwen's documented reasoning envelope; treat
  Test E as feasibility, not a production profile.

## OpenCode integration

- Config is **JSONC with comments** at
  `C:\Users\MSI\.config\opencode\opencode.jsonc`; back it up before edits
  (existing backup pattern: `.bak-...`). `.json` is loaded too; both merge.
- Active local options in the model picker (`opencode models`):
  - `strata-qwen4/qwen4-swift-iq3s-262k` → modelID
    `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`, 262,144 context, 32,768 output,
    vision/tools, `reasoningField: reasoning_content`, default
    `reasoning_effort: high` + budget 8192, variants `#off/#low/#high/#xhigh`.
  - `strata-qwen4/qwen4-iq4xs-262k` and `strata-qwen4/qwen4-q4kxl-262k`
    (base packs; require launching the matching Strata config).
  - `basalt-qwen4/qwen4-basalt-coding` and `qwen4-basalt-fast` (port 18098;
    requires Basalt running).
- **Removed** from OpenCode: the legacy **`local-router` provider** (LiteLLM
  port 1919 and its 43 dead local model entries) and the dead
  `strata-qwen4/qwen4-abliterated` option (missing pack/tokenizer). Do not
  re-add dead local models; remove/disable others only after verifying files or
  endpoint.
- OpenCode model options are static; matching local server must be running.
  Strata providers use `http://127.0.0.1:18099/v1`, `apiKey: local`. Only one
  model at a time on :18099. Do not change the default
  `model` (`opencode-go/deepseek-v4.1-flash`) unless asked.
- Validate config edits with:
  - `opencode debug config` (must exit 0; effective config path should appear)
  - `opencode models` (Swift listed, `local-router` absent)
  - `opencode reload` (updates background service; prints `Configuration reloaded`)
  - End-to-end smoke: start Swift server, then
    `opencode run --standalone --auto -m strata-qwen4/qwen4-swift-iq3s-262k "Reply with exactly: OK"`.
    PowerShell may surface ANSI output from `opencode.cmd` as a
    `NativeCommandError` stream; check exit code and actual response text.
  - Variant syntax example: `-m strata-qwen4/qwen4-swift-iq3s-262k#off`.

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
  re-discovering the stack. Reuse `SWIFT-BENCHMARK-2026-12.md`,
  `VISUAL-QA-2026-12.md`, `results/`, and existing scripts before writing new
  code. Do not re-run benchmarks unless the task asks.
- Prefer new timestamped files/directories over overwriting old artifacts; keep
  existing launchers/results intact unless explicitly asked.
- Do not leave hidden state: record launch config, model id, port, logs, and
  whether the server remains running in the final reply. If a server is left
  running for the user, say so explicitly (label/PID/port).
- Chat in Indonesian if the user writes Indonesian; write repository artifacts
  in English per the language rule.
