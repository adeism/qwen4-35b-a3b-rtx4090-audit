# Qwen4-35B-A3B on one RTX 4090 — measured audit and tuned configs

> **Latest update — 2026-12-31:** **T16** updated Strata to **0.2.47 / Control 0.1.99 / Qwen4 engine 0.1.99** (v0.2.47 feed, sequence 173) and compared Unsloth Dynamic v3.5 `UD-Q4_K_XL` vs old: speed neutral within noise (DFlash2 prefill +6.4% @128K marginal / +3.6% @256K, MTP ~0; decode <5%), quality mostly equal (needle 4/4, high 6/6; reasoning tokens trend lower in n=2 samples; strict JSON worse due to markdown fences), `UD-IQ4_XS` unchanged by v3.5, and engine 0.1.99 leaves ~8.5 GiB VRAM free on Q4_K_XL. **T17** Basalt-RTX40 **v0.3.20** vs v0.3.12: prefill **+8.8% @120K / +8.1% @233K**, load-to-ready **-32% / -29%**, decode noise, quality on par; KV sweep `k8v4/q4_0/nvfp4/k8v5` all run. See [T16](docs/engines/strata-q4kxl-v35.md) and [T17](docs/engines/basalt-v0.3.20.md).
>
> **Previous update — 2026-12-22:** **T14** re-baselined Strata **0.2.37 /
> Qwen4 engine 0.1.89** (updated from 0.2.33 / 0.1.83 via the explicit v0.2.37
> feed, sequence 163). Prefill rises **+5–11%** on the matrix vs 0.1.83
> (IQ4_XS MTP 128K 8,635.6 tok/s, Q4_K_XL DFlash2 128K 6,529.7 tok/s,
> GSQ-RCO-Q4_K_S 128K 8,058.5–8,284.7 tok/s). DFlash2 is the decode winner on
> Q4_K_XL (+22.8% @128K vs MTP) and IQ4_XS 128K (+10.7%); on IQ4_XS 256K and
> GSQ-RCO it is on par within noise. Swift IQ3_S + MTP passes all correctness
> checks and 7/7 calibrated 4K–256K tiers (native `/tokenize`), with prefill
> **+3.7–10.9%** at 64K–256K but decode lower than 0.1.83 (gate 296.9 vs
> 328.5 tok/s; filled-context decode -4.7% to -17.0%). Engine 0.1.83 remains
> installed as rollback comparator. See [T14 report](docs/engines/strata-0.1.89.md).
>
> **Previous update — 2026-12-19:** T1–T6 complete (llama.cpp b13029 vs
> b13400/v1.2.0, DFlash2 in llama.cpp rejected, Strata 0.1.83 DFlash2 vs MTP,
> GSQ-RCO quants, Basalt-RTX40 v0.3.12 vs v0.3.3). See
> [T1–T6 reports](#t1-t6-reports).

An audit of Qwen4-35B-A3B (hybrid SSM + sparse-attention MoE, 41 blocks,
1M native context) on a single 24 GB card. The baseline audit compared
**llama.cpp b12966/b13029** against **Strata q4-lite 0.1.74**; the 2026-12-17/19
follow-up (T1–T6) extends it to **llama.cpp v1.2.0 (b13400)**, **Strata 0.2.33**
(main engine 0.1.83, GSQ-RCO quants, DFlash2), and **Basalt-RTX40 v0.3.12**;
T14 (2026-12-22) adds **Strata 0.2.37 / engine 0.1.89**. T16/T17 (2026-12-31) add **Strata 0.2.47 / engine 0.1.99** with Unsloth Dynamic v3.5 Q4_K_XL and **Basalt-RTX40 v0.3.20**. Every number here was
measured on the machine below. Where something could not
be proven, it is marked as such.

**Hardware:** RTX 4090 24,564 MiB (driver 616.92) · i9-13900K 24C/32T ·
4×32 GB Corsair CMK64GX5M2B5200C40, DDR5-5200, 2 DIMMs per channel
(measured triad ≈46 GB/s) · NVMe 2 TB · Windows 11 build 26200 · **display on
the Intel UHD 770 iGPU**, so the RTX carries no desktop.

**Models:** baseline `unsloth/Qwen4-35B-A3B-GGUF` @ `85a51187…` (MTP head grafted
from `252c8a4e…`, 2026-12-09) — `UD-IQ4_XS` 29.84 GiB, `UD-Q4_K_XL` 33.75 GiB.
Follow-up adds GSQ-RCO GGUF builds (T5) and the RadixArk NVFP4 Basalt pack (T6).

**Jump to:** [Latest update 2026-12-31](#latest-update-2026-12-31) | [Latest update 2026-12-22](#latest-update-2026-12-22) ·
[Latest update 2026-12-19](#latest-update-2026-12-19) ·
[Current picks](#current-picks-from-t1-t6) · [Use it](#use-it) ·
[Baseline results](#baseline-results) · [Cross-engine matrix](docs/engines/comparison-matrix.md) ·
[Strata bring-up](docs/engines/strata-bringup.md) · [Patch conventions](patches/README.md) ·
[Not proven](#not-proven) · [Repo layout](#repo-layout)

---

## Latest update (2026-12-31)

**T16 - Strata 0.2.47 / engine 0.1.99, Unsloth Dynamic v3.5 `UD-Q4_K_XL`.**
Strata updated 0.2.46 / Control 0.1.98 / engine 0.1.97 -> **0.2.47 / Control
0.1.99 / Qwen4 engine 0.1.99** via the explicit v0.2.47 feed (sequence 173;
default feed sequence 172 still offered 0.2.46 / 0.1.97). `UD-Q4_K_XL` old
revision (`3260a77d` / snapshot `85a51187`) vs **Dynamic v3.5**
(`e1bd2361`, 2026-12-28; shard-1 25,096,552,544 B, +377 MB; `token_embd`
IQ4_NL -> Q8_0, `output` Q6_K -> Q8_0; `blk.40` MTP bytes identical;
`UD-IQ4_XS` unchanged by v3.5). 24 runs (128K/256K x DFlash2/MTP x n=3):
**speed neutral within the 5% noise rule** - DFlash2 prefill +6.4% @128K
(marginal; -0.1% without the old cold run-1 outlier) and +3.6% @256K; MTP
+0.2% / -0.9%; decode +1.8..+2.6% (noise); acceptance DFlash2 +1.6/+1.4 pp,
MTP -2.6/-5.3 pp; VRAM ~17.1 GiB both. Quality: needle 4/4 at 120K/233K both;
six-problem high old 6/6,6/6 vs v3.5 5/6,6/6; xhigh 6/6 both; off noisy;
reasoning tokens trend lower on v3.5 in the n=2 high/xhigh samples (high
~1,241 vs ~2,368 estimated) but variance is too large to confirm the 10-20%
upstream claim; strict JSON old 1/2 valid vs v3.5 0/2 (both replies wrapped
in a markdown fence); greedy long 233K identical, short both `FINAL: 180`
with different wording. Caveat: engine 0.1.99 opens only 5,019/10,240 expert
slots (49%) for Q4_K_XL and leaves ~8.4-8.6 GiB VRAM free (same both
variants) so absolute numbers are not comparable to T14. Report:
[T16](docs/engines/strata-q4kxl-v35.md); raw
`results/qwen4-2026-12/t16-strata-0.1.99-2026-12-31.json`.

**T17 - Basalt-RTX40 v0.3.12 -> v0.3.20 on RadixArk NVFP4 (same-day re-run).**
Prefill **+8.8% @120K (12,376.1 vs 11,373.7)** and **+8.1% @233K
(12,424.0 vs 11,488.5)**; decode +1.6% / -1.5% (noise); load-to-ready
**32.4/34.5 s vs 47.7/48.7 s (-32% / -29%)**; VRAM post slightly lower
(17.7/18.2 vs 17.9/18.5 GiB); needle 4/4 both cells, six-problem high 6/6
all samples (none noisy both), greedy long 233K identical, short same
`FINAL: 180`. KV sweep on v0.3.20: `k8v4`, `q4_0`, `nvfp4`, experimental
`k8v5` all load and run (KV at 256K: 2.6 / 2.0 / 2.0 / 2.9 GiB vs `int8`
3.2 GiB); prefill +2-5% over int8 (noise-level), nvfp4 233K decode 196.2 vs
185.5 (+5.8% indicative, n=3). Report:
[T17](docs/engines/basalt-v0.3.20.md); raw
`results/t17-basalt-2026-12-31.json`.

## Latest update (2026-12-22)

**T14 — Strata 0.2.37 / Qwen4 engine 0.1.89.** Local stack updated from
Strata 0.2.33 / Control 0.1.83 / Qwen4 engine 0.1.83 to **Strata 0.2.37 /
Control 0.1.89 / engine 0.1.89** using
`strata update --feed https://github.com/Niko1221/Strata/releases/download/v0.2.37/strata-feed.json --yes`
(the default update check still pointed at feed sequence 162 / v0.2.36).
Engine 0.1.83 remains installed (`strata components use 0.1.83` reverts).
NemoChonk `:18096` was stopped with approval before testing and left stopped.

### T14 measured results (engine 0.1.89, mean of 3 runs)

| Quant (model id) | Cell | DFlash2 prefill / decode | MTP prefill / decode | DFlash2 vs MTP | Notes |
|---|---|---:|---:|---|---|
| `UD-IQ4_XS` | 128K | **8,795.5 / 257.0** | 8,635.6 / 232.1 | +1.9% / **+10.7%** | DFlash2 -520 MiB post-run VRAM |
| `UD-IQ4_XS` | 256K | **7,900.0 / 230.0** | 7,704.2 / 219.8 | +2.5% / +4.7% (noise) | on par; DFlash2 -518 MiB |
| `UD-Q4_K_XL` | 128K | **6,529.7 / 208.3** | 5,904.9 / 169.6 | +10.6% / **+22.8%** | MTP had a 103.3 tok/s outlier run |
| `UD-Q4_K_XL` | 256K | **5,885.8 / 188.5** | 5,580.5 / 171.8 | +5.5% / **+9.7%** | DFlash2 wins decode |
| `GSQ-RCO-Q4_K_S` | 128K | 8,284.7 / 240.8 | 8,058.5 / 241.4 | +2.8% / -0.2% (noise) | parity; DFlash2 -308 MiB |
| `GSQ-RCO-Q4_K_S` | 256K | 7,312.4 / 222.4 | 7,383.8 / 215.5 | -1.0% / +3.2% (noise) | parity; DFlash2 -314 MiB |

All 36 matrix runs completed 368 tokens with `0 reused`; engine logs confirm
`DFlash2 drafter on ... no MTP layer is loaded (--draft-fallback none)` on
the DFlash2 arms. vs 0.1.83 historical baselines, prefill rises **+5.4% to
+10.5%** on comparable MTP arms; decode is +6.2% for IQ4_XS MTP @128K and
otherwise -12.1% to +1.2% (most within noise).

**Swift IQ3_S + MTP (engine 0.1.89):** `run_cross_engine_eval.py` **all
checks passed** (decode 3x1024 = 303.5 / 290.7 / 296.6 tok/s, mean **296.93**
vs 328.5 on 0.1.83, -9.6%). `run_context_sweep.py --full-ladder`: **7/7 tiers
OK, 3-depth needles all PASS**, all calibrated by native `/tokenize` on
attempt 1 (prompts 2,076 / 14,435 / 30,154 / 60,064 / 120,005 / 179,940 /
239,551). Cold prefill 4,967.7 / 8,595.3 / 8,597.7 / 8,847.4 / 8,579.4 /
8,316.8 / 7,700.6 tok/s (**+3.7–10.9%** at 64K–256K, and the 0.1.83 32K dip of
2,239 tok/s is gone); filled decode 287.1 / 273.6 / 265.8 / 296.7 / 248.7 /
259.4 / 237.0 tok/s (lower than 0.1.83 at every tier); warm append TTFT 0.50 /
1.86 / 1.75 / 1.78 / 1.67 / 3.52 / 3.25 s; VRAM peak **20,295 MiB / 3,844 MiB
free** (+2.1 GiB vs 0.1.83 sweep).

### OpenCode model picks per use case (2026-12-22)

`opencode.jsonc` (provider `strata-qwen4`, port 18099) updated after T14:

| Use case | OpenCode model | Variant | Note |
|---|---|---|---|
| Daily multi-agent, coding, chat/prose, vision <=262K | `strata-qwen4/qwen4-swift-iq3s-262k` | default `#high`; quick `#off`; deepest `#xhigh` | Swift IQ3_S + MTP on engine 0.1.89; prefill +3.7-10.9%, 7/7 sweep OK, but decode lower than 0.1.83; stable prefix/cache driver |
| Structured JSON / JSON Schema / code bursts | `strata-qwen4/qwen4-iq4xs-262k` | `#off` for speed | Base UD-IQ4_XS + DFlash2 on 0.1.89: 128K 8,795.5 / 257.0 tok/s vs MTP 8,635.6 / 232.1 (+10.7%); 256K 7,900.0 / 230.0 (+4.7%, noise) |
| Quality-first / long-context <=262K | `strata-qwen4/qwen4-gsq4ks-262k` **(new)** | default `#high`; `#off` for throughput | GSQ-RCO-Q4_K_S, all 10,240 experts resident; DFlash2 128K 8,284.7 / 240.8, 256K 7,312.4 / 222.4; T5 quality 6/6 high/xhigh, needle 4/4 |
| Q4_K_XL legacy / prefill-heavy | `strata-qwen4/qwen4-q4kxl-262k` | `#high` or `#off` | DFlash2 wins on 0.1.89 (+22.8% decode @128K vs MTP, 6,529.7 / 208.3) but GSQ-RCO-Q4_K_S is faster and uses less VRAM; keep only when Q4_K_XL is needed |
| Hard reasoning (thinking ON) | `strata-qwen4/qwen4-swift-iq3s-262k` | `#high` default, `#xhigh` hardest | Swift measured 6/6, 1,399 reasoning tokens vs 1,732 base (Swift benchmark; one six-problem suite only) |
| 384K-512K long context / retrieval | `strata-qwen4/qwen4-swift-iq3s-524k` | any effort; launch 524K server | Feasibility only; outside documented reasoning envelope, engine warns past 262,144 without rope scaling |
| Vision / screenshot QA | `strata-qwen4/qwen4-swift-iq3s-262k` + image attachment | `#off` or `#high` | Vision on in T14 eval/sweep; visual QA not repeated on 0.1.89 |
| Multi-agent concurrency | sequential on Swift until T11 | single active request | 0.1.89 concurrency not yet benchmarked; do not assume parallel subagents scale |
| Basalt fallback / prefill-heavy | `basalt-qwen4/qwen4-basalt-coding` or `qwen4-basalt-fast` | none/high | Separate engine on :18098, v0.3.12 measured; v0.3.16 untested; stop Strata first |

**Fastest Qwen4 (`IQ4_XS + DFlash2`, default `#off`) at 64K/128K:** new
`strata-qwen4/qwen4-fast-64k` (`--max-context 65536`, KV all in the
`--kv-resident 65536` window) and `strata-qwen4/qwen4-fast-128k`
(`--max-context 131072`; T14 128K 8,795.5 / 257.0 tok/s, fastest matrix decode).
Both are manual options 21/22 in `choose-model.bat` and auto-start via the
router; 64K decode was not separately benchmarked.

**One-file menu launcher:** `choose-model.bat` (repo root) lists all local
models/profiles: 7 Strata Qwen4 options (Swift 262K/524K, IQ4_XS+DFlash2,
GSQ-RCO-Q4_K_S+DFlash2, Q4_K_XL+DFlash2, fastest 64K option 21 and fastest
128K option 22), Basalt-RTX40 v0.3.12, 6 llama.cpp Muse presets + 4 Strata Muse
profiles (options **24/25/26/27** added 2026-12-29: `strata-muse/muse-strata-q4kxl-262k`,
`muse-strata-q4kxl-vision-262k`, `muse-strata-q4kxl-64k`, `muse-strata-gsq-iq3s-262k` via
`start_muse_strata.ps1 -Preset strata-chat|strata-vision|strata-fast|strata-gsq -Run`;
option 27 is GSQ-RCO IQ3_S, the selected 24 GB quant),
5 NemoChonk profiles (including option 23 `nemochonk.ps1 gsq`: Strata 0.2.44
GSQ-RCO-IQ3_S 256K, MTP on, reserve 4.0 -> OpenCode
`strata-nemochonk/nemochonk-gsq-rco-iq3s-256k`, added 2026-12-29) and
Loyal 6GB. Starting a model stops any running local
model server first (one GPU); it also has Status, Stop-all and OpenCode mapping
entries. Double-click it or run `choose-model.bat [1-27]` (e.g.
`choose-model.bat 1`). Smoke-tested 2026-12-22 for Swift 262K, GSQ-Q4_K_S,
Basalt v0.3.12, Muse chat-fast, NemoChonk 256K and Loyal 6GB; option 23 /
OpenCode GSQ-RCO entry validated 2026-12-29 (`OK`, exit 0, base + `#low`).
Options 24/25/26/27 and the four Strata Muse OpenCode options were validated
2026-12-29 through OpenCode + router (expected texts returned, exit 0).

The config update was validated on 2026-12-22: `opencode debug config` exit 0,
`opencode models` lists all local entries including `qwen4-gsq4ks-262k`,
`opencode reload` succeeds. An **auto-switch router** (`scripts/local_model_router.py`
on `http://127.0.0.1:18095/v1`, Startup shortcut `Local Model Router.lnk`,
helper `scripts/start-local-model-router.ps1`, log `logs/local-model-router.log`)
now fronts every local provider: changing the model in OpenCode stops the
current local server and starts the matching backend on first request (OpenCode
config backup `opencode.jsonc.bak-before-router-20261222`; unique modelIDs per
profile so 32K/262K, 128K/256K/MTP and other duplicates are distinguishable).
Live `opencode run` auto-switched Swift 262K -> GSQ -> Basalt -> Muse ->
Swift 524K -> NemoChonk 256K-MTP -> Loyal and returned `OK` for each. Every
switch is logged to `logs/model-switch.log` (from both `bat` and `router`,
with timestamps, before/after serving models, exit code and duration), and
`scripts/perf_logger.py` (always running via the router/Startup and
`choose-model.bat`) writes one performance row per second to
`logs/model-perf-1s-YYYYMMDD.csv` (GPU/util, VRAM used/free, power, temp,
clocks, active profile/port/model). `choose-model.bat 18` shows recent rows.
Switches are serialized with a cross-process lock (`logs/.model-switch.lock`)
shared by `choose-model.bat` and the router, and `logs/active-model.json`
tracks the active option so profiles sharing a model ID (Swift 262K vs 524K,
Muse 32K vs 262K, NemoChonk 128K/256K/MTP) are not confused. The first
request after a switch waits 15-75 s for the new model to load;
direct `choose-model.bat` remains available for manual starts/stops. Old
0.1.83 engine remains installed for rollback. Full OpenCode details and
launch notes: [docs/profiles.md](docs/profiles.md).

Raw: `results/qwen4-2026-12/t14-strata-0.1.89-2026-12-22.json`,
`results/qwen4-2026-12/t14-summary.json`, 36 `t14-*.json` per-run files,
`results/qwen4-2026-12/strata-0.1.89/strata-swift/`. Report:
[docs/engines/strata-0.1.89.md](docs/engines/strata-0.1.89.md). Scripts:
`scripts/t14-strata-0.1.89.ps1`, `scripts/swift/t14-swift-0.1.89.ps1`.
Still open: Basalt v0.3.16, llama.cpp b13586, T8/T9/T11 on 0.1.89, greedy
parity re-check on 0.1.89.

---

## Latest update (2026-12-19)

**Status:** T1–T6 complete (measured 2026-12-17/19). T7–T12 remain open in
[docs/additional-testing.md](docs/additional-testing.md).

This follow-up re-baselines the stack after upstream releases and closes the
first six backlog items. Protocol: 368 output tokens, unique random hex nonce,
`cache_prompt:false` / engine logs showing `0 reused`, explicit sampling in each
request, engine-log cross-checks, and a **5% noise threshold**. Run counts and
exact sampling are recorded in each report; T1/T2 are single-sample cells, T4
uses 2 passes × 3 runs per cell/arm, and T6 uses 3 runs per cell/version. The
T4/T5 configs were measured manually — the root launchers below remain the
baseline MTP profiles unless reconfigured.

### Live validation (2026-12-20, new harnesses)

- **`scripts/run_cross_engine_eval.py`** on the Swift Strata MTP server
  (`qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`, port 18099, 262,144 context,
  reasoning `off`, temp 0.7/top_p 0.9): **all checks passed** — identity
  observed `I am Qwen, a large language model developed by Alibaba Group.`,
  `17×23 = 391`, strict JSON valid, `is_prime` 6/6, decode 3 × 1024 tokens
  **322.5 / 331.9 / 331.2 tok/s** (mean **328.5**). Raw:
  `results/qwen4-2026-12/strata-swift/cross-engine-eval-strata-swift-20261220-014838.json`.
- **`scripts/run_context_sweep.py`** calibrated full ladder 4K–256K (Swift
  IQ3_S + MTP): **7/7 tiers status OK, 3-depth needle 10%/50%/90% all PASS**,
  cold `cache_n=0`, actual prompts **2,034 / 14,313 / 30,116 / 60,316 /
  120,549 / 180,905 / 241,211** tokens; filled-context decode **327.3 / 319.1
  / 320.1 / 311.5 / 279.2 / 275.5 / 268.1 tok/s**; warm prefix + ~1.2K append
  TTFT **13.73 / 1.98 / 1.81 / 1.75 / 1.81 / 4.28 / 17.20 s**; VRAM peak
  **18,195 MiB / 5,944 MiB free**. Cold prefill was **8,282.0 / 8,529.6 /
  7,990.4 / 7,502.3 / 7,140.1 tok/s** at 16K/64K/128K/192K/256K, with recorded
  outliers at 4K (4,873.0) and 32K (2,239.0, 13.48 s TTFT); see raw JSON for
  the full unmasked cells. Raw:
  `results/qwen4-2026-12/strata-swift/context-sweep/context-sweep-20261220-015134.json`
  (+ `.md`). This run used the current machine state (display on RTX 4090,
  DDR5-4000) recorded in `AGENTS.md`; baseline tables above keep their original
  machine-state labels.
- **Portable config + unified harnesses added:** [docs/engines/comparison-matrix.md](docs/engines/comparison-matrix.md),
  [docs/engines/strata-bringup.md](docs/engines/strata-bringup.md),
  [patches/README.md](patches/README.md), `scripts/config.example.json`,
  `scripts/config-resolve.ps1`, `scripts/run_cross_engine_eval.py`,
  `scripts/run_context_sweep.py`. `README.md` baselines/T1-T6 numbers are
  unchanged historical measurements.

### Probes, update check, plans and PolyStrata Phase 1 (2026-12-20)

- **DSpine2 — blocked / not supported here.** None of the audited engines
  (`llama.cpp`, `Strata`, `Basalt-RTX40`) supports DSpine2; the only official
  path is `SGLang 1.0.0 + sglang-dspine` (not installed) and its Qwen4 target
  sizes (`~106 GiB BF16 / ~56 GiB FP8 / ~44 GiB NVFP4` incl. PLE) do not fit a
  24 GB RTX 4090. Read-only probe on 2026-12-20: all support checks `false`,
  SGLang/plugin/torch absent, DSpine2-b8 draft checkpoint absent,
  `ready_for_benchmark=false` —
  [`results/qwen4-2026-12/dspine-probe-2026-12-20.json`](results/qwen4-2026-12/dspine-probe-2026-12-20.json).
  Added read-only probe [`scripts/probe-dspine.ps1`](scripts/probe-dspine.ps1),
  mock-tested benchmark client
  [`scripts/bench-dspine.py`](scripts/bench-dspine.py) (SGLang `/generate`,
  records `spec_accept_length`; no launcher added), and notes:
  [`docs/engines/dspine.md`](docs/engines/dspine.md).
- **Strata update check (2026-12-20).** Local install is Terminal `0.2.33`
  (build `0.1.83`, `q4-lite` `0.1.83` in use; `0.1.74` still installed).
  Upstream latest release `v0.2.35` (2026-12-19) offers `q4-lite` `0.1.84` for
  Windows CUDA 13 and Control `0.1.85`; new 0.1.85 Qwen4 engines are AMD/Mac
  only. No throughput rows were re-run by this check (T3–T5 already measure
  engine `0.1.83`; the legacy matrix remains `0.1.74` / Terminal `0.2.27`).
  Evidence:
  [`results/qwen4-2026-12/strata-update-check-2026-12-20.json`](results/qwen4-2026-12/strata-update-check-2026-12-20.json).
- **PolyStrata — Phase 0 smoke passed; Phase 1 throughput matrix complete
  (2026-12-20), not promoted.** `strata-poly` 0.1.66 (`v0.2.20-poly.16`,
  Windows CUDA 13 archive SHA-256 `0c88edbc…`) installed isolated at
  `D:\polystrata`; setup verified the local `UD-IQ4_XS` / `UD-Q4_K_XL` shards
  against the pinned Unsloth revision `3260a77d…` (no re-download; hardlinked
  clean folders) and loaded them on `127.0.0.1:18096` (`--kv q8_0`,
  `--vram-reserve-mib 1280`, embedded MTP / DFlash2 / `--no-draft`, vision
  off). Phase 0 smoke: HTTP 200 `OK`, 15 prompt / 2 completion tokens,
  0.458 s; ready in ~15.7 s; peak 18,251 MiB. **Phase 1: 22 arms × 3 runs
  (66 runs), 0 failures** — 32K/64K/128K/256K; MTP, DFlash2, `--no-draft`;
  `UD-IQ4_XS`, `UD-Q4_K_XL`, plus `GSQ-RCO-Q4_K_S` installed via
  `--custom-gguf` (header-matched; this release's `--family qwen4-gsq` lists
  only IQ2_S/Q2_K_XL/IQ3_XXS/IQ3_S). 3-run means:
  - 128K `UD-IQ4_XS`: MTP **4,810 / 181.3**, DFlash2 **5,116 / 195.8**,
    `--no-draft` 5,172 / 145.9 — below Strata 0.1.83 T4 (7,861 / 218.6 and
    8,219 / 263.0) and legacy rows.
  - 256K `UD-IQ4_XS`: MTP **4,819 / 169.7**, DFlash2 **5,033 / 170.0** (T4:
    7,241 / 222.1 and 7,234 / 238.4).
  - 128K `UD-Q4_K_XL`: MTP **5,084 / 162.6**, DFlash2 **5,492 / 190.2**
    (T3 MTP 5,345 / 193.0); 256K `UD-Q4_K_XL`: MTP **5,347 / 147.8**,
    DFlash2 **5,670 / 166.8** (T3 5,294 / 169.8).
  - `GSQ-RCO-Q4_K_S` (`--custom-gguf`): 128K MTP **5,443 / 175.6**, DFlash2
    **5,617 / 184.4**, `--no-draft` 5,465 / 137.4; 256K MTP **5,035 / 151.5**,
    DFlash2 **5,359 / 170.7** — also below Strata 0.1.83 T5 (120K
    7,455 / 242.7; 233K 6,872 / 222.2).
  - Engine chose a ~17.5 GiB WDDM cliff cap, leaving ~6 GiB free VRAM
    (IQ4_XS MTP loaded 8,849/10,496 experts in VRAM before the pressure guard
    shrank it to 8,574; Q4_K_XL MTP 7,092/10,496, 4,051 outside in 8.1 GiB
    pinned RAM; GSQ-Q4_K_S MTP 8,882/10,496). Default thinking (`high`)
    applied because the request sends no `reasoning_effort` (285–1,657
    reasoning chars/run; 4 UD runs ended with `answer_chars=0`, none GSQ);
    prefill also declined from run 1 to run 3 in every arm (cause not
    isolated). Cross-engine ratios are indicative, not a pure A/B.
  - Not promoted: no throughput advantage vs current Strata 0.1.83; Phase 2
    quality/lossless checks and Phase 3 experimental switches not run. Report:
    [`docs/engines/polystrata.md`](docs/engines/polystrata.md); plan/handoff:
    [`docs/polystrata-plan.md`](docs/polystrata-plan.md). Raw:
    `results/polystrata-2026-12/` (preflight, smoke, `phase1/` 66 run JSONs,
    `polystrata-phase1-summary-2026-12-20.json`). Upstream tok/s numbers remain
    claims, not local data.

### Current picks from T1-T6

| Need | Current pick | Why / caveat | Source |
|---|---|---|---|
| **128K chat / decode** | Strata 0.1.83, UD-IQ4_XS, int8 KV, DFlash2 | **+20.3% decode** vs MTP, lower VRAM, greedy output byte-identical | [T4](docs/engines/strata-dflash2.md) |
| **256K chat / decode** | Strata 0.1.83, UD-IQ4_XS, DFlash2 | +7.3% across all runs, but full-368 subset +4.9% is at the noise threshold; on par to slight edge | [T4](docs/engines/strata-dflash2.md) |
| **24 GB quality-first** | Strata 0.1.83, GSQ-RCO-Q4_K_S | All 10,240 experts resident; 6/6 high/xhigh; 4/4 needle; near-par speed with IQ4_XS | [T5](docs/engines/gsq-rco.md) |
| **VRAM headroom** | Strata 0.1.83, GSQ-RCO-Q3_K_XXS | Only 16.7 GB, faster decode, but slower prefill and weaker arithmetic (off 0/6, high 5/6) | [T5](docs/engines/gsq-rco.md) |
| **Default llama.cpp** | Unsloth b13029 (not b13400) | b13400 gains IQ4_XS prefill but loses decode and halves Q4_K_XL prefill; needs explicit `--moe-cache-mib` | [T1](docs/engines/llama-ab.md) |
| **llama.cpp draft method** | MTP (not DFlash2) | DFlash2 lost every equivalent cell and had high run-to-run variance | [T2](docs/engines/dflash-ab.md) |
| **Basalt-RTX40** | v0.3.12 on the RadixArk NVFP4 pack | +14.4% / +19.9% decode and +14.5% / +10.1% prefill vs v0.3.3 on the same pack | [T6](docs/engines/basalt-rtx40.md) |

### T1–T6 changes in detail

| Test | What was compared | Key measured result | Report |
|---|---|---|---|
| T1 | llama.cpp b13029 (Unsloth) vs b13400/v1.2.0 (upstream prebuilt), IQ4_XS 32K/128K n-max 2/3/4 + Q4_K_XL `--cpu-moe` | IQ4_XS **prefill +11–24%** (7/7 arms), MTP **decode −4–19%** (7/7 arms) on b13400; Q4_K_XL `--cpu-moe` **prefill −55%** (2,402 → 1,081 tok/s @32K). `--load-mode` hypothesis not proven: `none` still default, `dio` ≈ `none`, `auto` worst. **`--moe-cache-mib auto` rejected** by b13400 (`invalid stoi argument`); pass an explicit value. Compiler confound: Unsloth MSVC vs upstream Clang prebuilt. Keep b13029 as default. | [T1](docs/engines/llama-ab.md) |
| T2 | DFlash2 GGUF (`draft-dflash`) vs MTP in llama.cpp, both builds | **DFlash2 loses in every equivalent cell**: 32K b13029 151.8 vs 251.1, b13400 185.5 vs 216.4; 128K b13029 mean 147.7 vs 219.8 (one non-reproduced 288.9 outlier), b13400 123.9 vs 204.0. Q4_K_M no better; greedy output byte-identical (404/404 chars). Backlog #4 closed as tested/rejected. | [T2](docs/engines/dflash-ab.md) |
| T3 | Strata 0.2.27/q4-lite 0.1.74 → 0.2.33/main engine 0.1.83 re-baseline (IQ4_XS & Q4_K_XL, 128K/256K) | IQ4_XS **prefill +11–15%**, decode −4–16%; Q4_K_XL prefill −19–25%, decode −9–11%; **VRAM +0.7–1.4 GB**. q4_0 and fp16 KV still not winners. Engine 0.1.74 remains installed (`strata components use 0.1.74` to revert). Missing `<STRATA_MODELS_DIR>` packs/tokenizer were regenerated before testing. | [T3](docs/engines/strata-rebaseline.md) |
| T4 | Strata 0.1.83 DFlash2 vs MTP, IQ4_XS, 128K/256K, 2 passes × 3 runs per cell/arm | **128K decode 263.0 vs 218.6 (+20.3%)**, prefill 8,219 vs 7,861 (+4.6%, noise), VRAM 23,381 vs 23,922 MiB. **256K decode 238.4 vs 222.1 (+7.3%)** across all runs; full 368-token subset **+4.9%** (at the 5% noise threshold), prefill on par, VRAM 23,564 vs 23,892 MiB. Log confirms no MTP fallback; greedy answers byte-identical incl. 4/4 needle. | [T4](docs/engines/strata-dflash2.md) |
| T5 | GSQ-RCO-Q4_K_S and Q3_K_XXS on Strata 0.2.33/0.1.83, 16K/120K/233K prose, six-problem, needle | **Q4_K_S all 10,240 experts resident** (22.8 GB): 120K **7,455 / 242.7**, 233K **6,872 / 222.2**; prefill −5–7%, decode +2–5% vs IQ4_XS; upstream KLD 0.021 vs 0.053 IQ4_XS (closer to BF16). Six-problem high/xhigh 6/6; needle 4/4 at 120K and 233K. **Q3_K_XXS**: prefill 4.1–4.7k, decode 248–292, VRAM only 16.7 GB, but weaker quality (off 0/6, high 5/6, xhigh 6/6). Upstream 406 tok/s claim did not reproduce on prose (262–271), but reasoning hit 368–375 / 421–458. | [T5](docs/engines/gsq-rco.md) |
| T6 | Basalt-RTX40 v0.3.3 vs v0.3.12 fair A/B on the same RadixArk NVFP4 pack, 120K/233K | **120K decode 221.3 vs 193.4 (+14.4%)**, prefill 10,758 vs 9,394 (+14.5%); **233K decode 200.3 vs 167.1 (+19.9%)**, prefill 10,577 vs 9,608 (+10.1%). All v0.3.12 runs above all v0.3.3 runs; acceptance 59.5% vs 53.1% / 59.6% vs 56.0% with fewer drafts offered; VRAM ~same (~23.7 GiB); six-problem none 5/6, high 6/6 on both; MTP active on both. Old 241/186 and 183.9/155.9 baselines used different methods/packs and are not direct A/B comparators. Idle VRAM 1,636 MiB (final check 1,758). | [T6](docs/engines/basalt-rtx40.md) |

### Practical takeaways from T1-T6

* **llama.cpp:** keep Unsloth b13029 as the daily default. b13400 is only
  attractive for prefill-dominated IQ4_XS workloads, and any launcher must
  pass an explicit `--moe-cache-mib` value (`auto` is rejected). DFlash2 is not
  a replacement for MTP in llama.cpp.
* **Strata:** on engine 0.1.83, DFlash2 is the clear decode win at 128K and at
  least on par at 256K for IQ4_XS, with lower VRAM. GSQ-RCO-Q4_K_S is the
  quality alternative with all experts resident; Q3_K_XXS trades prefill and
  quality for ~6.8 GB VRAM headroom. Q4_K_XL lost prefill on 0.1.83, and
  GSQ-RCO-Q4_K_S beats it on every metric; engine 0.1.74 remains installed if
  needed (`strata components use 0.1.74`).
* **Basalt:** v0.3.12 is a clear win over v0.3.3 on the same RadixArk NVFP4
  pack at both context sizes; wait for load to finish (VRAM ≥ 15 GB), use a
  unique nonce, and do not compare against the older mixed-method baseline.
* **T14 (engine 0.1.89, 2026-12-22):** prefill rises +5–11% on the matrix vs
  0.1.83; DFlash2 remains the decode pick for Q4_K_XL (+22.8% @128K) and
  IQ4_XS 128K (+10.7%), while IQ4_XS 256K and GSQ-RCO are within noise. Swift
  prefill is +3.7–10.9% and native `/tokenize` calibration works, but Swift
  decode is lower than 0.1.83 (gate 296.9 vs 328.5) and sweep VRAM peaks at
  20.3 GiB / 3.8 GiB free. Keep engine 0.1.83 installed as rollback.
* **Still open:** T7–T12 in
  [docs/additional-testing.md](docs/additional-testing.md)
  (`ngram-mod`+MTP, KV fp8/k8v4, MTP head variants, reasoning A/B, concurrency,
  512K feasibility), plus T8/T9/T11 repeats on engine 0.1.89 and greedy parity
  re-check. **Blocked / planned:** DSpine2 (blocked,
  [docs/engines/dspine.md](docs/engines/dspine.md)), PolyStrata Phase 1
  complete / Phase 2–3 pending and not promoted
  ([docs/engines/polystrata.md](docs/engines/polystrata.md),
  [docs/polystrata-plan.md](docs/polystrata-plan.md)); Basalt v0.3.16,
  llama.cpp b13586 and viral Qwen4 derivatives are not yet benchmarked here.

### T1-T6 reports

* [T1 — llama.cpp b13029 vs b13400/v1.2.0](docs/engines/llama-ab.md)
* [T2 — DFlash2 vs MTP in llama.cpp](docs/engines/dflash-ab.md)
* [T3 — Strata 0.1.74 → 0.2.33/0.1.83 re-baseline](docs/engines/strata-rebaseline.md)
* [T4 — Strata DFlash2 vs MTP](docs/engines/strata-dflash2.md)
* [T5 — GSQ-RCO Q4_K_S and Q3_K_XXS](docs/engines/gsq-rco.md)
* [T6 — Basalt-RTX40 v0.3.3 vs v0.3.12](docs/engines/basalt-rtx40.md)
* [T14 — Strata 0.2.37 / engine 0.1.89 re-baseline](docs/engines/strata-0.1.89.md)
* [Upstream snapshot and backlog T1–T12](docs/additional-testing.md)
* [PolyStrata — Qwen4 bring-up, Phase 0–1 (strata-poly 0.1.66)](docs/engines/polystrata.md)
* Raw JSON aggregates: `results/t1-*.json` through `results/t6-*.json`;
  per-run files and configs are listed in each report. Logs stay local
  (gitignored).

---

## Headline

| Target | Result |
|---|---|
| 128K, stable, no OOM | **Pass** — 120,042 tokens filled, `truncated=0`, 4/4 retrieval correct |
| 256K | **Pass with the right placement** — 248,041 tokens (llama.cpp), 233,816 (Strata) |
| 512K | **Not pursued** — outside Qwen's own envelope (262,144 reasoning + 131,072 answer) |
| Best measured prefill | **10,758 tok/s** — Basalt-RTX40 v0.3.12 @120K (T6); llama.cpp **7,538** @64K; Strata **8,219** @128K (T4) |
| Best measured decode | **286.8 tok/s** @32K — llama.cpp b13029, MTP n-max 4 (baseline); **263.0 tok/s** @128K — Strata 0.1.83 + DFlash2 (T4); **242.7** @120K — GSQ-RCO-Q4_K_S (T5) |
| Latest update | **T14 complete (2026-12-22)** — Strata 0.2.37 / engine 0.1.89 re-baseline; see [Latest update 2026-12-22](#latest-update-2026-12-22) |

The short version: on 24 GB the quant decides everything. `UD-IQ4_XS` keeps all
19.2 GB of weights in VRAM. `UD-Q4_K_XL` (33.75 GiB) cannot, and where the
experts end up — VRAM cache or PCIe stream — is worth **2.4x to 2.9x** decode.

---

## Baseline results

The tables below preserve the **2026-12-07/09 baseline** (llama.cpp
b12966/b13029, Strata q4-lite 0.1.74, Basalt v0.3.3). See
[Latest update](#latest-update-2026-12-19) for the 2026-12-17/19 T1–T6 results.

### Strata `q4-lite` 0.1.74 — configuration matrix

Prefill = `prompt_tokens / t_first_token` (first token of any kind);
decode = `(completion_tokens - 1) / (total - t_first_token)`. Cross-checked
against the engine's own `answering: … tok/s` log line.

**Re-measured 2026-12-07** with the display on the Intel iGPU, DDR5-5200, and
two serving changes: `--vram-reserve-mib 512` (was 1024) and
`--kv-resident 65536` (was 32768). **Vision is on in every row** (`mmproj`,
+71 MiB); earlier rows in this file were text-only.

| Build | Ctx | KV | MTP | Prompt | Prefill | Decode | VRAM |
|---|---|---|---|---|---|---|---|
| UD-IQ4_XS | 131,072 | int8 | off | 119,928 | 7,236 | 197.8 | 20,988 |
| **UD-IQ4_XS** | **131,072** | **int8** | **on** | 119,926 | 7,242 | **250.9** | 21,934 |
| UD-IQ4_XS | 131,072 | fp16 | on | 119,927 | 5,552 | 243.9 | 22,588 |
| UD-Q4_K_XL | 131,072 | int8 | on | 119,930 | 7,117 | 216.4 | 22,856 |
| UD-IQ4_XS | 262,144 | int8 | off | 233,816 | 6,565 | 176.5 | 21,186 |
| UD-IQ4_XS | 262,144 | int8 | on | 233,816 | 6,562 | 227.0 | 22,132 |
| UD-IQ4_XS | 262,144 | q4_0 | on | 233,816 | 6,368 | 231.7 | 21,822 |
| UD-Q4_K_XL | 262,144 | int8 | on | 233,817 | 6,512 | 186.8 | 22,854 |

What changed and what did not:

* **The freed desktop VRAM buys settings, not speed.** IQ4_XS was already fully
  resident; prefill and decode at 128K moved by ~1%, inside noise. The gain
  shows up where the extra room is spent: Q4_K_XL prefill 6,597 → 7,117 and
  decode 209.4 → 216.4 at 128K, and at 256K from 4,736-5,248 prefill /
  153-161 decode to **6,512 / 186.8** with `--kv-resident 65536`.
* **fp16 KV is still *slower* than int8** (5,552 vs 7,242 prefill), same cause:
  the larger cache displaces expert-cache room. Do not pick fp16 "for quality".
* **`q4_0` KV at 256K is no longer a clear win**: 231.7 vs 227.0 int8 (+2%,
  inside noise), not the +14% measured before `--kv-resident 65536`. The larger
  resident KV removes most of q4_0's advantage.
* **MTP-off decode dropped to 176–198 tok/s** in this run, while MTP-on held at
  227–251. With MTP off, speed depends on prompt-lookup draft acceptance, which
  varies with the text; decode here is a single 368-token sample. Treat the
  MTP-off rows as one sample, not a stable baseline — the earlier +3.8% MTP
  result did not reproduce either.
* **Retest 2026-12-09 (new MTP head, `252c8a4e`):** MTP-on at 128K is 262.2
  tok/s (was 250.9). Depth now helps: llama.cpp 212.0 / 251.6 / 260.2 at
  n-max 2 / 3 / 4 with identical peak VRAM. See "MTP update" below.

### Basalt-RTX40 v0.3.3 — same prompts

A community Ada fork of Basalt (`FahadAlAlawi/basalt-RTX40`, MIT, v0.3.3) runs
Qwen4-35B-A3B from its own **42.3 GiB NVFP4 `.basalt` pack**, not GGUF. Same
prompt builder, prose question, 368 output tokens, thinking off, 2026-12-07.

| Context | Strata IQ4_XS | Strata Q4_K_XL | Basalt NVFP4 |
|---|---|---|---|
| 32K | 7,154 / 254.3 | — | 8,555 / 200.0 |
| 120K | 7,242 / 250.9 | 7,117 / 216.4 | 10,481 / 183.9 |
| 233K | 6,562 / 227.0 | 6,512 / 186.8 | 10,392 / 155.9 |

Prefill / decode, tok/s.

* **Basalt's prefill is 47-59% higher; Strata's decode is 15-45% higher.** At
  233K Basalt read the prompt in 22.3 s against Strata's ~35 s; Strata generated
  at 227 tok/s against Basalt's 156.
* At 233K Basalt reported `hit=100.0% pcie=0.3%`, 21.0 GB VRAM used (3.1 GB
  free) and ~68 GB RAM: the experts are genuinely resident, the n-gram table in
  RAM.
* The six-problem quality test gives the **same outcome on both engines**: 4/6
  with thinking off (C and E wrong), 6/6 with thinking on.
* Not a pure engine comparison: the Basalt pack is NVFP4 while the Strata rows
  are IQ4_XS / Q4_K_XL GGUF.
* No CUDA 13 toolkit was installed: the CUDA 13 runtime already present for
  torch/Strata was enough. The release binary is unsigned and was run as a
  plain user process.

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
| UD-IQ4_XS | **Strata** + MTP (vision on) | 119,926 | **7,242** | **250.9** | 1.02x / **1.73x** |
| UD-Q4_K_XL | llama.cpp | 120,036 | 2,235 | 86.6 | — |
| UD-Q4_K_XL | **Strata** + MTP (vision on) | 119,930 | **7,117** | **216.4** | **3.18x / 2.50x** |

llama.cpp rows are from 2026-12-05 (text only, measured with the display on the
RTX) and were not re-run; treat the ratios as indicative.

On IQ4_XS prefill is **at parity** and Strata wins decode 1.7x. The large gap
appears on Q4_K_XL, where llama.cpp streams ~20 GB of experts over PCIe while
Strata holds ~99% of them in a GPU cache.

### MTP update (2026-12-09)

Unsloth re-released the MTP draft head on 2026-12-07 (repo revision
`252c8a4e`). `UD-IQ4_XS` and `UD-Q4_K_XL` shard 1 were grafted to it with the
official `MTP/graft_mtp.py`; the resulting sha256 matches Hugging Face
(`9ac1d6d2…` / `df7f699d…`). Strata rebuilt its own `mtp-rt` on 2026-12-08.

Same prompt builder, 30K fill for llama.cpp (32K ctx) / 120K for Strata, 368
output tokens:

| Engine | Arm | Decode | Draft acceptance (per position) |
|---|---|---|---|
| llama.cpp | MTP off | 146.0 | — |
| llama.cpp | old MTP, n-max 2 | 231.1 | 0.897 (1.000 / 0.794) |
| llama.cpp | new MTP standalone `-md`, n-max 2 | 243.1 | 0.992 (1.000 / 0.984) |
| llama.cpp | new MTP grafted, n-max 2 | 244.0 | 0.988 (1.000 / 0.976) |
| llama.cpp | new MTP grafted, n-max 3 | 277.2 | 0.982 (0.989 / 0.978 / 0.978) |
| llama.cpp | new MTP grafted, n-max 4 | **286.8** | 0.920 (1.000 / 0.962 / 0.886 / 0.797) |
| llama.cpp 128K | new MTP grafted, n-max 2 | 212.0 | 0.901 (0.939 / 0.863) |
| llama.cpp 128K | new MTP grafted, n-max 3 | 251.6 | 0.986 (1.000 / 0.978 / 0.968) |
| llama.cpp 128K | new MTP grafted, n-max 4 | 260.2 | 0.990 (1.000 / 0.986 / 0.986 / 0.986) |
| Strata 128K | MTP off | 188.4 | — |
| Strata 128K | new MTP | **262.2** | — |

* The new head moves the gain to draft position 2: **0.794 → 0.984**. That is
  why n-max 2 is no longer the ceiling — depth 3 and 4 now pay off (+14% and
  +3.5%), where the old head made depth 3 slower.
* Strata MTP-on at 128K: 250.9 (2026-12-07) → **262.2**.
* The standalone file and the grafted built-in layer measure the same (243.1
  vs 244.0), so `-md` is only needed to try a head without touching the model
  file.
* At 128K the same depth trend holds with identical peak VRAM (23,390 MiB):
  212.0 / 251.6 / 260.2 for n-max 2/3/4, so `run-speed.ps1` now uses n-max 3.
  Strata's 262.2 and llama.cpp's 260.2 at 128K are within one sample of each
  other (different prompt builders).
* `UD-Q4_K_XL` after the graft: with `--cpu-moe` and a 12 GB expert cache,
  acceptance 1.000 at n-max 3 (32K), 167.5 tok/s decode. Without the forced
  layout the same file collapses to 100.4 prefill / 27.0 decode.
* Still one 368-token sample per cell at temperature 1.0: treat single-arm
  differences under ~5% as noise.

### Real chat-API tests (not just throughput)

A long technical document with four facts planted at 5% / 30% / 62% / 93%,
answered through `/v1/chat/completions` with thinking enabled.

| Test | Prompt | Result | Prefill | Decode | Wall |
|---|---|---|---|---|---|
| Retrieve 4 facts | 110,056 | **4/4 correct** | 7,083 | 145.0 | 16.2 s |
| Report them in order | 85,717 | **4/4 in correct order** | 7,597 | 165.2 | 13.3 s |

### Reasoning effort A/B (2026-12-07)

Six problems with machine-checkable answers (inclusion-exclusion count, LIS
length, CRT, divisor parity, digit sum of 2^100, staircase count). One prompt,
`temperature 0.7` / `top_p 0.9` / `seed 42`, two runs per arm, UD-IQ4_XS at
262,144 with vision on, `strict_model` on.

| Arm | Correct | Reasoning tokens (server) | Wall | Engine decode |
|---|---|---|---|---|
| `off` (no thinking) | **4/6** (C and E wrong) | 0 | 1.3–1.7 s | 341–342 tok/s |
| `high` | **6/6** | 1,783 | 4.9–5.4 s | 365 tok/s |
| `xhigh`, budget 20,000 | **6/6** | 6,046–11,760 | 16.4–32.2 s | 367–369 tok/s |
| `xhigh` + "think >= 10,000 tokens" | **6/6** | 8,937–9,951 | 25.2–26.8 s | 367–372 tok/s |

* Without thinking the model answered `C=820` (correct 269) and `E=136`
  (correct 115); both are arithmetic slips, and both disappear with thinking.
* **`high` is the sweet spot on this task**: 6/6 with 1,783 tokens and 4.9–5.4 s —
  the same correctness as `xhigh` at 3–6x less wall time.
* Thinking costs **10-25x wall time** here; engine decode throughput itself is
  unchanged (341 vs 368 tok/s), so the time goes into more tokens.
* The "minimum 10,000 tokens" instruction **did not force 10,000**: runs used
  8.9k and 9.9k tokens, and the unmodified `xhigh` arm was already 6/6.
  `reasoning_budget_tokens` is a **cap, not a floor** — there is no minimum
  thinking setting in the model.
* Two runs per arm, same seed; six problems is not a general quality benchmark.


### Vision

`--vision yes` with `mmproj-BF16.gguf` in the model folder.

| Test | Image | Prompt | First token | Result |
|---|---|---|---|---|
| Invoice number, total, shape count, region | 13.3 KB PNG | 362 tok | 1.27 s | **4/4 correct** |

Cost for text work, same 131,072 configuration (2026-12-05, display on the RTX):

| | Prefill | Decode | VRAM |
|---|---|---|---|
| text only | 7,176 | 250.4 | 22,036 |
| vision loaded | 6,972 | 253.4 | 22,107 |

Effectively free: ~1–3% (inside noise) and +71 MiB.

Since 2026-12-07 **every benchmark row in this file was run with vision on**;
the 128K IQ4_XS row is 7,242 prefill / 250.9 decode / 21,934 MiB.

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
| **256K speed** | **Strata** | IQ4_XS | 262,144 | 233,816 | **6,562** | **227.0** | 22,132 |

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
7. **MTP is not a free win with the wrong head or depth.** `ngram-mod` stacked
   on MTP made it worse (119.0 → 101.5 tok/s), and the old MTP head returned
   only +3.8% on Strata. The 2026-12-07 head changes that: draft position 2
   acceptance 0.794 → 0.984, and depth 3-4 now helps instead of hurting (see
   "MTP update" above).

---

## Use it

The root launchers are **dry-run by default** — they print the exact command and
exit. Add `-Run` to start; they refuse to start when the port is busy. They
remain the stable baseline MTP profiles; the T4/T5 DFlash2 and GSQ-RCO configs
were tested manually and are documented in those reports and under
`logs/configs/`.

| Need | Launcher | Latest evidence / note |
|---|---|---|
| Fast chat, 128K | `.\strata-speed.ps1 -Run` | Baseline Strata IQ4_XS + int8 KV + MTP; on engine 0.1.83 DFlash2 is **263.0 tok/s** vs MTP 218.6 at 128K (T4) |
| 256K | `.\strata-balanced.ps1 -Run` | Strata IQ4_XS + int8 KV + MTP; DFlash2 238.4 vs 222.1 across all runs, full-368 subset +4.9% at the noise threshold (T4) |
| Quality-first, 24 GB | `.\strata-quality.ps1 -Run` | Baseline Q4_K_XL; on engine 0.1.83 GSQ-RCO-Q4_K_S beats Q4_K_XL and keeps all experts resident (T5); Q4_K_XL prefill −19–25% vs engine 0.1.74 (T3) |
| Codebase, 64K–256K | `.\run-codebase.ps1 -Kb 128 -Run` | llama.cpp b13029 IQ4_XS; b13400 prefill +11–24% on IQ4_XS but decode −4–19% (T1) |
| llama.cpp daily 128K | `.\run-speed.ps1 -Run` | Unsloth b13029 IQ4_XS + MTP n-max 3; keep b13029 as default (T1) |

OpenCode picks updated 2026-12-22 (Strata 0.2.37 / engine 0.1.89):
`strata-qwen4/qwen4-swift-iq3s-262k` = daily Swift MTP, default `#high` /
quick `#off`; `qwen4-iq4xs-262k` = base IQ4_XS + DFlash2 for structured
JSON/code bursts (`#off`); `qwen4-gsq4ks-262k` = GSQ-RCO-Q4_K_S quality-first
/ long-context (`#high` or `#off`); `qwen4-q4kxl-262k` = Q4_K_XL legacy only
(use DFlash2 on 0.1.89). The 2026-12-07 baseline was Q4_K_XL `high` +
8,192 budget; see [docs/profiles.md](docs/profiles.md) and
[Latest update 2026-12-22](#latest-update-2026-12-22).

Full configuration guide: **[docs/profiles.md](docs/profiles.md)** (baseline presets)

Full audit: **[docs/full-audit.md](docs/full-audit.md)**

Cross-read comparison tables and the test backlog: **[docs/comparisons.md](docs/comparisons.md)**

---

## Not proven

* **T5 upstream comparison** — the upstream 406 tok/s claim is from a different
  engine version and prompt; Q4_K_S/Q3_K_XXS were not tested at every context
  or with vision disabled, and Q3_K_XXS's 8.2 GB free VRAM tuning remains
  untested.
* **T6 quality scope** — six-problem smoke only (one run per effort/version),
  no greedy identity/needle test; endpoint versions only, so intermediate
  releases are not isolated.
* **Vision** — one image check (4/4), not a vision benchmark.
* **Quality beyond retrieval** — one needle test at 256K plus the six-problem
  reasoning A/B above; still no scored codebase benchmark. The quant-quality
  claims come from upstream KLD tables.
* **Basalt on other packs or contexts** — one NVFP4 pack, one day, thinking off;
  the engine and the quant differ from the Strata rows at the same time. T6 is
  a fair v0.3.3 vs v0.3.12 A/B on the RadixArk pack only, not a cross-engine
  comparison, and older 241/186 and 183.9/155.9 figures used different
  methods/packs.
* **T1 compiler confound** — b13029 is an Unsloth MSVC build and b13400 is an
  upstream Clang prebuilt; a clean upstream source build has not been tested.
  T1/T2 are single-sample 368-token cells (noise threshold 5%).
* **T3 throughput only** — no quality/needle check was repeated on engine
  0.1.83; T3 measures throughput with 2–3 runs per cell and saw large inter-pass
  variation on Q4_K_XL prefill.
* **T4 coverage** — IQ4_XS only, temperature 0.7, 2 passes × 3 runs per cell;
  DFlash2 not yet tested with Q4_K_XL/GSQ-RCO or vision, and 256K early-stop
  runs mean the full-368 subset is the primary reference.
* **Expert count and attention scale** — the architecture has 256 experts with 8
  active and a sparse indexer (`top_k 2048`), but neither llama.cpp nor Strata
  exposes a knob to change them; the video-style "8 -> 16 experts" and "8x
  attention" tweaks could not be tested here.
* **`--ple q8`** (21.8 GB engram) — untested; upstream reports ~6% lower KLD.
* **UD-IQ3_XXS** — would add ~2 GB headroom for 192K+ at a quality cost.
* **512K**, on any engine.
* **DSpine2** — not supported by any of the three audited engines and not
  benchmarked here. Upstream (`tencent/Qwen4-35B-A3B-DSpine2-b8`, 1.13 GiB
  safetensors draft, block 8) reports mean accepted length 4.02 overall / 5.12
  at 64K–128K (including the target bonus token; not tok/s) via SGLang 1.0.0 +
  `sglang-dspine`; the official FP8 target (~56 GiB) does not fit 24 GB. Local
  probe 2026-12-20: `ready_for_benchmark=false`
  (`results/qwen4-2026-12/dspine-probe-2026-12-20.json`). See
  [docs/engines/dspine.md](docs/engines/dspine.md).
* **PolyStrata** — Phase 0 smoke and Phase 1 throughput only (2026-12-20,
  22 arms × 3 runs / 66 runs incl. custom-`--custom-gguf` GSQ-RCO-Q4_K_S; not
  promoted). Phase 2 quality/lossless checks and Phase 3 switches
  (`--basinkv`, `--kv-block-cache`, QSA env, batching) were not run; Phase 1
  used PolyStrata's default thinking (`high`, since the bench request sends no
  `reasoning_effort`; 4 UD runs ended with `answer_chars=0`), DFlash2 loaded
  as engine-reported `Q4_0`, GSQ-RCO-Q4_K_S was header-matched rather than
  hash-pinned (this release's `qwen4-gsq` family lists only IQ2_S/Q2_K_XL/
  IQ3_XXS/IQ3_S), and prefill drifted downward across runs 2–3. Upstream
  Qwen4 tok/s claims use a different quant (`UD-IQ2_XS`), card (RTX 4090 D),
  OS and prompt builders. See [docs/engines/polystrata.md](docs/engines/polystrata.md)
  and [docs/polystrata-plan.md](docs/polystrata-plan.md).
* **Strata 0.1.84 / 0.1.85 and 0.1.89** — T3–T5 measure local main engine
  0.1.83 on Terminal 0.2.33; the 2026-12-20 update check found upstream v0.2.35
  offering `q4-lite` 0.1.84 / Control 0.1.85. On 2026-12-22 the stack was
  updated directly to **0.2.37 / engine 0.1.89** (feed sequence 163; default
  feed was stale at sequence 162 / v0.2.36) and measured in **T14**
  ([docs/engines/strata-0.1.89.md](docs/engines/strata-0.1.89.md)); the
  intermediate 0.1.84/0.1.85 builds were not separately benchmarked, and the
  legacy matrix rows remain q4-lite 0.1.74 / Terminal 0.2.27
  (`results/qwen4-2026-12/strata-update-check-2026-12-20.json`,
  `results/qwen4-2026-12/strata-update-check-2026-12-22.json`).
* **T14 limits** — matrix n=3 per cell/arm on one machine; Q4_K_XL MTP @128K
  has a 103.3 tok/s outlier; comparisons vs 0.1.83 baselines are directional
  (different run counts/arms); Swift decode is lower than 0.1.83 on one gate
  and one sweep and the cause was not isolated; greedy parity was not repeated
  on 0.1.89; vision QA was not repeated.
* **Post-2026-12-19 upstream changes not benchmarked** — Basalt-RTX40 v0.3.16
  (v0.3.14–16 mostly Mistral/Muse/upstream changes), llama.cpp builds after
  b13400 (latest check b13586 with `--moe-cache-fit`), and viral Qwen4
  derivatives (e.g. `AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF`,
  `SC117/...-abliterated-Strata/Basalt`) are untested here; only the update
  check was recorded in `docs/additional-testing.md`.
* **MTP on/off as a real comparison** — one 368-token sample per cell; MTP-off
  speed depends on prompt-lookup draft acceptance and moved 22% between runs.
  The 2026-12-09 retest used the new head: Strata 128K MTP-on improved, but
  Q4_K_XL was grafted and hash-verified without re-benchmarking.
* **llama.cpp rows under the new hardware state** — not re-run since the display
  moved to the iGPU (2026-12-07).
* **RAM speed in earlier runs** — the reports before 2026-12-07 recorded only
  "128 GB", not the memory clock. The 2026-12-07 retest changed RAM speed,
  display placement, `--vram-reserve-mib` and `--kv-resident` *together*, so no
  measured delta in this file can be attributed to RAM speed alone.

---

## Repo layout

| Path | Contents |
|---|---|
| [`README.md`](README.md) | This summary, latest T1-T6 picks, quick start, caveats |
| [`docs/`](docs/) | [full-audit.md](docs/full-audit.md), [comparisons.md](docs/comparisons.md), [profiles.md](docs/profiles.md), [mtp-and-basalt.md](docs/mtp-and-basalt.md), [additional-testing.md](docs/additional-testing.md), [swift-benchmark.md](docs/swift-benchmark.md), [visual-qa.md](docs/visual-qa.md), [polystrata-plan.md](docs/polystrata-plan.md), [agent-venus-benchmark.md](docs/agent-venus-benchmark.md) |
| [`docs/engines/`](docs/engines/) | [comparison-matrix.md](docs/engines/comparison-matrix.md), [llama-ab.md](docs/engines/llama-ab.md), [dflash-ab.md](docs/engines/dflash-ab.md), [strata-rebaseline.md](docs/engines/strata-rebaseline.md), [strata-dflash2.md](docs/engines/strata-dflash2.md), [strata-0.1.89.md](docs/engines/strata-0.1.89.md), [gsq-rco.md](docs/engines/gsq-rco.md), [basalt-rtx40.md](docs/engines/basalt-rtx40.md), [strata-bringup.md](docs/engines/strata-bringup.md), [dspine.md](docs/engines/dspine.md), [polystrata.md](docs/engines/polystrata.md) |
| [`patches/`](patches/) | [Patch conventions and index](patches/README.md) |
| `run-*.ps1`, `strata-*.ps1` | Dry-run-by-default llama.cpp and Strata profile launchers (`-Run` to start) |
| [`choose-model.bat`](choose-model.bat) | One-file menu launcher for all local models (Strata Qwen4 0.1.89, Basalt v0.3.12, Muse presets, NemoChonk, Loyal) with status/stop/mapping |
| [`scripts/`](scripts/) | Benchmark clients, resource sampler, GGUF readers, preset drivers, portable [config.example.json](scripts/config.example.json), [config-resolve.ps1](scripts/config-resolve.ps1), [probe-dspine.ps1](scripts/probe-dspine.ps1), [bench-dspine.py](scripts/bench-dspine.py), unified [run_cross_engine_eval.py](scripts/run_cross_engine_eval.py) / [run_context_sweep.py](scripts/run_context_sweep.py), T14 [t14-strata-0.1.89.ps1](scripts/t14-strata-0.1.89.ps1) and [swift/t14-swift-0.1.89.ps1](scripts/swift/t14-swift-0.1.89.ps1) |
| [`results/`](results/) | Raw JSON/CSV for every run in this document, T1-T6 and T14 (`results/swift-2026-12/` for Swift; `results/qwen4-2026-12/` for live 2026-12-20 harnesses, probes, update checks and 2026-12-22 T14/strata-0.1.89; `results/polystrata-2026-12/` for PolyStrata Phase 0-1; `results/agent-venus-2026-12/` for the 2026-12-30 Agent-Venus-35BA3B harness runs) |
| [`assets/`](assets/) | `vision-test.png` vision-QA image |
| [`visual-qa/`](visual-qa/) | Two-round visual QA HTML, screenshots, evaluation JSON |
| [`AGENTS.md`](AGENTS.md) | Repo conventions, verification, benchmark protocol, context standard |
| [`llama-server-help.txt`](llama-server-help.txt), [`model-meta.json`](model-meta.json) | Raw `--help` and parsed GGUF metadata evidence |
| `logs/` | Local server/engine logs and launch configs (gitignored) |
| [`LICENSE`](LICENSE) | MIT for scripts/patches; CC BY 4.0 for reports and measurement data |

## Related audit repositories

All four audits run on the same RTX 4090 24 GB + 128 GB machine and share the
context standard:

| Repository | Focus / when to use |
|---|---|
| [`muse-glimmer-1.5-30b-rtx4090-audit`](https://github.com/adeism/muse-glimmer-1.5-30b-rtx4090-audit) | Muse Glimmer 1.5 30B multimodal image/video audit: Q4/Q5 llama.cpp baseline (53.40 / 41.02 tok/s, 6,075 / 891 MiB free), Q4-DFlash (103.14 / 97.42 tok/s), Basalt-RTX40 NVFP4 native DFlash 2 (143.80-152.23 tok/s short-prompt decode, 546.66-547.09 tok/s structured fixture); 32K Q4 daily / 262K Q4 long context. Pick Muse for image/video input or NVFP4/structured speed. |
| [`deepseek-v4.1-flash-1214-rtx4090-audit`](https://github.com/adeism/deepseek-v4.1-flash-1214-rtx4090-audit) | Memory-bound DeepSeek-V4.1-Flash-1214 feasibility (`UD-IQ3_XXS` 394.7 GB; official ISTA-DAS-Coder 178.51 GiB); Strata-only context <=32K; patched Strata 5.97 tok/s mean or official Coder 20.93 tok/s mean. Feasibility/quality work, not a daily driver. |
| [`mistral-5-nano-nemochonk-95b-rtx4090-audit`](https://github.com/adeism/mistral-5-nano-nemochonk-95b-rtx4090-audit) | Mistral 5 Nano / NemoChonk Nano 95B-A7B Preview 8-bit `UD-Q8_K_XL` (MXFP4 experts + BF16 rest) on llama.cpp b13559: 25.43 tok/s warm short-prompt decode, 6/6 six-problem at low/high/max, 4/4 synthetic vision, 2/2 tool calling; 4K/32K calibrated sweep, long tiers TBD. Pick it for 95B-A7B multimodal MoE evaluation on 24 GB VRAM, not as a daily 262K long-context speed driver. |

This Qwen4/Swift audit remains the daily 262K-context coding/agent driver on
this machine (Swift IQ3_S + MTP on Strata 0.1.83); stop one server before
starting another (`:18099` Qwen4 Swift, `:18097` Muse/DeepSeek, `:18096`
Mistral 5 Nano, `:18098` Basalt).

## License

Scripts and patches are licensed under the **MIT License** (Copyright 2026
Ade Ismail). Benchmark reports, documentation, and measurement data are
licensed under **CC BY 4.0**. See [LICENSE](LICENSE).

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

Details, tables and caveats: [docs/mtp-and-basalt.md](docs/mtp-and-basalt.md).
Raw data: `results/mtp-ab-*`, `results/basalt-ab-*`, `results/aider-*`,
`results/benchmark-matrix-2026-12-07.csv`.
