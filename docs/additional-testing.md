# Latest info (as of 2026-12-17) + additional testing plan

This repo stopped at commit `12621ad` (2026-12-09). Since then upstream has moved
fast across every audited engine. This document summarizes what is new, which
hypotheses can now be falsified, and the suggested test order on the same
machine (RTX 4090 24 GB, driver 616.92, display on the iGPU).

## Local machine snapshot (verified 2026-12-17)

| Component | Current local | Audit version (repo) | Latest upstream |
|---|---|---|---|
| llama.cpp | b13029 `19c1e868c` (1.1.1-dev, Unsloth build) | b12966 / b13029 | **v1.2.0 / b13400, 2026-12-16** |
| Strata terminal | 0.2.27 (engine 0.1.74.2) | 0.2.27 / q4-lite 0.1.74 | **0.2.33, 2026-12-16** (Control 0.1.83) |
| Basalt-RTX40 | v0.3.3 (`D:\basalt-rtx40`) | v0.3.3 | **v0.3.12 stable, 2026-12-15** (v0.3.13-beta.1 prerelease, skipped) |
| Unsloth GGUF | HF snapshot `85a51187` (MTP `252c8a4e` already grafted) | same | HF MTP folder + new **DFlash2 GGUFs** |

Verified dry-run clone: `scripts\new-api-key.ps1` then `.\run-speed.ps1` finds
`llama-server.exe`, the IQ4_XS model, and CUDA0 (with the CUDA 13 PATH from
Unsloth's torch; without it `--list-devices` = `(none)` — README trap #6).

## What is new since 2026-12-09

### 1. llama.cpp v1.2.0 (Dec 16) — MoE cache + qwen4exp changed

- MoE cache: lookups/fills inside the graph for small ubatches (#33963), reuse
  of the prefill scratch as cache during decode (#33473), pipelined direct I/O
  and pinned host experts with `-lm auto` (#33698 etc.). This directly touches
  audit findings #1/#4 (`--load-mode none` mandatory, `--moe-cache-mib auto` = 0).
- qwen4exp: K/V row lists for QSA, direct PLE conv, Hadamard-folded weights
  (#34647), fused QKV (#33853), MTP `eh_proj` single matmul (#33702).
- dflash: optional attention biases, mrope sections, sanity checks (#34254…).

### 2. Strata 0.2.32/0.2.33 (Dec 15–16) — single engine + GSQ-RCO K-quants + DFlash2

- Owner decision 2026-12-14 (0.2.32 release): on NVIDIA/Intel/Mac all Qwen4
  runs on the main `strata` engine; `strata-q4-lite` is removed from the
  package. Old configs that still mention `strata-q4-lite` migrate themselves
  on the first Load/update. This audit measured 0.1.74 q4-lite — **the entire
  Strata table needs re-baselining**.
- **ISTA-DASLab GSQ-RCO K-quants** (new in 0.2.32): Q3_K_XXS 3.0bpw/14.46GB,
  Q3_K 3.5/16.61GB, Q3_K_XL 4.0/18.77GB, Q4_K_S 4.5/20.92GB (model file).
  Upstream RTX 4090 claims (engine 0.1.81, 128K context, 16K prompt read,
  127 token answer): Q4_K_S **8,094 / 406 tok/s**, Q3_K_XXS 5,883 / 400.
  Golden-set quality: Q4_K_S top-1 97.1% KL 0.021 vs UD-Q4_K_XL 97.7%/0.015.
  Note: upstream numbers are from Linux + app settings; not yet compared with
  the audit's 120K prompt builder on Windows.
- **DFlash2 for all** (0.2.33): on NVIDIA opt-in `"drafting": "dflash2"`,
  strata (GGUF) default `--spec 6 --draft-conf 0.35`, RadixArk pack
  `e2d5734…` (405.4MB q4_0 / 222.7MB selq4). Bug in 0.2.32: `.strata` tier
  silently fell back to MTP (wrong folder) — fixed in 0.2.33, must check the
  log that the pack is actually loaded.
- Other: `--batch N` (multiple chats at once on the main engine),
  `STRATA_PIPED_CONCURRENT=1` (decode runs while the prompt is being read),
  `STRATA_SPEC_COST=1` on GSQ-RCO IQ2_S/IQ3_S, KV `fp8`/`k8v4` (KL vs fp16:
  int8 0.0070, fp8 0.0080, k8v4 0.0101, q4_0 0.0113 — A6000).

### 3. DFlash2 GGUFs for llama.cpp (Unsloth HF, commit `3260a77…`, ~Dec 9)

`MTP/dflash-Qwen4-35B-A3B-Q8_0.gguf` (431MB) and `-Q4_K_M.gguf` (240MB)
were added to the MTP folder. The docs/comparisons.md statement "no dflash draft
head for Qwen4" **no longer applies** — backlog #4 can now be executed in
full, not just "try the flag, probably rejected".

### 4. Basalt-RTX40 v0.3.3 → v0.3.12 (Dec 5–15)

Relevant for Ada/4090: v0.3.8 restores the v0.3.6 decode path (16-bit tile
0.7.3 is ~18% slower on Ada, back to 266–308 tok/s) + fixes the verify batch
crash; v0.3.12 adds a minimum 700MiB VRAM reserve on Windows/WSL2 (prevents
decode collapse) and a planned MoE tail for GSQ-RCO IQ3_S packs. Pack & config
unchanged → cheap retest. (0.3.13-beta.1 is only POST /shutdown + Gemma 4
fix; skip.)

### 5. Context already covered by the repo (do not repeat)

MTP `1207` Qwen (Dec 7, commit `e45bb95`) + Unsloth graft `252c8a4e` +
2026-12-09 retest (n-max 2/3/4) are already in README/REPORT. The NYU
Shanghai article (Dec 8) only reports the same changes from Qwen's side —
no new numbers for the RTX 4090.

## Additional test plan (priority)

Mandatory method (lessons from the audit): one sample of 368 tokens @ temp 1.0
= noise (<5% means nothing); measure **draft acceptance per position**, not
just tok/s; cross-check with engine logs; `cache_prompt:false`; do not change
4 variables at once; verify the CUDA_Host/CUDA0 buffers before benching.

| # | Test | Hypothesis / what it falsifies | Script / method | Estimate |
|---|---|---|---|---|
| T1 | llama.cpp b13029→v1.2.0 A/B, 32K & 128K, IQ4_XS n-max 2/3/4 + Q4_K_XL `--cpu-moe` | In-graph MoE cache (#33963/#33473) changes the `--load-mode none` & `--moe-cache-mib auto` conclusions; qwen4exp fused-QKV/Hadamard raises prefill | `scripts\retest-mtp.ps1`; compare `--help` vs `llama-server-help.txt` first | ~15 min | ✅ **2026-12-17 done — see `docs/engines/llama-ab.md`** (IQ4_XS prefill +11–24% on b13400, MTP decode −4–19%, Q4_K_XL prefill −55%; `--moe-cache-mib auto` invalid in b13400) |
| T1b | `--load-mode auto` vs `none` on v1.2.0 | New direct-I/O removes the old mmap penalty (61.3→75.8) | change 1 flag from the best T1 arm | ~5 min | ✅ measured on Q4_K_XL: auto still worst, dio ≈ none — hypothesis not proven (see T1 report) |
| T2 | DFlash2 llama.cpp: `-md dflash-Q8_0.gguf --spec-type draft-dflash` vs built-in `draft-mtp`, 32K & 128K | Does DFlash2 (431MB) beat MTP (286.8 @32K / 260.2 @128K)? In Basalt it lost before: 196.3 vs RadixArk MTP 263.3 | `scripts\launch-profile.ps1 -SpecType draft-dflash -MtpFile <dflash.gguf>` + `bench.ps1` | ~10 min (+431MB download) | ✅ **2026-12-17 done — see `docs/engines/dflash-ab.md`**: DFlash2 lost in every equivalent cell (185.5 vs MTP 216.4 @32K b13400; 151.8 vs 251.1 @32K b13029; 128K 123.9 vs 204.0; one non-reproduced 288.9 outlier run). Greedy identical 404/404 |
| T3 | Strata 0.2.27→0.2.33, repeat the 128K/256K matrix (IQ4_XS & Q4_K_XL, int8, MTP on/off, vision on) | Main engine (not q4-lite 0.1.74) shifts the baseline 250.9/262.2 @128K | back up configs first → `strata update` → `scripts\retest-strata.ps1` | ~20 min | ✅ **2026-12-17 done — see `docs/engines/strata-rebaseline.md`**: IQ4_XS prefill +11–15%, decode −4–16%; Q4_K_XL prefill −19–25%, decode −9–11%; VRAM +0.7–1.4 GB; q4_0/fp16 still not winners. (Note: `C:\StrataModels` packs+tokenizer were missing before T3, already regenerated from GGUF + pinned HF tokenizer) |
| T4 | Strata DFlash2 (`"drafting":"dflash2"`, spec 6/conf 0.35) vs MTP spec 3, same prompt | Repeats T2 on the Strata engine; must check log: no fallback to MTP (0.2.32 bug) | run Strata config + `bench-strata.py`; check greedy answers are identical | ~15 min | ✅. **2026-12-19 done — see `docs/engines/strata-dflash2.md`**: IQ4_XS, engine 0.1.83, 2 passes × 3 runs per cell/arm. **128K decode 263.0 vs 218.6 (+20.3%)**, prefill 8,219 vs 7,861 (+4.6%, noise); **256K decode 238.4 vs 222.1 (+7.3%)** all runs, full 368-token subset 232.0 vs 221.1 (+4.9%, noise), prefill on par; VRAM 23.38/23.56 vs 23.92/23.89 GB (−0.2 to −0.5 GiB); acceptance 59.1/54.9% vs 64.0/65.2%. Log: `DFlash2 drafter on ... no MTP layer is loaded (--draft-fallback none)`; MTP `draft layer loaded` Q8_0 926 MiB. Greedy identical byte-for-byte (short + long 4/4 needles). |
| T5 | GSQ-RCO-Q4_K_S (and Q3_K_XXS) on Strata 0.2.33, 120K + 256K prompt, six-problem, needle | 20.92GB file fully resident: decode > IQ4_XS (262) with quality close to Q4_K_XL (which spills)? Upstream claim 406 @16K prompt | `strata launch --model GSQ-RCO-Q4_K_S`; `scripts\ab-reasoning.py`, `real-test.py` | ~30–45 min (+~44GB download) | ✅ **2026-12-17 done — see `docs/engines/gsq-rco.md`**: Q4_K_S all 10,240 experts resident; 120K 7,455/242.7, 233K 6,872/222.2 (prefill −5–7%, decode +2–5% vs IQ4_XS), six-problem high/xhigh 6/6, needle 4/4 at 120K & 233K; Q3_K_XXS prefill 4.1–4.7k but decode 248–292 & VRAM 16.7GB, lower quality (off 0/6, high 5/6, xhigh 6/6); the 406 claim did not reproduce on prose (262–271) but did on reasoning 368–375/421–458 |
| T6 | Basalt v0.3.12 vs today, RadixArk pack, 120K/233K | Restored Ada path raises decode from 183.9/155.9 (v0.3.3) | `D:\basalt-rtx40\run-basalt.ps1` + `ab-basalt.py` | ~20 min | ✅ **2026-12-19 done — see `docs/engines/basalt-rtx40.md`**: fair A/B v0.3.3 vs v0.3.12 on the same RadixArk NVFP4 pack, 3 runs/cell/version, temp 0.7/top_p 0.9/effort none, unique nonce, 368 tok, wait for load to finish. **120K decode 221.3 vs 193.4 (+14.4%)**, prefill 10,758 vs 9,394 (+14.5%); **233K decode 200.3 vs 167.1 (+19.9%)**, prefill 10,577 vs 9,608 (+10.1%); all 0.3.12 runs above all 0.3.3 runs. Acceptance 59.5% vs 53.1% / 59.6% vs 56.0% with fewer drafts offered (808 vs 988 / 812 vs 911). Post-run VRAM ~same (23,736 vs 23,804 MiB @120K; 23,694 vs 23,694 @233K). MTP drafter active in both versions (log `draft layer loaded` 423/571 vs 429/577 MiB; no DFlash2); n-gram/PLE table 20.27 GiB RAM loaded in both versions. Six-problem: none 5/6 (same wrong problem E), high 6/6 both. Old RadixArk v0.3.3 baseline (241/186) used a different method (temp 0.0, default thinking, fixed nonce+cache, readiness race) — not a direct A/B; old pack 183.9/155.9 used a different pack. Idle VRAM 1,636 MiB (final check 1,758 MiB). |
| T7 | Old backlog #5: `ngram-mod` + new MTP n-max 3 | The earlier "worse" result used the old head | `retest-mtp.ps1` with combined SpecType | ~5 min |
| T8 | Backlog #6+: KV sweep including new `fp8`/`k8v4` on Strata main engine | Is fp16 still slower? Does fp8 save VRAM without speed loss? | config `--kv fp8\|k8v4\|int8\|q4_0`, 128K/256K | ~30 min |
| T9 | MTP head Q4_K (1.58GB) vs standalone Q8_0 (`-md`); Strata MTP pack `q4_0` (923→521MB) | Save ±0.4GB VRAM → +193–291 resident experts; same acceptance? | `retest-mtp.ps1 -MtpFile ...Q4_K.gguf`; `qwen4_mtp_rt.py --experts q4_0` | ~10 min |
| T10 | Reasoning A/B `high`/`xhigh` with the new MTP; `--ple q8` (engram swap, KLD −6%) | Is `high` still the sweet spot (6/6, 1,783 tok)? Does Q8_0 engram 21.76GB improve IQ4_XS? | `scripts\ab-reasoning.py`; llama.cpp `--ple <engram-Q8_0>` | ~20 min |
| T11 | Concurrency: Strata `--batch 2/4` + `STRATA_PIPED_CONCURRENT=1` (readers+writers) | Upstream 4090 Linux: main batch ≥ q4-lite; no Windows GGUF data yet | `strata-speed.ps1` new version; unique prompt per stream | ~20 min |
| T12 | 512K feasibility on the Strata main engine (not a production recommendation) | Upstream V100: 1,048,576 cells live, needle 1,035,830 correct. On 4090 24GB with KV pinned in RAM? | `run-512k-feasibility.ps1` (llama) / Strata config 524288 | ~15 min |

## Suggested execution order

1. **T1** (no model download; latest llama build) → 2. **T2** (download 431MB) →
3. **T3** (`strata update` — one shot, after the old baseline is recorded) →
4. **T4** → 5. **T6** (Basalt, separate engine) → 6. **T5** (largest download,
   highest value if successful) → the rest T7–T12 as time allows.

## 2026-12-20 addendum (no new throughput rows)

The snapshot above was captured before T1–T6 completed (see `README.md` and
`docs/engines/` for those results). New probes/plans added on 2026-12-20:

- **T13 — DSpine2 Qwen4 bring-up (blocked):** no support in `llama.cpp`,
  `Strata` or `Basalt-RTX40`; the only official path is SGLang 1.0.0 +
  `sglang-dspine` (not installed) and the target sizes (~106 GiB BF16 /
  ~56 GiB FP8 / ~44 GiB NVFP4 incl. PLE) do not fit 24 GB. Read-only probe:
  `results/qwen4-2026-12/dspine-probe-2026-12-20.json`
  (`ready_for_benchmark=false`); tooling:
  [`../scripts/probe-dspine.ps1`](../scripts/probe-dspine.ps1) and
  [`../scripts/bench-dspine.py`](../scripts/bench-dspine.py) (mock-tested
  only; no launcher while upstream `DSPINE` vs `DSPINE2` naming differs).
  Notes: [`engines/dspine.md`](engines/dspine.md).
- **T14 — Strata update check / re-benchmark on newer engines:** local install
  is Terminal 0.2.33 / engine 0.1.83 (T3–T5 already measure 0.1.83);
  `0.1.74` remains installed. Upstream latest `v0.2.35` (2026-12-19) offers
  `q4-lite` 0.1.84 for Windows CUDA 13 and Control 0.1.85 (new 0.1.85 Qwen4
  engines are AMD/Mac only). No throughput rows on 0.1.84/0.1.85 yet.
  Evidence:
  [`../results/qwen4-2026-12/strata-update-check-2026-12-20.json`](../results/qwen4-2026-12/strata-update-check-2026-12-20.json).
- **T15 — PolyStrata Qwen4 bring-up (Phase 0 smoke passed and Phase 1
  throughput matrix complete 2026-12-20; Phase 2–3 pending):** Windows CUDA 13
  release `v0.2.20-poly.16` archive `strata-poly-windows-x64-5b8b827ef8390f97.zip`
  (121,854,879 bytes, SHA-256 `0c88edbc…`); `strata-poly` 0.1.66 installed
  isolated at `D:\polystrata`; local `UD-IQ4_XS` / `UD-Q4_K_XL` shards verified
  against pinned Unsloth revision `3260a77d…` (no re-download); local
  `GSQ-RCO-Q4_K_S` installed via `--custom-gguf` (this release's
  `--family qwen4-gsq` lists only IQ2_S/Q2_K_XL/IQ3_XXS/IQ3_S; header-matched,
  shared PLE shard hardlinked). Phase 1: **22 arms × 3 runs = 66 runs, 0
  failures** (32K/64K/128K/256K; MTP, DFlash2, `--no-draft`); 128K IQ4_XS MTP
  4,810.4 / 181.3 and DFlash2 5,116.4 / 195.8 vs Strata 0.1.83 T4 7,860.5 /
  218.6 and 8,219.4 / 263.0; 256K IQ4_XS MTP 4,819.5 / 169.7 and DFlash2
  5,033.1 / 170.0; Q4_K_XL 128K MTP 5,084.0 / 162.6, DFlash2 5,491.6 / 190.2;
  256K Q4_K_XL MTP 5,347.5 / 147.8, DFlash2 5,670.0 / 166.8; GSQ-RCO-Q4_K_S
  128K MTP 5,443.0 / 175.6, DFlash2 5,617.0 / 184.4, `--no-draft`
  5,465.4 / 137.4; 256K MTP 5,035.2 / 151.5, DFlash2 5,359.1 / 170.7 (vs T5
  Strata 120K 7,455 / 242.7, 233K 6,872 / 222.2). Not promoted (no throughput
  advantage vs current Strata 0.1.83); default thinking `high` caveat (no
  `reasoning_effort` sent; 4 UD runs ended `answer_chars=0`, none GSQ),
  DFlash2 engine label `Q4_0`, prefill drift across runs. Report:
  [`engines/polystrata.md`](engines/polystrata.md); raw:
  `results/polystrata-2026-12/`; plan/handoff:
  [`polystrata-plan.md`](polystrata-plan.md).

## 2026-12-22 addendum — T14 done (Strata 0.2.37 / engine 0.1.89); upstream update check

- **T14 — Strata 0.2.33/0.1.83 -> 0.2.37/0.1.89 (DONE, measured 2026-12-22):**
  official stack updated via explicit
  `--feed https://github.com/Niko1221/Strata/releases/download/v0.2.37/strata-feed.json`
  (sequence 163; default feed was stale at sequence 162 / v0.2.36). Engine
  0.1.89 installed and 0.1.83 retained. Report:
  [`engines/strata-0.1.89.md`](engines/strata-0.1.89.md); raw:
  `results/qwen4-2026-12/t14-strata-0.1.89-2026-12-22.json`,
  `results/qwen4-2026-12/strata-0.1.89/`. Matrix 36/36 runs: prefill +5.4-10.5%
  vs 0.1.83 comparable MTP arms; DFlash2 vs MTP on 0.1.89 wins Q4_K_XL
  (+22.8% decode @128K, +9.7% @256K) and IQ4_XS 128K (+10.7%), par on IQ4_XS
  256K and GSQ-RCO; Swift eval all pass, sweep 7/7 OK with native `/tokenize`,
  prefill +3.7-10.9% at 64K-256K, decode lower than 0.1.83 and VRAM peak
  20,295 MiB / 3,844 free.
- **Update check notes (2026-12-22):** upstream latest is **Strata v0.2.37**
  (2026-12-21), offering Qwen4 engine 0.1.89 / Control 0.1.89; local is now
  on that. **Basalt-RTX40 v0.3.16** (2026-12-21), **llama.cpp b13586**
  (2026-12-22, 186 commits since b13400; relevant additions `--moe-cache-fit`,
  DFlash2 copy/repeat fixes, `--kv-offload-dir`) are upstream but NOT yet
  downloaded/benchmarked here. **MTP/Unsloth**: `Qwen/Qwen4-35B-A3B` last
  update 2026-12-08 (MTP 1207) and `unsloth/Qwen4-35B-A3B-GGUF` revision
  `3260a77d` last commit 2026-12-09 (adds DFlash2 GGUFs); no newer MTP head.
  **PolyStrata** latest remains `v0.2.20-poly.16` (already Phase 1 tested).
- **Viral Qwen4 derivatives (not tested here; must be separate from base
  baselines):** `AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF` (4,615 likes /
  16.5M downloads at check; Strata 0.2.37 also offers opt-in AtomicChat
  Uncensored v6 builds), `SC117/Qwen4-35B-A3B-abliterated-UD-GGUF` (1,667
  likes), `orcarouter/...-abliterated-GGUF` (1,903), `nokeepai/...-Unbound-GGUF`
  (822), `SC117/...-abliterated-Strata` (822) and `...-Basalt` (151),
  `strata-engine/Qwen4-35B-A3B-Strata` (1,312 for `.strata` tiers v3),
  `jesdga/Qwen4-35B-A3B-Basalt` (1,100), and coding/multilingual derivatives
  (`banyohavlusu23/...Fable-5-Coding-Distilled-GGUF`, `LPFchan/...Multilingual-Fix-LoRA`,
  `Yanyun233/...Pi-Agent-v4-Basalt`, `hotdogs/...Multilingual-Fix-Basalt`).
- **Still open:** T7 (`ngram-mod`+MTP), T8 (KV sweep; Strata 0.1.89 `fp8/k8v4/q4_0`,
  Basalt `k8v4/q4_0/nvfp4/int8`), T9 (MTP head variants), T10 (reasoning A/B +
  `--ple q8`), T11 (concurrency `--batch`/`--parallel`), T12 (512K feasibility),
  greedy parity re-check on 0.1.89, Swift decode follow-up, Basalt v0.3.16
  retest, llama.cpp b13586 test.

## 2026-12-31 addendum — T16 done (Strata 0.2.47 / engine 0.1.99, Unsloth Dynamic v3.5) and T17 done (Basalt v0.3.20)

- **Strata update:** local 0.2.46 / Control 0.1.98 / Qwen4 engine 0.1.97 ->
  **0.2.47 / Control 0.1.99 / Qwen4 engine 0.1.99** via explicit
  `--feed https://github.com/Niko1221/Strata/releases/download/v0.2.47/strata-feed.json`
  (sequence 173; default feed sequence 172 offered 0.2.46/0.1.97, already
  installed). Engine 0.1.97 retained; Control 0.1.99 is stock upstream (the
  agent-venus fork patch in Control 0.1.98 is not carried over; 0.1.98 folder
  retained). Logs `logs/strata-update-20261231-*`; backup
  `logs/configs/backup-strata-0.2.46-20261231/` (47 files).
- **T16 — Unsloth Dynamic v3.5 `UD-Q4_K_XL` vs old revision on engine
  0.1.99 (DONE):** old `3260a77d`/snapshot `85a51187` vs v3.5 `e1bd2361`
  (shard 1 25,096,552,544 B, +377 MB; `token_embd` IQ4_NL->Q8_0, `output`
  Q6_K->Q8_0; `blk.40` MTP bytes byte-identical; `UD-IQ4_XS` unchanged by
  v3.5). 24 runs: 128K/256K x DFlash2/MTP x n=3. **Speed neutral within
  noise:** DFlash2 prefill +6.4% @128K (marginal; without old run1 outlier
  +0.1%), +3.6% @256K; MTP +0.2%/-0.9%; decode +1.8..+2.6% (all <5%);
  acceptance DFlash2 +1.6/+1.4 pp, MTP -2.6/-5.3 pp; VRAM ~17.1 GiB both.
  Quality: needle 4/4 both cells; six-problem high old 6/6,6/6 vs v3.5
  5/6,6/6, xhigh 6/6 both, off noisy (4,4 vs 5,3); reasoning tokens in the
  n=2 high/xhigh samples trend lower on v3.5 (high ~1,241 vs ~2,368 est;
  xhigh ~640 vs ~1,312) but variance too large to confirm the 10-20% claim;
  strict JSON old 1/2 valid vs v3.5 0/2 (both v3.5 replies wrapped in a
  markdown fence); greedy long 233K identical (`565339bc...`), short both
  `FINAL: 180` but text differs. **Engine 0.1.99 caveat:** Q4_K_XL opened
  only 5,019/10,240 expert slots (49%) leaving ~8.4-8.6 GiB VRAM free; same
  for both variants, so absolute numbers are not comparable to T14 (0.1.89,
  ~23.6 GiB). Report: [`engines/strata-q4kxl-v35.md`](engines/strata-q4kxl-v35.md);
  raw `results/qwen4-2026-12/t16-strata-0.1.99-2026-12-31.json`,
  `t16-*-run*.json`, `t16q-*`, `logs/t16-*.engine.log`.
- **T17 — Basalt-RTX40 v0.3.12 -> v0.3.20 on RadixArk NVFP4 (DONE):**
  v0.3.20 zip SHA-256 `7e06b403...f8e577`, extracted to
  `D:\basalt-rtx40\v0.3.20\...`, own `.venv` via `uv sync` (pillow 13.0.0;
  old shared venv pillow 12.3.0 refused). Same-day re-run of both versions,
  12 runs: **prefill +8.8% @120K (12,376.1 vs 11,373.7)** and **+8.1% @233K
  (12,424.0 vs 11,488.5)**; decode +1.6%/-1.5% (noise); **load to ready
  32.4/34.5 s vs 47.7/48.7 s (-32%/-29%)**; VRAM slightly lower; needle 4/4
  both, six-problem high 6/6 all samples (none noisy both), greedy long
  identical, short same `FINAL: 180` different wording. KV sweep on v0.3.20:
  `k8v4`, `q4_0`, `nvfp4`, experimental `k8v5` all load/run (KV VRAM at 256K:
  int8 3.2 GiB, k8v4 2.6, q4_0 2.0, nvfp4 2.0, k8v5 2.9); prefill +2-5%
  vs int8 (noise-level), nvfp4 233K decode 196.2 vs 185.5 (+5.8% indicative),
  greedy long identical all formats. Report:
  [`engines/basalt-v0.3.20.md`](engines/basalt-v0.3.20.md); raw
  `results/t17-basalt-2026-12-31.json`, `t17-*`, `t17kv-*`.
- **Upstream check 2026-12-31:** Strata latest **v0.2.47** (engine 0.1.99,
  local now on it); Basalt-RTX40 latest **v0.3.20** (local staged as
  v0.3.20 alongside v0.3.12/v0.3.3); Unsloth Qwen4 GGUF latest
  **e1bd2361 / Dynamic v3.5** (Dec 28-29); llama.cpp/PolyStrata not re-checked
  this day (last known b13586 / v0.2.20-poly-16 untested locally).
- **Still open:** T7 (`ngram-mod`+MTP), T8 Strata KV sweep (`fp8/k8v4/q4_0`
  on 0.1.99; Basalt KV sweep now done on v0.3.20), T9 (MTP head variants),
  T10 (reasoning A/B + `--ple q8`), T11 (concurrency), T12 (512K feasibility),
  llama.cpp b13586, PolyStrata Phase 2-3, engine-0.1.99 re-check of
  IQ4_XS/GSQ/Swift + greedy parity (T16 covered only Q4_K_XL), v3.5
  `UD-Q3_K_XL`/`UD-IQ3_S`/`UD-IQ3_XXS` candidates, Basalt KV quality/greedy
  identity deeper than the short/long greedy check.

## Sources

- This repo: commit `12621ad` (2026-12-09); original backlog in `docs/comparisons.md` §4.
- llama.cpp v1.2.0 (2026-12-16): https://github.com/ggml-org/llama.cpp/releases/tag/v1.2.0
- Strata v0.2.32 (2026-12-15) & v0.2.33 (2026-12-16):
  https://github.com/Niko1221/Strata/releases — technical details:
  `docs/QWEN4_35B.md` in the Strata repo (§5 KV, §9 MTP sidecar, §13 DFlash2, §14 GSQ-RCO)
- Unsloth HF `MTP/` (DFlash2 GGUF commit `3260a77…`; MTP README B200 benchmark):
  https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/main/MTP
- Unsloth docs Qwen4 (last edited 2026-12-08): https://unsloth.ai/docs/models/qwen4
- Basalt-RTX40 v0.3.8/v0.3.12/v0.3.13-beta.1 (Dec 2026):
  https://github.com/FahadAlAlawi/basalt-RTX40/releases
- NYU Shanghai RITS (2026-12-08, MTP 1207 context): https://rits.shanghai.nyu.edu/ai/qwen-quietly-replaced-the-drafter-that-makes-qwen4-fast/
