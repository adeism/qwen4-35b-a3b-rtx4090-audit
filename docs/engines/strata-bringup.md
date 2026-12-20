# Strata Bring-Up Playbook — Qwen4-35B-A3B on RTX 4090 (`sm_89`)

**Status:** **Supported natively — no engine patch required** for the tested
Qwen4-35B-A3B configs (Strata terminal 0.2.33 / q4-lite engine 0.1.83;
engine 0.1.74 also installed). This file records the existing setup and the
correctness checklist so future sessions can reproduce or re-bring-up the
stack without guessing.

For cross-engine comparisons see [comparison-matrix.md](comparison-matrix.md)
and the context standard in [AGENTS.md](../../AGENTS.md). Patch conventions
are in [patches/README.md](../../patches/README.md).

## 1. Upstream Blocker

**None for Qwen4-35B-A3B on the tested Strata versions.**
- Strata terminal 0.2.33 with `q4-lite` engine 0.1.83 runs `UD-IQ4_XS`,
  `UD-Q4_K_XL`, GSQ-RCO-Q4_K_S/Q3_K_XXS, and Swift `UkisAI-GSQ-RCO-IQ3_S`
  (with MTP) on the RTX 4090; DFlash2 was also tested on engine 0.1.83 (T4).
- `setup.py` 0.1.83 generated configs in the terminal folder; T5 notes the
  bundled Python lacked `pip`, so a local `.strata-pip.json` stamp was written
  to skip the pip step (setup workaround, not an engine patch).
- Engine 0.1.74 vs 0.1.83 trade-offs measured in T3: 0.1.83 improves IQ4_XS
  prefill +11-15% but lowers Q4_K_XL prefill -19-25% and costs +0.7-1.4 GB
  VRAM. Engine 0.1.74 remains installed (`strata components use 0.1.74` to
  switch back).

## 2. Pinned Base Commit and Toolchain

| Field | Value |
|---|---|
| Strata terminal / engine | Terminal 0.2.33, main engine 0.1.83 (q4-lite 0.1.74 still installed); `strata` CLI under `<STRATA_HOME>` |
| Target GPU architecture | `sm_89` (RTX 4090 24 GB, driver 616.92) |
| Repository / commit | `TBD (Pending Bring-Up)` — engine installed via official terminal/setup flow; upstream repo commit not recorded in this repo |
| Build system / compiler | Prebuilt official engine package for Windows CUDA 13; no local source compile in this audit |
| Python / runtime | Strata bundled Python (terminal 0.1.83) |
| Model inputs | Unsloth GGUF snapshot `85a51187d937d87d799be9a10fa30732ee31432c` (`UD-IQ4_XS`, `UD-Q4_K_XL`), `mmproj-F16.gguf`; GSQ-RCO packs via `setup.py` 0.1.83; Swift pack in `<STRATA_DATA_DIR>`; DFlash2 pack in `<STRATA_MODELS_DIR>\dflash2\` |
| Hardware state | RTX 4090, i9-13900K, 128 GB DDR5, Windows 11; state display/iGPU + RAM speed in any new report |

## 3. Minimal Patch and Build Commands

**Patch file:** none required (`-`). Official/released binaries + `setup.py`
config generation used for tested Qwen4 configs; see
[patches/README.md](../../patches/README.md).

**Launch/setup helpers (existing, CLI-compatible; portable config supported):**

```powershell
# Copy scripts/config.example.json to scripts/config.local.json first
.\strata-speed.ps1 -Run                                # baseline 128K IQ4_XS + MTP
.\strata-balanced.ps1 -Run                             # baseline 256K
.\strata-quality.ps1 -Run                              # baseline Q4_K_XL xhigh
.\scripts\swift\start_strata_swift.ps1 -Label swift-mtp-262k -MaxContext 262144 -Run
.\scripts\swift\start_strata_dflash2.ps1 -Label strata-dflash2-262k -MaxContext 262144 -Run
```

The root launchers delegate to `scripts/strata-profile.ps1`; Swift helpers
write derived configs under `logs/swift/` and verify engine draft lines + VRAM
readiness. Stop the Swift server by its PID file (`logs/swift/<label>.pid`)
and wait for port 18099 clear + idle VRAM before starting another engine.

## 4. Model Preparation and Conversion

- **Unsloth base GGUFs:** use the HF snapshot `85a51187...` containing
  `UD-IQ4_XS`, `UD-Q4_K_XL` and `mmproj-BF16.gguf` (902,822,144 bytes, sha256
  `db3ccef7...`; top-level `mmproj-F16.gguf` is 899,283,200 bytes). Shard-1
  hashes match Unsloth `3260a77d...` (grafted MTP `252c8a4e...`).
- **Strata packs:** official `setup.py` / `strata install` generated packs
  under `<STRATA_MODELS_DIR>` and `<STRATA_DATA_DIR>`; T5 generated GSQ-RCO packs with
  `setup.py 0.1.83` and `iq_pack.py --compat-bf16`.
- **Swift:** installed in `<STRATA_DATA_DIR>` via `setup.py` 0.1.83 from
  `ukisai/Swift-Qwen4-35B-A3B-GSQ-RCO-GGUF` revision `e7d39139...`; build
  `UkisAI-GSQ-RCO-IQ3_S` (3.50 bpw), pack
  `<STRATA_DATA_DIR>\packs\qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`.
- No conversion command is needed for reusing the installed configs; record
  pack/tokenizer paths in launch JSON.

## 5. Mandatory Correctness and Context Gate Checklist

- [x] **Chat template / identity sanity** — existing runs verified chat
  template/tool/vision paths; record observed identity reply verbatim (do not
  assume a specific model name).
- [x] **Reasoning probe** — `17×23 = 391` (Qwen4 reasoning A/B: `off` 4/6 on
  six-problem but `391` probe works; `high`/`xhigh` six-problem 6/6; Swift
  six-problem 6/6 with 1,399 reasoning tokens).
- [x] **Strict JSON + code execution** — strict JSON valid and `is_prime` 6/6
  in baseline/T-series; Swift suite Tests A-E passed.
- [x] **3-depth multi-needle / calibrated context sweep** — new harness
  `scripts/run_context_sweep.py`; live Swift run results recorded in
  `results/qwen4-2026-12/strata-swift/context-sweep/` and
  [comparison-matrix.md §3](comparison-matrix.md#3-cross-engine-context-curve-comparison-4k---256k).
- [x] **Throughput & VRAM logged** — raw JSON/CSV under `results/` and
  `results/swift-2026-12/`; new harness outputs saved under
  `results/qwen4-2026-12/<engine>/`.
- [ ] **Re-verify after any engine/config/pack change** (new context cap,
  KV type, drafter, or vision mix): run both new harnesses and record actual
  prompt tokens, fill ratio, VRAM and pass/fail before updating the matrix.
