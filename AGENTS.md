# AGENTS.md — repository guide

## Purpose

This repository is a local audit of **Qwen4-35B-A3B** on one **RTX 4090
24 GB** (Windows 11, driver 616.92, i9-13900K 24C/32T, 128 GB DDR5-5200,
display on the Intel UHD 770 iGPU). It records measured benchmark results,
engine/quant/config comparisons, reproducible benchmark scripts, and caveats.
Every number in the docs was measured on this machine unless explicitly cited
as upstream; conclusions must stay tied to the logs and raw JSON.

## Language rule

**All tracked repository content must be in English**: Markdown docs, reports,
scripts, comments, user-facing script strings, and JSON keys/text. When
translating existing Indonesian content, preserve every measured number,
table, link, artifact path, and caveat. Use English number formatting in prose
(decimal point, e.g. `263.0`, `23,804 MiB`).

## Hardware and software context (as of 2026-12-19)

- **llama.cpp:** Unsloth build b13029 at
  `C:\Users\MSI\.unsloth\llama.cpp\build\bin\Release\llama-server.exe`
  (1.1.1-dev) and upstream build b13400 at
  `C:\Users\MSI\qwen4-a3b-bench\llama-b13400\llama-server.exe` (v1.2.0).
- **Strata:** terminal 0.2.33 with main engine 0.1.83 (Qwen4 runs on the main
  `strata` engine); engine 0.1.74 remains installed and can be selected with
  `strata components use 0.1.74`.
- **Basalt-RTX40:** v0.3.3 and v0.3.12 binaries under `D:\basalt-rtx40\`.
- **Models/packs live outside the repo** (never commit or delete them):
  `C:\Users\MSI\qwen4-a3b-bench\`, `C:\StrataModels\`, `D:\StrataModels\`,
  `D:\basalt-rtx40\models\`, and Strata configs/logs under
  `D:\Github\qwen3.8\Strata\`. `logs/` in this repo is gitignored; raw server
  and engine logs stay local.

## Repository layout

- `README.md` — main audit summary, historic baselines, and 2026-12-17/19
  update (T1–T6). `REPORT.md`, `COMPARISONS.md`, `PROFILES.md`,
  `MTP-AND-BASALT-2026-12-08.md` hold the detailed baseline material.
- `T1-*.md` … `T6-*.md` — follow-up audit reports (method, raw data, log
  evidence, limitations, conclusions, artifacts).
- `ADDITIONAL-TESTING-2026-12-17.md` — upstream snapshot and backlog T1–T12
  (T1–T6 done; T7–T12 open).
- `results/` — raw per-run and aggregate JSON for every benchmark. Do not
  rewrite measured values or delete old results; add new descriptive files.
- `scripts/` — benchmark clients, launch/config helpers, aggregators, and
  per-test scripts (`t4-*`, `t5-*`, `t6-*`, `retest-*`, etc.).
- Root `run-*.ps1` / `strata-*.ps1` — user-facing launchers; every launcher is
  a **dry run by default** and starts a server only with `-Run`.
- `llama-server-help.txt`, `model-meta.json` — raw evidence (help output,
  parsed GGUF metadata).

## Benchmark protocol (mandatory for new measurements)

1. **One server at a time.** Check the target port is free, stop leftover
   servers/engines first, and stop newly started servers/engines afterwards.
   Verify idle VRAM with `nvidia-smi` returns below 2,000 MiB and record it.
   Do not start servers or run benchmarks unless the task asks for it.
2. **Controlled A/B.** Change one variable at a time where possible. Keep
   prompt builder, sampling, server flags, and machine identical across arms.
   Never compare across different methods as if they were a direct A/B; label
   cross-method or cross-pack numbers as indicative only.
3. **Throughput cells:** 368 output tokens, `cache_prompt:false`,
   `ignore_eos:true` (unless the test is explicitly a smoke/identity check),
   a unique random hex nonce at the start of each prompt, and explicit
   sampling parameters in the request payload. Record prompt tokens,
   completion tokens, and whether a run stopped early or was excluded as an
   anomaly.
4. **Readiness:** wait for an explicit server log readiness line (e.g.
   `weights loaded`, `session is up`) **and** a VRAM threshold where used
   (Basalt T6: ≥ 15,000 MiB, then a 2 s pause). Do not use `/v1/models` as a
   readiness signal — it can answer before weights/drafter/table are loaded.
5. **Cross-check with engine logs.** Verify prefill, decode, draft acceptance
   (`drafts accepted a of b`), expert-cache hit vs prompt cache (`0 reused`),
   KV streaming/residency, and placement (`cuda0=`, `CUDA_Host`, `CPU`).
   Confirm the intended path actually ran: e.g. for Strata DFlash2 check
   `DFlash2 drafter on ... no MTP layer is loaded`; for Basalt confirm
   `basalt mtp: draft layer loaded`; for llama.cpp check `--list-devices`
   shows CUDA0. The GPU runtime needs the CUDA 13 PATH from Unsloth's torch
   package; otherwise llama-server silently falls back to CPU.
6. **Measure acceptance per draft position**, not just tok/s, especially for
   MTP/DFlash2 comparisons. Record acceptance as `accepted / offered`.
7. **VRAM:** sample `nvidia-smi --query-gpu=memory.used` after load, before
   and after each generate, and at idle. Report whether figures are
   post-generate observations versus time-series averages.
8. **Noise rule:** differences below **5%** are treated as noise. A single
   368-token sample per cell is not proof; mark single-sample rows and avoid
   over-reading them. Report ranges, SD, or Welch t (n≥3) as indication, not
   as a standalone claim. If a result falls below the 5% threshold, say so
   explicitly (e.g. T4 256K full-368 subset +4.9%).
9. **Keep log evidence and artifacts:** summarize raw runs in `results/`,
   keep raw per-arm JSON, and cite exact log file paths/lines in reports.
10. **Do not modify measured artifacts to match prose.** If a correction is
    needed, update the report, aggregate JSON, and README consistently and
    state what changed.

## Report and script conventions

- Reports: `T{n}-<NAME>-<date>.md`; include provenance/versions, method,
  results tables (mean/range/raw runs), engine-log evidence,
  quality/identity checks when performed, limitations, conclusions, and
  artifact paths.
- Scripts:
  - PowerShell: `$ErrorActionPreference = 'Stop'`, dry run by default, `-Run`
    to execute, refuse if the port is busy, reuse `scripts\launch-profile.ps1`
    or `scripts\strata-profile.ps1` where applicable.
  - Verify flags against `llama-server --help` / `strata install --help`
    before use; document breaking changes (e.g. `--moe-cache-mib auto` is
    rejected by llama.cpp b13400; pass an explicit value).
  - Python benchmark clients live in `scripts/` and write JSON results to
    `results/`. Keep stdout/log parsing deterministic and record the exact
    command/config used.
  - When translating or formatting scripts, change only comments and
    user-facing strings; do not alter logic, parameters, or parsed keys.

## Pre-commit checks

1. Parse every `results/*.json` file (valid JSON, keys intact).
2. Parse modified PowerShell files with PowerShell's parser
   (`[System.Management.Automation.Language.Parser]::ParseFile(...)`) to catch
   syntax errors.
3. Scan tracked files (`.md`, `.ps1`, `.py`, `.json`, `.csv`, `.txt`) for
   residual Indonesian words; all tracked prose/comments/strings must be
   English.
4. Run `git diff --check` for whitespace/conflict issues, and confirm no
   models, packs, `logs/`, or other gitignored artifacts are staged.
5. Confirm `git status` shows only intended changes, commit on `main`, and
   push to `origin main`; verify the pushed hash with `git ls-remote`.

## Git

- Branch: `main`. Remote: `origin`
  (`https://github.com/adeism/qwen4-35b-a3b-rtx4090-audit.git`).
- **Always use the GitHub account `adeism` for this repo.** A repo-local
  credential helper (`.git/gh-adeism-credential.ps1`, wired through the
  repo-local `credential.https://github.com.helper` config) requests a token
  with `gh auth token --user adeism`. This keeps pushes authenticated as
  `adeism` even when the global active `gh` account is different; do not
  switch or rely on the global active account for this repository.
- Commit messages in English, concise and descriptive.
- Do not force-push or rewrite published history.
- Do not restart/stop the user's unrelated processes or modify VRAM/system
  settings outside the requested task.
