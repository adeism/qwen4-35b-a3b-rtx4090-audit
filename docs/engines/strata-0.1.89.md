# T14 - Strata 0.2.37 / Qwen4 engine 0.1.89 re-baseline, 2026-12-22

Strata was updated on this machine from 0.2.33 / Qwen4 engine 0.1.83 to
**0.2.37 / Control 0.1.89 / Qwen4 engine 0.1.89**. The same audit cells were
re-measured on engine 0.1.89: DFlash2 vs MTP across `UD-IQ4_XS`, `UD-Q4_K_XL`
and `GSQ-RCO-Q4_K_S` at 128K/256K, plus the Swift IQ3_S + MTP correctness gate
and calibrated 4K-256K context sweep.

**Summary:** engine 0.1.89 raises prefill on every tested quant/cell
(+5.4% to +10.5% vs 0.1.83 baseline where comparable) and keeps MTP decode at
about the same level (IQ4_XS +6.2% @128K, others -12.1% to +1.2% with large
run variance). DFlash2 remains faster than MTP on `UD-Q4_K_XL` and on IQ4_XS
at 128K, is on par at 256K, and is on par with MTP on GSQ-RCO-Q4_K_S. On the
Swift stack, prefill rises +3.7% to +10.9% at 64K-256K (the 32K prefill
outlier of 0.1.83 disappears), warm-append TTFT collapses to 0.50-3.52 s, and
decode is lower than 0.1.83 (single gate 296.9 vs 328.5 tok/s, filled-context
decode -4.7% to -17.0%). Native `/tokenize` is now available, so all seven
sweep tiers calibrated via `tokenize_endpoint` on the first attempt.

## Update performed

| Step | Result |
|---|---|
| Backup before update | `logs/configs/backup-strata-0.2.33-20261222/` (21 config/state files) |
| `strata update --check` with default feed | feed sequence **162 / v0.2.36** (stale; offered Control 0.1.87 and Qwen4 0.1.84) |
| `strata update --feed https://github.com/Niko1221/Strata/releases/download/v0.2.37/strata-feed.json --yes` | feed sequence **163**; Qwen4 engine **0.1.83 -> 0.1.89** (562 MB, verified/test-started), Control **0.1.83 -> 0.1.89** |
| Second `strata update --feed ... --yes` | "up to date" for Qwen4 0.1.89, NemoChonk 0.1.88, Control 0.1.89 |
| Version after update | `strata 0.2.37 (build 0.1.89; python ... components\control\0.1.89\python\python.exe)` |
| Installed Qwen4 engines | `0.1.89` (in use, newest) and `0.1.83` retained; engine 0.1.89 `BUILD.json` commit `eeafb7efee3c`, CUDA 13.0, archs 75/86/89/120 |
| Control folder | `%LOCALAPPDATA%\Strata\components\control\0.1.89` (terminal `0.1.83` junction remains on disk) |
| Update logs | `logs/strata-update-20261222-check1.txt`, `...-pass1.txt`, `...-pass2.txt`, `...-before-engines.txt`, `...-after-engines.txt` |

The desktop app itself was not updated (`strata update` updated Terminal
Control and the engine; the repo serves via `serve\server.py`). The running
NemoChonk `:18096` server from the sibling audit was stopped with user
approval before testing and was **not** restarted; see
`logs/nemochonk-stop-20261222.txt`. GPU idle after stopping it was
1,181 MiB used / 22,958 MiB free.

Machine state: RTX 4090 24,564 MiB, display on the RTX 4090, DDR5-4000
(`AGENTS.md` 2026-12-19 state; not changed by this run). Idle VRAM before
runs was 889-1,221 MiB.

## Method

- **Engine:** Strata 0.2.37 Control 0.1.89 python/server at
  `C:\Users\MSI\AppData\Local\Strata\components\control\0.1.89\...`, Qwen4
  engine `...\components\shapes\q4_lite\engine\0.1.89-windows-x86_64-cuda-cuda13\strata.exe`
  (vision `strata-vision.exe` 0.1.89).
- **Matrix (36 runs):** 3 quants x 2 cells x 2 arms x 3 runs:
  - `UD-IQ4_XS` (`qwen4-35b-a3b-ud-iq4_xs`), base configs derived from
    `logs/configs/t4r2-iq4xs-mtp-{128k,256k}.json` (effort off, thinking on);
  - `UD-Q4_K_XL` (`qwen4-35b-a3b-ud-q4_k_xl`), base configs from
    `logs/configs/s{128,256}-q4kxl-int8-mtpon.json` (effort high, thinking on);
  - `GSQ-RCO-Q4_K_S` (`qwen4-35b-a3b-gsq-rco-q4_k_s`), base config
    `logs/configs/t5-q4ks-128k.json` with `--max-context` changed to 131072 or
    262144 (thinking off, effort off).
  - Cell 128K = max-context 131072, target 615,000 chars (~119.9K tokens);
    cell 256K = max-context 262144, target 1,200,000 chars (~233.8K tokens).
  - Arms: `drafting: "dflash2"` vs `drafting: "off"` with `qwen4_mtp_mode:
    "on"`, `qwen4_mtp_spec: 3`.
  - Common flags kept from the base configs: `--kv int8 --kv-resident 65536
    --prefill 4096 --expert-cache auto --vram-reserve-mib 512 --vision`.
- **Prompt/sampling:** `scripts/bench-strata.py` handbook prompt (same builder
  as T3/T4/T5), unique 12-hex nonce per run, prose question "Ignore the
  handbook. Write roughly 350 words of continuous prose about scheduling long
  prompts on a single GPU. Keep writing.", `max_tokens=368`; all 36 runs
  produced 368 completion tokens, engine logs show `0 reused`.
- **Readiness/teardown:** wait for server log `ready: http://127.0.0.1:18099/v1`,
  engine log `session is up (engine 0.1.89)` + `free with everything loaded`,
  drafter evidence (`DFlash2 drafter on` + `no MTP layer is loaded`, or
  `draft layer loaded`), VRAM >= 15,000 MiB, then 2 s pause. Server and engine
  are stopped between arms and VRAM waits for idle.
- **Swift stack:** `scripts/swift/t14-swift-0.1.89.ps1` starts Swift IQ3_S +
  MTP (`--max-context 262144`, `--kv int8 --kv-resident 32768`, effort off,
  thinking on, vision on) and runs `scripts/run_cross_engine_eval.py` and
  `scripts/run_context_sweep.py --full-ladder` with temperature 0.7, top_p
  0.9, top_k 0.
- **Noise rule:** differences below 5% are treated as noise; n=3 per cell/arm
  is indicative, not proof.

## Matrix results (mean of 3 runs; tok/s unless noted)

Denote `D` = DFlash2, `M` = MTP. VRAM is post-generate observations; load
VRAM is the value after readiness (mean range across runs).

| Quant | Cell | Arm | Prefill (range) | Decode (range) | VRAM post mean MiB | VRAM load mean MiB | Acceptance |
|---|---|---:|---|---|---:|---:|---|
| IQ4_XS | 128K | D | 8,795.5 (8,691.3-8,982.7) | 257.0 (251.4-261.8) | 22,949 | 22,920 | 514/936 = 54.9% |
| IQ4_XS | 128K | M | 8,635.6 (8,467.5-8,893.5) | 232.1 (217.0-255.8) | 23,469 | 23,433 | 499/851 = 58.6% |
| IQ4_XS | 256K | D | 7,900.0 (7,794.1-8,080.0) | 230.0 (219.9-242.4) | 23,152 | 23,136 | 507/925 = 54.8% |
| IQ4_XS | 256K | M | 7,704.2 (7,422.9-7,993.2) | 219.8 (212.6-230.0) | 23,671 | 23,640 | 538/820 = 65.6% |
| Q4_K_XL | 128K | D | 6,529.7 (6,060.9-6,933.1) | 208.3 (192.8-221.0) | 23,606 | 23,594 | 458/756 = 60.6% |
| Q4_K_XL | 128K | M | 5,904.9 (5,506.7-6,526.5) | 169.6 (103.3-232.1) | 23,651 | 23,465 | 467/689 = 67.8% |
| Q4_K_XL | 256K | D | 5,885.8 (5,738.0-6,007.7) | 188.5 (174.1-203.9) | 23,556 | 23,548 | 580/931 = 62.3% |
| Q4_K_XL | 256K | M | 5,580.5 (5,401.6-5,826.5) | 171.8 (169.8-175.7) | 23,494 | 23,558 | 574/842 = 68.2% |
| GSQ-Q4_K_S | 128K | D | 8,284.7 (8,134.7-8,477.8) | 240.8 (236.4-246.6) | 22,471 | 22,454 | 499/912 = 54.7% |
| GSQ-Q4_K_S | 128K | M | 8,058.5 (8,029.5-8,094.4) | 241.4 (239.0-242.7) | 22,779 | 22,759 | 506/821 = 61.6% |
| GSQ-Q4_K_S | 256K | D | 7,312.4 (7,153.6-7,401.7) | 222.4 (218.7-224.6) | 22,693 | 22,651 | 503/900 = 55.9% |
| GSQ-Q4_K_S | 256K | M | 7,383.8 (7,289.0-7,490.4) | 215.5 (191.7-228.2) | 23,007 | 22,992 | 504/816 = 61.8% |

Prompt tokens: 119,926-119,930 (128K cells), 233,814-233,818 (256K cells);
all completion tokens = 368.

### DFlash2 vs MTP on engine 0.1.89

| Quant | Cell | Prefill delta | Decode delta | VRAM post delta | Reading |
|---|---|---:|---:|---:|---|
| IQ4_XS | 128K | +1.9% (noise) | **+10.7%** | -520 MiB | DFlash2 wins decode; lower VRAM |
| IQ4_XS | 256K | +2.5% (noise) | +4.7% (below 5% noise) | -518 MiB | on par / tendency DFlash2 |
| Q4_K_XL | 128K | **+10.6%** | **+22.8%** | -44 MiB | DFlash2 clear win on this quant; MTP had a 103.3 tok/s outlier |
| Q4_K_XL | 256K | +5.5% | **+9.7%** | +62 MiB | DFlash2 wins decode |
| GSQ-Q4_K_S | 128K | +2.8% (noise) | -0.2% (noise) | -308 MiB | parity; DFlash2 uses less VRAM |
| GSQ-Q4_K_S | 256K | -1.0% (noise) | +3.2% (noise) | -314 MiB | parity; DFlash2 uses less VRAM |

At 128K IQ4_XS the DFlash2 decode gain is smaller than T4 on 0.1.83
(+20.3%) because MTP improved on 0.1.89 (232.1 vs 218.6) while DFlash2 decode
was 257.0 vs 263.0 (-2.3%, below noise) and prefill rose +7.0%. For
Q4_K_XL, DFlash2 is now clearly ahead of MTP at both context tiers. For
GSQ-RCO-Q4_K_S, the two drafters are within noise at both tiers; DFlash2
saves ~0.3 GiB VRAM.

### Versus the 0.1.83 baselines (directional; historical T3/T4/T5)

| Quant | Cell | Arm | 0.1.83 baseline prefill/decode | 0.1.89 prefill/decode | Prefill delta | Decode delta |
|---|---|---|---:|---:|---:|---:|
| IQ4_XS | 128K | D | 8,219.4 / 263.0 (T4) | 8,795.5 / 257.0 | +7.0% | -2.3% (noise) |
| IQ4_XS | 128K | M | 7,860.5 / 218.6 (T4) | 8,635.6 / 232.1 | +9.9% | +6.2% |
| IQ4_XS | 256K | D | 7,234.4 / 238.4 (T4) | 7,900.0 / 230.0 | +9.2% | -3.5% (noise) |
| IQ4_XS | 256K | M | 7,240.6 / 222.1 (T4) | 7,704.2 / 219.8 | +6.4% | -1.1% (noise) |
| Q4_K_XL | 128K | M | 5,345.1 / 193.0 (T3) | 5,904.9 / 169.6 | +10.5% | -12.1% |
| Q4_K_XL | 256K | M | 5,294.2 / 169.8 (T3) | 5,580.5 / 171.8 | +5.4% | +1.2% (noise) |
| GSQ-Q4_K_S | 128K | M | 7,454.8 / 242.7 (T5) | 8,058.5 / 241.4 | +8.1% | -0.5% (noise) |
| GSQ-Q4_K_S | 256K | M | 6,871.9 / 222.2 (T5) | 7,383.8 / 215.5 | +7.4% | -3.0% (noise) |

No 0.1.83 baseline existed for Q4_K_XL/GSQ DFlash2; their direct comparator
is the MTP arm in the table above. T3/T4/T5 measured with different run
counts/passes; treat these deltas as directional.

## Swift IQ3_S + MTP (engine 0.1.89)

### Correctness gate (`run_cross_engine_eval.py`)

**All checks passed:** identity `I am Qwen, a large language model developed
by Alibaba Group.`; `17x23 = 391`; strict JSON valid; `is_prime` 6/6; decode
3 x 1024 tokens = **303.5 / 290.7 / 296.6 tok/s** (mean **296.93**, wall
3.50-3.67 s). On 0.1.83 (2026-12-20) the same gate measured 322.5 / 331.9 /
331.2 (mean 328.5) and all checks passed; the 0.1.89 decode gate is **-9.6%**
lower. Raw:
`results/qwen4-2026-12/strata-0.1.89/strata-swift/cross-engine-eval-strata-swift-0.1.89-20261222-081030.json`.

### Calibrated full ladder 4K-256K (`run_context_sweep.py`)

All 7/7 tiers `OK`, 3-depth needle 10%/50%/90% **all PASS**, calibration
method `tokenize_endpoint` on attempt 1 at every tier (native `/tokenize` and
`/v1/tokenize` both returned HTTP 200 in smoke), prompt/completion tokens and
`0 reused` cold prefill confirmed.

| Tier | Actual prompt tok | Fill | Cold prefill tok/s | Cold TTFT s | Filled decode tok/s | Warm append TTFT s | Warm decode tok/s | VRAM peak / min free MiB | Needles |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| 4K (4,096) | 2,076 | 50.68% (capped) | 4,967.7 | 0.44 | 287.1 | 0.50 | 400.2 | 20,263 / 3,876 | all3 PASS |
| 16K (16,384) | 14,435 | 88.10% (capped) | 8,595.3 | 1.72 | 273.6 | 1.86 | 373.7 | 20,266 / 3,873 | all3 PASS |
| 32K (32,768) | 30,154 | 92.02% | 8,597.7 | 3.52 | 265.8 | 1.75 | 380.1 | 20,267 / 3,872 | all3 PASS |
| 64K (65,536) | 60,064 | 91.65% | 8,847.4 | 6.83 | 296.7 | 1.78 | 368.2 | 20,267 / 3,872 | all3 PASS |
| 128K (131,072) | 120,005 | 91.56% | 8,579.4 | 14.06 | 248.7 | 1.67 | 284.5 | 20,295 / 3,844 | all3 PASS |
| 192K (196,608) | 179,940 | 91.52% | 8,316.8 | 21.77 | 259.4 | 3.52 | 337.3 | 20,276 / 3,863 | all3 PASS |
| 256K/262K (262,144) | 239,551 | 91.38% | 7,700.6 | 31.25 | 237.0 | 3.25 | 316.4 | 20,276 / 3,863 | all3 PASS |

Comparison with the 2026-12-20 0.1.83 live sweep (same machine state, same
prompt format; 0.1.83 used `usage_fallback` calibration):

- Cold prefill: 4K +1.9%; 16K +3.8%; 32K now **8,597.7 vs 2,239.0** (the
  previous single-tier dip is gone); 64K +3.7%; 128K +7.4%; 192K +10.9%;
  256K +7.9%.
- Filled-context decode: 287.1 vs 327.3 (-12.3%); 273.6 vs 319.1 (-14.3%);
  265.8 vs 320.1 (-17.0%); 296.7 vs 311.5 (-4.7%); 248.7 vs 279.2 (-10.9%);
  259.4 vs 275.5 (-5.8%); 237.0 vs 268.1 (-11.6%).
- Warm append TTFT: 0.50 / 1.86 / 1.75 / 1.78 / 1.67 / 3.52 / 3.25 s vs
  13.73 / 1.98 / 1.81 / 1.75 / 1.81 / 4.28 / 17.20 s on 0.1.83. Warm decode:
  400.2 / 373.7 / 380.1 / 368.2 / 284.5 / 337.3 / 316.4 vs 419.7 / 394.7 /
  391.5 / 378.9 / 299.5 / 331.2 / 319.1 tok/s.
- VRAM peak 20,295 MiB (min free 3,844) vs 18,195 MiB (min free 5,944) on
  0.1.83. After ready the server showed 18,514 MiB used; it grew to ~20.2 GiB
  as the first requests filled caches/workspace. Still ~3.8 GiB free.

## Engine log evidence

Engine logs under `logs/t14-*-*.engine.log` and
`logs/swift/t14-swift-mtp-262k-engine.log` confirm the intended paths:

- `engine started: ...\components\shapes\q4_lite\engine\0.1.89-windows-x86_64-cuda-cuda13\strata.exe ...`
- MTP arms: `strata mtp: draft layer loaded (native Q8_0/Q8_0), 926 MiB of VRAM`
  for IQ4_XS; `native Q4_K/Q4_K), 542 MiB of VRAM` for GSQ-RCO and Swift.
- DFlash2 arms: `strata dflash2: selector codebooks: Q4_0 rows ...`,
  `strata serve: DFlash2 drafter on (...\qwen4-35b-a3b-dflash2.q4_0-selq4.pack,
  graphs captured in 5 ms); windows up to 8 tokens; no MTP layer is loaded
  (--draft-fallback none)`. On this Qwen4 GGUF path engine 0.1.89 still used
  the Q4_0-selector `selq4` pack (331 MiB drafter), not a BF16 selector pack.
- Every run line includes `= 0 reused`, `drafts accepted A of B` and
  `strata generate: session is up (engine 0.1.89)`.

## Conclusions T14

1. **Engine 0.1.89 is a prefill upgrade, not a universal decode upgrade.**
   Matrix prefill rises 5-11% vs 0.1.83 on the comparable MTP arms; decode is
   flat to lower except IQ4_XS MTP at 128K (+6.2%). Swift prefill rises
   3.7-10.9% at 64K-256K and the 0.1.83 32K dip is gone, while Swift decode is
   lower than 0.1.83.
2. **DFlash2 stays the decode choice on IQ4_XS 128K and Q4_K_XL**, with the
   clearest win on Q4_K_XL (+22.8% at 128K, +9.7% at 256K). On IQ4_XS 256K
   and on both GSQ-RCO-Q4_K_S tiers DFlash2 vs MTP is within noise; DFlash2
   still saves ~0.3-0.5 GiB VRAM there. On 0.1.89 IQ4_XS 128K the DFlash2
   decode edge shrinks to +10.7% because MTP improved.
3. **Swift's 0.1.83 decode advantage did not carry over.** Re-check before
   making decode-throughput claims for the daily Swift stack; prefill is
   better and native `/tokenize` calibration works. The 3-run gate is a
   single-sample indicator; sweep filled-context decode is consistently lower
   at every tier.
4. **VRAM/footprint changes:** matrix VRAM is equal or lower on 0.1.89
   (IQ4_XS -0.4 to -0.5 GiB, GSQ DFlash2 ~-0.3 GiB, Q4_K_XL about the same),
   but the Swift context sweep peaks at ~20.3 GiB used / 3.8 GiB free vs
   18.2 GiB / 5.9 GiB free on 0.1.83 (+2.1 GiB). Keep the 512 MiB reserve and
   monitor Swift headroom before enabling long extra features.
5. **Recommended next actions:** before adopting 0.1.89 as the new default,
   repeat the Swift decode comparison with a larger sample and check greedy
   parity on 0.1.89 (not repeated here); test T8 KV formats (`fp8`, `k8v4`,
   `q4_0`), T11 concurrency and T9 MTP-head variants on 0.1.89; update
   Basalt v0.3.16 and llama.cpp b13586 separately (not downloaded/tested in
   this run). Keep engine 0.1.83 installed as the rollback comparator.

## Limitations

- n=3 per cell/arm, single machine and one time window; noise threshold 5%.
  Q4_K_XL MTP 128K has a large low decode outlier (103.3 tok/s) and high
  run-to-run spread; mean is reported as measured.
- Historic 0.1.83 baselines differ slightly in run counts and arms; deltas
  are directional, not a controlled same-day A/B with engine 0.1.83.
- Swift decode difference (0.1.89 lower) is based on one eval gate (3 runs of
  1024 tokens) and one sweep pass; cause not isolated. Sweep calibration
  method changed from `usage_fallback` to native `/tokenize`, so prompt token
  counts differ by a few tokens per tier (targets are the same).
- Greedy parity (DFlash2 vs MTP) was verified on 0.1.83 in T4, not repeated
  on 0.1.89. Vision was on in all matrix and Swift cells; one image QA pass
  was not repeated.
- Update feed default still pointed at sequence 162/v0.2.36 at check time;
  explicit `--feed` v0.2.37 sequence 163 was required. The desktop app was
  not updated.

## Artifacts

- Aggregate: `results/qwen4-2026-12/t14-strata-0.1.89-2026-12-22.json`
- Matrix summary: `results/qwen4-2026-12/t14-summary.json`
- Per-run JSONs (36): `results/qwen4-2026-12/t14-<quant>-<arm>-<cell>-run<N>.json`
- Pilot smoke: `results/qwen4-2026-12/t14smoke-summary.json`,
  `results/qwen4-2026-12/t14smoke-iq4xs-dflash2-128k-run1.json`
- Swift eval: `results/qwen4-2026-12/strata-0.1.89/strata-swift/cross-engine-eval-strata-swift-0.1.89-20261222-081030.json`
- Swift sweep: `results/qwen4-2026-12/strata-0.1.89/strata-swift/context-sweep/context-sweep-20261222-081042.json` (+ `.md`)
- Swift launch/log copies: `results/qwen4-2026-12/strata-0.1.89/strata-swift/`
- Configs derived: `logs/configs/t14-*.json` (gitignored)
- Logs: `logs/t14-run.log`, `logs/t14-console.log`,
  `logs/t14-*-server.log`, `logs/t14-*-server.err`, `logs/t14-*-*.engine.log`,
  `logs/t14-swift-console.log`, `logs/swift/t14-swift-mtp-262k-*`
- Scripts: `scripts/t14-strata-0.1.89.ps1`,
  `scripts/swift/t14-swift-0.1.89.ps1`
