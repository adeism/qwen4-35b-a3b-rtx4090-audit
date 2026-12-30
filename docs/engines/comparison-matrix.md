# Cross-Engine Comparison Matrix — Qwen4-35B-A3B on RTX 4090 (24 GB)

This reference compares every engine/stack measured in this repository
(`llama.cpp` b13029/b13400, `Strata` 0.2.27/q4-lite 0.1.74 and 0.2.33/0.1.83
with MTP/DFlash2/GSQ-RCO/Swift, and `Basalt-RTX40` v0.3.3/v0.3.12). Every
number below is copied from the measured reports in this repository; upstream
claims are not treated as local measurements.

Sources:

- [README](../../README.md) - baseline summary, T1-T6 summary, use-case picks
- [Full baseline audit](../full-audit.md) — llama.cpp and Strata baseline
- [Comparisons](../comparisons.md), [Profiles](../profiles.md)
- [MTP and Basalt](../mtp-and-basalt.md)
- [T1 llama.cpp A/B](../engines/llama-ab.md), [T2 DFlash2 A/B](../engines/dflash-ab.md)
- [T3 Strata re-baseline](../engines/strata-rebaseline.md),
  [T4 Strata DFlash2](../engines/strata-dflash2.md),
  [T5 GSQ-RCO](../engines/gsq-rco.md), [T6 Basalt-RTX40](../engines/basalt-rtx40.md),
  [T14 Strata 0.1.89](../engines/strata-0.1.89.md)
- [Swift benchmark](../swift-benchmark.md), [Visual QA](../visual-qa.md)
- [DSpine2 status (blocked)](../engines/dspine.md),
  [PolyStrata report (Phase 0–1)](../engines/polystrata.md),
  [PolyStrata plan](../polystrata-plan.md)
- [Additional testing backlog](../additional-testing.md)
- Raw data: `results/`, `results/swift-2026-12/`, and
  `results/qwen4-2026-12/` (live 2026-12-20 probes/harness outputs)
- Sibling audits on the same RTX 4090: [Muse Glimmer 1.5 30B](https://github.com/adeism/muse-glimmer-1.5-30b-rtx4090-audit), [DeepSeek-V4.1-Flash-1214](https://github.com/adeism/deepseek-v4.1-flash-1214-rtx4090-audit), [Mistral 5 Nano / NemoChonk 95B-A7B](https://github.com/adeism/mistral-5-nano-nemochonk-95b-rtx4090-audit)

---

## 1. Support and Readiness Matrix

| Dimension | `llama.cpp` (Unsloth b13029 / upstream b13400) | `Strata` (q4-lite 0.1.74 / 0.2.33 engine 0.1.83; Swift; GSQ-RCO) | `Basalt-RTX40` (v0.3.3 / v0.3.12) |
|---|---|---|---|
| **Native model support** | Qwen4-35B-A3B hybrid SSM + sparse-attention MoE GGUFs (`UD-IQ4_XS`, `UD-Q4_K_XL`, 41 blocks, 1M native context) with MTP draft head. b13029 (1.1.1-dev) kept as daily default; b13400 (1.2.0) adds newer prefill but loses decode; `--moe-cache-mib auto` rejected by b13400. | Strata terminal 0.2.33 with q4-lite engine 0.1.83 (0.1.74 still installed) supports Qwen4 GGUF/setup configs `UD-IQ4_XS`, `UD-Q4_K_XL`, GSQ-RCO-Q4_K_S/Q3_K_XXS, and Swift `UkisAI-GSQ-RCO-IQ3_S` + MTP. DFlash2 pack tested (T4). Strata `setup.py` 0.1.83 used for GSQ-RCO; pip stamp workaround documented in T5. | Basalt-RTX40 vendor releases v0.3.3 and v0.3.12 on the RadixArk `Qwen4-35B-A3B-RadixArk-NVFP4.basalt` pack (45,373,380,949 bytes; served model `Qwen4-35B-A3B RadixArk NVFP4`); MTP sidecar inside pack (`--spec 8`). |
| **Model format** | Unsloth GGUF (shared HF snapshot `85a51187...`; `UD-IQ4_XS` 29.84 GiB and `UD-Q4_K_XL` 33.75 GiB; `mmproj-F16.gguf` 899,283,200 bytes / `mmproj-BF16.gguf` 902,822,144 bytes) plus grafted MTP head (Dec 7 head revision `252c8a4e...`; shard-1 hashes match Unsloth `3260a77d...`). | Strata packs under `<STRATA_MODELS_DIR>` / `<STRATA_DATA_DIR>` (CONVERTED packs + GGUF trunks): `UD-IQ4_XS` 21.2 GB weights; `Q4_K_XL` ~22.8 GB; GSQ-RCO-Q4_K_S all 10,240 experts resident (~22.8 GB used); Swift IQ3_S pack in `<STRATA_DATA_DIR>`; GSQ-RCO Q3_K_XXS 16.7 GB VRAM. | Custom `.basalt` pack (42.3 GiB NVFP4). |
| **Vision (`mmproj`) & video** | `--mmproj mmproj-F16.gguf`; vision test 4/4 correct on 13.3 KB PNG (first token 1.27 s); vision cost +71 MiB VRAM and ~1-3% throughput (inside noise). Video not reported. | `--vision yes` with `mmproj-BF16.gguf`; every Strata row since 2026-12-07 ran vision on; Vision 4/4; Swift visual QA 2-round loop (HTTP 200, 4.847 s total; Round 2 all 4 checks). Strata's own picture-reader fetch failed (`pictures are off`) so `mmproj-BF16.gguf` must be placed manually. | `--vision dynamic`; vision not benchmarked in T6 (six-problem smoke only). |
| **Speculative decoding** | MTP built-in/grafted (`-md` standalone same as built-in: 243.1 vs 244.0 tok/s) with n-max depths; **DFlash2 loses in every equivalent cell** (T2: 32K b13029 151.8 vs 251.1 MTP; 128K b13029 147.7 vs 219.8; b13400 123.9 vs 204.0) and is rejected for llama.cpp. `ngram-mod` + MTP made it worse (119.0 -> 101.5 tok/s). | Strata MTP on: IQ4_XS 131K 250.9 tok/s, 262K 227.0 tok/s (0.1.74); on 0.1.83 DFlash2 beats MTP at 128K (263.0 vs 218.6 tok/s, +20.3%) and is on par/slightly ahead at 256K (238.4 vs 222.1 all runs, +7.3%; full-368 subset +4.9% noise; T4). Swift uses native MTP (not DFlash2). | Both versions use MTP `--spec 8` (no DFlash2 in the pack); T6 acceptance 59.5% (v0.3.12) vs 53.1% (v0.3.3) @120K, 59.6% vs 56.0% @233K. |
| **Max tested context** | Context curve to 149,248-token pool (actual filled 2,000-120,036; 1M native untested; 512K not pursued outside model envelope). LLM baseline: 120,036 tokens at 2,235 tok/s prefill / 86.6 decode. T1 32K/128K; T2 32K/128K. | Strata 131,072 and 262,144 tested (actual ~119.9K / 233.8K tokens); T5 GSQ-RCO 16K/120K/233K; Swift default 262,144, 350K/450K feasibility 4/4 with prefill 5,620-6,263 tok/s; 512K not pursued. | T6 120K (`max-context 131072`, actual 119,935-119,937 tokens) and 233K (`max-context 262144`, actual 233,823-233,825 tokens); 512K untested. |
| **Setup effort** | Prebuilt Unsloth b13029 and upstream prebuilt b13400; CUDA 13 runtime from Unsloth torch `lib` must be on PATH or llama.cpp silently falls back to CPU. No compile. | Official Strata terminal setup 0.2.33 / engine 0.1.83; `setup.py` plus `strata install`; root `strata-*.ps1` and `scripts/swift/start_strata_*.ps1` helpers; GSQ-RCO install required the local pip-stamp workaround from T5. | Prebuilt vendor binaries v0.3.3 and v0.3.12 (`basalt.exe`, 206,982,144 bytes vs 210,572,800 bytes); `basalt-rtx40` Python venv and CUDA DLL path; T6 script manages start/stop/readiness. No local compile/patch. |

---

## 2. Controlled vs Engine-Native Performance Matrix

### 2.1 Controlled A/B results (same method, one variable changed)

All numbers below come from the T-series reports and are explicitly paired
A/B comparisons; note the caveats in the reports (single-sample cells, compiler
confound in T1, cross-quant limits).

| Test | Controlled variable | Arm A | Arm B | Result (verbatim from report) | Source |
|---|---|---|---|---|---|
| T1 | llama.cpp build | b13029 Unsloth MSVC | b13400/v1.2.0 upstream Clang prebuilt | IQ4_XS prefill **+11-24%** (7/7 arms), MTP decode **-4-19%** (7/7 arms) on b13400; Q4_K_XL `--cpu-moe` prefill **-55%** (2,402 -> 1,081 tok/s @32K); `--moe-cache-mib auto` rejected; `--load-mode none/dio/auto`: auto worst. Keep b13029 default. | [llama-ab.md](llama-ab.md) |
| T2 | llama.cpp drafter | MTP | DFlash2 GGUF | **DFlash2 loses every equivalent cell**: 32K b13029 151.8 vs 251.1; b13400 185.5 vs 216.4; 128K b13029 mean 147.7 vs 219.8 (one non-reproduced 288.9 outlier), b13400 123.9 vs 204.0; Q4_K_M no better; greedy output byte-identical (404/404 chars). | [dflash-ab.md](dflash-ab.md) |
| T3 | Strata engine version | q4-lite 0.1.74 | main engine 0.1.83 | IQ4_XS prefill **+11-15%**, decode **-4-16%**; Q4_K_XL prefill **-19-25%**, decode **-9-11%**; VRAM **+0.7-1.4 GB**. | [strata-rebaseline.md](strata-rebaseline.md) |
| T4 | Strata drafter (engine 0.1.83) | MTP | DFlash2 | 128K decode **263.0 vs 218.6 (+20.3%)**, prefill 8,219 vs 7,861 (+4.6% noise), VRAM 23,381 vs 23,922 MiB; 256K decode **238.4 vs 222.1 (+7.3%)**, full-368 subset 232.0 vs 221.1 (+4.9% at noise), VRAM 23,564 vs 23,892 MiB; greedy answers byte-identical. | [strata-dflash2.md](strata-dflash2.md) |
| T6 | Basalt engine version on same RadixArk NVFP4 pack | v0.3.3 | v0.3.12 | **120K decode 221.3 vs 193.4 (+14.4%)**, prefill 10,757.8 vs 9,394.3 (+14.5%); **233K decode 200.3 vs 167.1 (+19.9%)**, prefill 10,577.4 vs 9,607.8 (+10.1%); acceptance 59.5% vs 53.1% / 59.6% vs 56.0%; VRAM ~same (23,736 vs 23,804 MiB @120K; 23,694 both @233K); quality none 5/6, high 6/6 both. | [basalt-rtx40.md](basalt-rtx40.md) |
| T14 | Strata engine 0.1.83 -> 0.1.89 and DFlash2 vs MTP on 0.1.89 (n=3/cell/arm) | historical 0.1.83 rows / MTP | 0.1.89 rows / DFlash2 | Prefill +5.4-10.5% vs 0.1.83 comparable MTP rows. On 0.1.89: IQ4_XS 128K DFlash2 8,795.5/257.0 vs MTP 8,635.6/232.1 (+10.7% decode), 256K 7,900.0/230.0 vs 7,704.2/219.8 (+4.7%, noise); Q4_K_XL 128K DFlash2 6,529.7/208.3 vs MTP 5,904.9/169.6 (+22.8% decode), 256K +9.7%; GSQ-RCO-Q4_K_S parity (128K 8,284.7/240.8 vs 8,058.5/241.4; 256K 7,312.4/222.4 vs 7,383.8/215.5) with -0.3 GiB DFlash2 VRAM. Swift IQ3_S+MTP eval all pass, decode gate 296.9 vs 328.5 on 0.1.83 (-9.6%); sweep 7/7 OK, prefill +3.7-10.9% at 64K-256K, filled decode lower, VRAM peak 20,295 MiB. | [strata-0.1.89.md](strata-0.1.89.md) |
| T16 | Strata 0.2.47 / engine 0.1.99 + Unsloth Q4_K_XL revision | old `3260a77d` | Dynamic v3.5 `e1bd2361` | **Speed neutral within noise:** DFlash2 prefill +6.4% @128K (marginal; -0.1% without old run1 outlier), +3.6% @256K; MTP +0.2%/-0.9%; decode +1.8..+2.6% (all <5% noise); acceptance DFlash2 +1.6/+1.4 pp, MTP -2.6/-5.3 pp; VRAM ~17.1 GiB both. Quality: needle 4/4 both; high 6/6,6/6 old vs 5/6,6/6 v3.5, xhigh 6/6 both, off noisy; reasoning tokens trend lower on v3.5 in n=2 samples (variance too large to confirm 10-20%); strict JSON old 1/2 vs v3.5 0/2 (markdown fence); greedy long identical, short same answer different text. Engine 0.1.99 leaves ~8.5 GiB VRAM free on Q4_K_XL (49% slots) - absolute numbers not comparable to T14. | [strata-q4kxl-v35.md](strata-q4kxl-v35.md) |
| T17 | Basalt engine version on same RadixArk NVFP4 pack (same-day re-run of both) | v0.3.12 | v0.3.20 | **120K prefill 12,376.1 vs 11,373.7 (+8.8%)**, **233K 12,424.0 vs 11,488.5 (+8.1%)**; decode 208.3 vs 205.0 (+1.6%, noise) / 185.5 vs 188.4 (-1.5%, noise); load-to-ready 32.4 vs 47.7 s (-32%) / 34.5 vs 48.7 s (-29%); VRAM post 17,735 vs 17,919 / 18,195 vs 18,519 MiB; needle 4/4 both cells, six-problem high 6/6 all samples (none noisy), greedy long byte-identical; KV sweep v0.3.20: all of `k8v4`/`q4_0`/`nvfp4`/`k8v5` run (KV 2.0-2.9 vs 3.2 GiB at 256K), prefill +2-5% over int8 (noise-level), greedy long identical. | [basalt-v0.3.20.md](basalt-v0.3.20.md) |

### 2.2 Cross-engine indicative matrix (not a single-variable A/B)

| Use case / metric | llama.cpp b13029 | Strata 0.1.83 / Swift / GSQ-RCO | Basalt-RTX40 v0.3.12 |
|---|---:|---:|---:|
| 32K / 128K short-prompt or fill | Baseline IQ4_XS + MTP: 110,056 tokens **7,083 prefill / 145.0 decode**; Q4_K_XL 120,036 **2,235 / 86.6**; 128K IQ4_XS MTP n-max 4 **260.2 tok/s** decode; best 32K b13029 MTP n-max 4 **286.8 tok/s** | Strata q4-lite 0.1.74 IQ4_XS 119,926 **7,242 / 250.9**; Q4_K_XL 119,930 **7,117 / 216.4**; engine 0.1.83 DFlash2 @128K **263.0 decode / 8,219 prefill**; GSQ-RCO-Q4_K_S 120K **7,455 / 242.7** | v0.3.3 @32K **8,555 / 200.0**, @120K **10,481 / 183.9**; v0.3.12 @120K **10,757.8 / 221.3** |
| 256K-ish context | llama.cpp Q4_K_XL 248,041 filled: **1,754 prefill / 61.3 decode**, VRAM 23,167 MiB; IQ4_XS 256K Strata comparison | Strata q4-lite IQ4_XS 233,816 **6,562 / 227.0**, VRAM 22,132 MiB; 0.1.83 DFlash2 @256K **238.4 decode** (full-368 232.0), VRAM 23,564 MiB; GSQ-RCO-Q4_K_S 233K **6,872 / 222.2**, VRAM ~22.8 GB used; Swift MTP 350K/450K 4/4 prefill **5,620-6,263 tok/s** | v0.3.12 @233K **10,577.4 prefill / 200.3 decode**, VRAM 23,694 MiB |
| Structured JSON / Swift vs base | llama.cpp not in Swift suite | Base `UD-IQ4_XS` + DFlash2 JSON decode **396.6-419.2** vs Swift **339.2-367.4** (+10-15% base); prose decode Swift +4-8% vs base (242.9 vs 232.7 @128K); Swift 10-turn cache hit **90.3%**, median TTFT **1.69-1.71 s**; six-problem Swift **6/6, 1,399 reasoning tokens** | Not tested in Swift suite |
| Reasoning effort A/B (Qwen4) | Strata 262K IQ4_XS: `off` 4/6 (1.3-1.7 s), `high` 6/6 (1,783 reasoning tokens, 4.9-5.4 s), `xhigh` 6/6 (6,046-11,760 tokens, 16.4-32.2 s) | Same suite; `high` is the sweet spot (6/6, 1,783 tokens) | T6 six-problem smoke only: none 5/6, high 6/6 (both versions) |
| Vision | 4/4 on 13.3 KB PNG (1.27 s first token); +71 MiB VRAM | `--vision yes`; 4/4; Swift 2-round visual QA passed | `--vision dynamic` not benchmarked |

**Context and noise rules:** differences below **5%** are noise; T1/T2 are
single-sample 368-token cells; T4 is 2 passes × 3 runs per cell/arm; T6 is 3
runs per cell/version; T14 is 3 runs per cell/arm on engine 0.1.89 and compares
0.1.89 arms directly plus directional historical 0.1.83 baselines. Cross-engine
rows differ in quant (GGUF vs Strata pack vs RadixArk NVFP4), KV/spec settings
and prompts, so treat them as indicative, not controlled A/B.

### 2.2b Strata 0.1.89 update (T14, 2026-12-22; 3 runs/cell/arm)

| Quant | Cell | DFlash2 prefill / decode | MTP prefill / decode | DFlash2 vs MTP | Post-run VRAM D/M MiB |
|---|---|---:|---:|---|---:|
| `UD-IQ4_XS` | 128K | **8,795.5 / 257.0** | 8,635.6 / 232.1 | +1.9% / **+10.7%** | 22,949 / 23,469 |
| `UD-IQ4_XS` | 256K | **7,900.0 / 230.0** | 7,704.2 / 219.8 | +2.5% / +4.7% (noise) | 23,152 / 23,671 |
| `UD-Q4_K_XL` | 128K | **6,529.7 / 208.3** | 5,904.9 / 169.6 | +10.6% / **+22.8%** | 23,606 / 23,651 |
| `UD-Q4_K_XL` | 256K | **5,885.8 / 188.5** | 5,580.5 / 171.8 | +5.5% / **+9.7%** | 23,556 / 23,494 |
| `GSQ-RCO-Q4_K_S` | 128K | 8,284.7 / 240.8 | 8,058.5 / 241.4 | +2.8% / -0.2% (noise) | 22,471 / 22,779 |
| `GSQ-RCO-Q4_K_S` | 256K | 7,312.4 / 222.4 | 7,383.8 / 215.5 | -1.0% / +3.2% (noise) | 22,693 / 23,007 |

Swift IQ3_S + MTP engine 0.1.89: correctness gate all pass (decode mean 296.93
vs 328.5 on 0.1.83); context sweep 7/7 OK + 3-depth needles PASS; warm append
TTFT 0.50-3.52 s; VRAM peak 20,295 / 3,844 MiB free. See
[strata-0.1.89.md](strata-0.1.89.md).

### 2.3 Engine-native strengths and build tax vs gain

| Engine / stack | Native strengths (measured evidence) | Build tax / verdict |
|---|---|---|
| **`llama.cpp` b13029 (Unsloth)** | Best first-token/prefill on codebases (64K/96K/128K IQ4_XS: 7,538 / 7,387 / 7,101 tok/s prefill; 202.5 / 136.6 / 126.1 decode); daily 128K IQ4_XS MTP; full control; fastest 32K MTP decode 286.8 tok/s. | **Zero build tax** with prebuilt Unsloth b13029; **recommended default for llama.cpp**, not b13400. Requires CUDA 13 runtime on PATH. |
| **`Strata` 0.1.83 (historical T3-T5)** | Best decode at long context for base IQ4_XS + DFlash2: 263.0 tok/s @128K, 238.4 @256K; Swift IQ3_S + MTP is daily multi-agent stack (262,144 default, prefill 5,620-6,263 @350K/450K, vision on, 90.3% cache hit, 6/6 six-problem, 1,399 reasoning tokens); GSQ-RCO-Q4_K_S all experts resident 7,455 / 242.7 @120K, 6,872 / 222.2 @233K, better upstream KLD 0.021; Q3_K_XXS only 16.7 GB VRAM but weaker quality. | **Low setup tax** via official terminal/`setup.py`; no source patch; GSQ-RCO install needed pip-stamp workaround; **recommended Strata/Swift stack**. |
| **`Strata` 0.2.37 / engine 0.1.89 (T14, 2026-12-22)** | Matrix prefill **+5.4-10.5%** vs 0.1.83; IQ4_XS 128K DFlash2 **8,795.5 / 257.0**, Q4_K_XL 128K DFlash2 **6,529.7 / 208.3** (+22.8% decode vs MTP), GSQ-Q4_K_S 128K 8,284.7 / 240.8; Swift IQ3_S eval all pass, sweep 7/7 OK + native `/tokenize`, prefill +3.7-10.9% at 64K-256K, warm TTFT 0.50-3.52 s, but filled decode lower than 0.1.83 and VRAM peak 20,295 MiB / 3,844 free. | Official `strata update --feed v0.2.37` (default feed was stale); engine 0.1.83 retained for rollback. Prefill-first upgrade; re-check Swift decode preference and greedy parity before changing decode-sensitive defaults. |
| **`Basalt-RTX40` v0.3.12** | Highest prefill measured: **10,758 / 10,577 tok/s @120K/233K** and decode **221.3 / 200.3 tok/s** on the RadixArk NVFP4 pack; +14.4%/+19.9% vs v0.3.3; MTP active; vision flag present. | **Zero compile tax** using prebuilt vendor v0.3.12 (v0.3.3 older binaries remain on disk; keep v0.3.12 for parity); separate engine on `:18098`, single slot, NFVP4 pack differs from GGUF; **use for prefill-heavy/experimental Basalt work, not as primary**. |

---

## 3. Cross-Engine Context Curve Comparison (4K -> 256K)

Historical rows below are existing measurements from the baseline/T-series
reports with their actual prompt tokens; pending standardized
`scripts/run_context_sweep.py` rows are labelled `TBD (Calibrated Sweep
Pending)` until the live sweep is recorded.

| Context Tier | Target Fill (90-95%) | Engine / Config | Actual Prompt Tokens | Cold Prefill (tok/s & TTFT) | Filled-Context Decode (tok/s) | Warm Prefix + 1K Append (TTFT) | VRAM Peak / Free | Effective Context (3-Depth 10%/50%/90% & Multi-Needle) |
|---|---|---|---|---|---|---|---|---|
| 4K | legacy baseline (2,000 tokens, ~49% fill) | `llama.cpp` b12966 `UD-Q4_K_XL` f16 KV (Dec baseline) | 2,000 | 2,189 tok/s (ttft not reported) | 101.7 (decode cell) | N/A | 23,746 MiB peak | not measured (single query/needle tests separate) |
| 8K | legacy baseline (~97% of 7,964 target) | `llama.cpp` b12966 `UD-Q4_K_XL` f16 KV | 7,964 | 2,315 tok/s | 101.4 | N/A | 23,746 MiB | not measured |
| 16K | legacy historical curve | Strata/GSQ-RCO/T5 16K prose; llama.cpp curve starts at 32K | TBD (see T5) | TBD (see T5: Q4_K_S/T3/T5 prose) | TBD | N/A | TBD | TBD |
| 32K | legacy baseline (~98% of 32K target) | `llama.cpp` b12966 `UD-Q4_K_XL` f16 KV | 32,000 | 2,395 tok/s | 95.8 | N/A | 23,746 MiB | not measured |
| 32K | legacy Strata matrix | Strata q4-lite 0.1.74 `UD-IQ4_XS` int8 MTP on | ~30K fill (32K context) | 7,154 tok/s | 254.3 | N/A | not reported per cell | not measured (needle 4/4 at 120K/233K T5) |
| 32K | legacy Basalt | Basalt v0.3.3 NVFP4 (`mtp-and-basalt`) | 32K | 8,555 tok/s | 200.0 | N/A | not reported per cell | not measured |
| 64K | legacy llama.cpp codebase preset | `llama.cpp` b13029 `UD-IQ4_XS` | 56,164 | 7,538 tok/s | 202.5 | N/A | 21,947 MiB | not measured |
| 64K | legacy llama.cpp curve | `llama.cpp` b12966 `UD-Q4_K_XL` f16 KV | 63,832 | 2,334 tok/s | 88.8 | N/A | 23,830 MiB | not measured |
| 128K | legacy codebase preset | `llama.cpp` b13029 `UD-IQ4_XS` | 120,042 | 7,101 tok/s | 126.1 | N/A | 23,555 MiB | not measured |
| 128K | legacy baseline curve | `llama.cpp` b12966 `UD-Q4_K_XL` f16 KV | 120,036 | 2,235 tok/s | 86.6 | N/A | 23,834 MiB | not measured |
| 128K | legacy Strata matrix | Strata q4-lite 0.1.74 `UD-IQ4_XS` int8 MTP on | 119,926 | 7,242 tok/s | 250.9 | N/A | 21,934 MiB | not measured |
| 128K | legacy Strata matrix | Strata q4-lite 0.1.74 `UD-Q4_K_XL` int8 MTP on | 119,930 | 7,117 tok/s | 216.4 | N/A | 22,856 MiB | not measured |
| 128K | T4 DFlash2 (engine 0.1.83) | Strata 0.1.83 `UD-IQ4_XS` DFlash2 | ~119.9K | 8,219 tok/s | 263.0 | N/A | 23,381 MiB post-generate | not measured |
| 128K | T4 MTP (engine 0.1.83) | Strata 0.1.83 `UD-IQ4_XS` MTP spec 3 | ~119.9K | 7,861 tok/s | 218.6 | N/A | 23,922 MiB post-generate | not measured |
| 192K | legacy llama.cpp codebase | `llama.cpp` b13029 `UD-Q4_K_XL` `--cpu-moe` | 183,611 | 1,803 tok/s | 52.5 | N/A | 22,097 MiB | not measured |
| 256K/262K | legacy codebase | `llama.cpp` b13029 `UD-Q4_K_XL` `--cpu-moe` | 248,041 | 1,754 tok/s | 61.3 | N/A | 23,167 MiB | not measured |
| 256K/262K | legacy baseline matrix | Strata q4-lite 0.1.74 `UD-IQ4_XS` int8 MTP on | 233,816 | 6,562 tok/s | 227.0 | N/A | 22,132 MiB | not measured |
| 256K/262K | legacy baseline matrix | Strata q4-lite 0.1.74 `UD-Q4_K_XL` int8 MTP on | 233,817 | 6,512 tok/s | 186.8 | N/A | 22,854 MiB | not measured |
| 256K/262K | T4 DFlash2 (engine 0.1.83) | Strata 0.1.83 `UD-IQ4_XS` DFlash2 | ~233.8K | prefill ~on par with MTP (delta -0.1%/+3.8% noise) | 238.4 (232.0 full-368 subset) | N/A | 23,564 MiB post-generate | not measured |
| 256K/262K | T5 GSQ-RCO-Q4_K_S | Strata 0.1.83 GSQ-RCO-Q4_K_S | ~233K | 6,872 tok/s | 222.2 | N/A | ~22.8 GB used | needle 4/4 at 120K and 233K (4-fact) |
| 256K/262K | T6 Basalt v0.3.12 | Basalt-RTX40 v0.3.12 NVFP4 pack | 233,823-233,825 | 10,577.4 tok/s | 200.3 | N/A | 23,694 MiB post-run | not measured |

### Calibrated sweep rows (`scripts/run_context_sweep.py`, engine 0.1.89 live 2026-12-22, T14)

Swift IQ3_S + MTP on engine **0.1.89** (`results/qwen4-2026-12/strata-0.1.89/strata-swift/context-sweep/context-sweep-20261222-081042.json`). All 7 tiers calibrated via native `tokenize_endpoint` on attempt 1; 7/7 OK; 3-depth needles all PASS. VRAM peak **20,295 MiB / 3,844 MiB free**; raw markdown beside the JSON.

| Context Tier | Target Fill | Actual Prompt Tokens | Cold Prefill tok/s & TTFT | Filled-Context Decode tok/s | Warm Prefix + 1K Append | VRAM Peak / Free MiB | Needle |
|---|---|---:|---|---:|---|---|---|
| 4K | 50.68% (capped) | 2,076 | 4,967.7 / 0.44 s | 287.1 | 0.50 s TTFT / 400.2 tok/s | 20,263 / 3,876 | all PASS |
| 16K | 88.10% (capped) | 14,435 | 8,595.3 / 1.72 s | 273.6 | 1.86 s TTFT / 373.7 tok/s | 20,266 / 3,873 | all PASS |
| 32K | 92.02% | 30,154 | 8,597.7 / 3.52 s | 265.8 | 1.75 s TTFT / 380.1 tok/s | 20,267 / 3,872 | all PASS |
| 64K | 91.65% | 60,064 | 8,847.4 / 6.83 s | 296.7 | 1.78 s TTFT / 368.2 tok/s | 20,267 / 3,872 | all PASS |
| 128K | 91.56% | 120,005 | 8,579.4 / 14.06 s | 248.7 | 1.67 s TTFT / 284.5 tok/s | 20,295 / 3,844 | all PASS |
| 192K | 91.52% | 179,940 | 8,316.8 / 21.77 s | 259.4 | 3.52 s TTFT / 337.3 tok/s | 20,276 / 3,863 | all PASS |
| 256K/262K | 91.38% | 239,551 | 7,700.6 / 31.25 s | 237.0 | 3.25 s TTFT / 316.4 tok/s | 20,276 / 3,863 | all PASS |

Compared with the 0.1.83 sweep below: prefill +1.9% / +3.8% / +284% / +3.7% /
+7.4% / +10.9% / +7.9% (the 32K outlier is gone); filled decode is lower at
every tier (-4.7% to -17.0%); warm append TTFT drops from 13.73/17.20 s at
4K/256K to 0.50/3.25 s; peak VRAM +2,100 MiB.

### Calibrated sweep rows (`scripts/run_context_sweep.py`, live 2026-12-20, engine 0.1.83)

Live Qwen4 Swift MTP sweep (`Strata` 0.1.83, model `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`, port 18099, 262,144 configured context, reasoning_effort off, temp 0.7/top_p 0.9/top_k 0; engine `/tokenize` unavailable so usage_fallback with 2 calibration attempts per tier). Raw: `results/qwen4-2026-12/strata-swift/context-sweep/context-sweep-20261220-015134.json`. A prior 2026-12-20 failed-calibration run is retained at `context-sweep-20261220-014855.json` (fallback bug: fixed by unique per-attempt nonce and persistent correction; do not use its metrics).

| Context Tier | Target Fill (90-95%) | Engine / Config | Actual Prompt Tokens | Cold Prefill (tok/s & TTFT) | Filled-Context Decode (tok/s) | Warm Prefix + 1K Append (TTFT) | VRAM Peak / Free | Effective Context (3-Depth 10%/50%/90% & Multi-Needle) |
|---|---|---|---:|---|---|---|---|---|
| **4K** | 49.66% calibrated (`usage_fallback`, 2 attempts) | `Strata` Swift IQ3_S + MTP | 2,034 | 4,873.0 tok/s, 0.42 s | 327.3 tok/s (256 completion, `length`) | 13.73 s TTFT (+1268 tok), 419.7 tok/s | 18,195 / 5,944 MiB | 10%=PASS / 50%=PASS / 90%=PASS / all3=PASS |
| **16K** | 87.36% calibrated (`usage_fallback`, 2 attempts) | `Strata` Swift IQ3_S + MTP | 14,313 | 8,282.0 tok/s, 1.75 s | 319.1 tok/s (256 completion, `length`) | 1.98 s TTFT (+1243 tok), 394.7 tok/s | 18,195 / 5,944 MiB | 10%=PASS / 50%=PASS / 90%=PASS / all3=PASS |
| **32K** | 91.91% calibrated (`usage_fallback`, 2 attempts) | `Strata` Swift IQ3_S + MTP | 30,116 | 2,239.0 tok/s, 13.48 s | 320.1 tok/s (256 completion, `length`) | 1.81 s TTFT (+1247 tok), 391.5 tok/s | 18,195 / 5,944 MiB | 10%=PASS / 50%=PASS / 90%=PASS / all3=PASS |
| **64K** | 92.03% calibrated (`usage_fallback`, 2 attempts) | `Strata` Swift IQ3_S + MTP | 60,316 | 8,529.6 tok/s, 7.11 s | 311.5 tok/s (256 completion, `length`) | 1.75 s TTFT (+1236 tok), 378.9 tok/s | 18,195 / 5,944 MiB | 10%=PASS / 50%=PASS / 90%=PASS / all3=PASS |
| **128K** | 91.97% calibrated (`usage_fallback`, 2 attempts) | `Strata` Swift IQ3_S + MTP | 120,549 | 7,990.4 tok/s, 15.17 s | 279.2 tok/s (256 completion, `length`) | 1.81 s TTFT (+1284 tok), 299.5 tok/s | 18,195 / 5,944 MiB | 10%=PASS / 50%=PASS / 90%=PASS / all3=PASS |
| **192K** | 92.01% calibrated (`usage_fallback`, 2 attempts) | `Strata` Swift IQ3_S + MTP | 180,905 | 7,502.3 tok/s, 24.23 s | 275.5 tok/s (256 completion, `length`) | 4.28 s TTFT (+1235 tok), 331.2 tok/s | 18,195 / 5,944 MiB | 10%=PASS / 50%=PASS / 90%=PASS / all3=PASS |
| **256K/262K** | 92.01% calibrated (`usage_fallback`, 2 attempts) | `Strata` Swift IQ3_S + MTP | 241,211 | 7,140.1 tok/s, 33.95 s | 268.1 tok/s (256 completion, `length`) | 17.20 s TTFT (+1283 tok), 319.1 tok/s | 18,195 / 5,944 MiB | 10%=PASS / 50%=PASS / 90%=PASS / all3=PASS |

**Observations from the live Qwen4 Swift sweep (2026-12-20):**

- **7/7 tiers passed** the 3-depth multi-needle gate; actual prompts 2,034 / 14,313 / 30,116 / 60,316 / 120,549 / 180,905 / 241,211 tokens (4K/16K clipped at 49.66% / 87.36%; 32K-256K filled 91.91-92.03%). Cold prefill `cache_n=0` on every tier.
- **Filled-context decode:** 327.3 / 319.1 / 320.1 / 311.5 / 279.2 / 275.5 / 268.1 tok/s; VRAM peak 18,195 MiB / min free 5,944 MiB; warm decode 419.7 -> 319.1 tok/s with +1,236 to +1,284 appended tokens.
- **Caveats in the measured cells:** cold prefill at 32K read 2,239.0 tok/s (13.48 s) versus 8,282-8,530 tok/s at 16K/64K and 7,140-7,990 at 128K-256K - an unexplained single-tier dip, recorded as measured; warm append at 4K took 13.73 s TTFT vs 1.75-4.28 s at 16K-192K and 17.20 s at 256K, and warm cache_n was partial on some tiers (0 at 4K/16K, 18,820/12,543 prompt_n at 32K, near-full reuse at 64K-256K). temperature 0.7 sampling and reasoning off.
- **Live cross-engine eval:** all checks passed (`results/qwen4-2026-12/strata-swift/cross-engine-eval-strata-swift-20261220-014838.json`): identity observed `I am Qwen, a large language model developed by Alibaba Group.`, `17x23=391`, strict JSON, `is_prime` 6/6, decode 3x1024 tokens mean **328.5 tok/s** (322.5 / 331.9 / 331.2).

**Exact CLI command used:**

```powershell
python scripts/run_context_sweep.py --engine strata-swift `
  --base-url http://127.0.0.1:18099 --model qwen4-35b-a3b-ukisai-gsq-rco-iq3_s `
  --reasoning-effort off --effort-style top-level --temperature 0.7 --top-p 0.9 --top-k 0 `
  --full-ladder --out-dir results/qwen4-2026-12/strata-swift/context-sweep
```

`TBD (Calibrated Sweep Pending)` remains for standardized llama.cpp and Basalt rows (not run yet).
---

## 4. RTX 4090 24 GB Sweet-Spot & VRAM Cliff Probe Matrix

| Question / probe | Existing measured evidence | Status / next probe |
|---|---|---|
| **llama.cpp quant placement cliff** | `UD-IQ4_XS` keeps all 19.2 GiB weights in VRAM (21,934 MiB @128K, 7,242 / 250.9); `UD-Q4_K_XL` does not fit fully (20.6 GiB experts on host: 2,235 / 86.6 @128K; `--cpu-moe` + explicit `--moe-cache-mib 11000` gives 1,754 / 61.3 @248,041 tokens; at 256K `IQ4_XS` fails with only ~456 MiB free). | Measured; use `UD-IQ4_XS` for 24 GB full-resident, `Q4_K_XL` only with explicit MoE cache/CPU-moe. |
| **llama.cpp ubatch cliff** | For all-resident build, ubatch 2048 at 128K leaves ~300 MiB free and prefill falls to 2,390 tok/s; ubatch 1024 keeps prefill at 7,101 tok/s. | Measured; keep ubatch 1024 for all-resident 128K; opposite for spilling build. |
| **MTP head/depth cliff** | New Dec 7 MTP grafted: n-max 2 244.0, n-max 3 277.2, n-max 4 286.8 (32K); 128K: n-max 2 212.0, n-max 3 251.6, n-max 4 260.2; old head 231.1; ngram-mod+MTP worse; standalone vs grafted 243.1 vs 244.0. | Measured; `run-speed.ps1` uses n-max 3; verify depth on your prompt. |
| **Strata engine 0.1.83 Q4_K_XL regression** | 0.1.83 vs 0.1.74: Q4_K_XL prefill -19-25%, decode -9-11%, VRAM +0.7-1.4 GB; IQ4_XS prefill +11-15%, decode -4-16%. | Measured; use GSQ-RCO-Q4_K_S for quality-first instead of Q4_K_XL on 0.1.83; 0.1.74 still installed. |
| **Strata DFlash2 vs MTP at 128K/256K** | T4: 128K DFlash2 +20.3% decode, prefill noise, lower VRAM; 256K +7.3% all runs but full-368 subset +4.9% noise; greedy identical. | Measured; DFlash2 pick for 128K, at least on par at 256K; not tested with Q4_KXL/GSQ-RCO/vision. |
| **GSQ-RCO VRAM/quality trade-off** | Q4_K_S all 10,240 experts resident 22.8 GB: 120K 7,455/242.7, 233K 6,872/222.2; Q3_K_XXS 16.7 GB, prefill 4.1-4.7k, decode 248-292, quality off 0/6, high 5/6, xhigh 6/6. | Measured; Q4_K_S quality alternative, Q3_K_XXS needs quality validation. |
| **Basalt VRAM/prefill** | RadixArk NVFP4 pack 42.3 GiB; T6 v0.3.12 120K 221.3 decode / 10,758 prefill, VRAM ~23.7 GiB; old mixed-method 241/186 figures are not direct A/B. | Measured; keep v0.3.12 binary, stop Strata first; old v0.3.3 binary separate. |
| **Standardized 90-95% calibrated sweep across engines** | Swift live sweep run on engine 0.1.83 (2026-12-20) and 0.1.89 (2026-12-22); llama.cpp/Basalt standardized rows not run. | `TBD (Calibrated Sweep Pending)` for llama.cpp/Basalt; run `scripts/run_context_sweep.py` on each engine. |
| **T7-T12 backlog / T14 / T16 / T17** | T14 (2026-12-22, engine 0.1.89): matrix DFlash2 vs MTP on IQ4_XS/Q4_K_XL/GSQ-RCO and Swift eval+sweep. **T16 (2026-12-31, engine 0.1.99):** Unsloth Dynamic v3.5 Q4_K_XL vs old = speed neutral within noise (DFlash2 prefill +6.4% @128K marginal / +3.6% @256K, MTP ~0, decode <5%), quality mostly equal (v3.5 reasoning-token trend lower in n=2 samples, strict JSON worse due to markdown fences); engine 0.1.99 leaves ~8.5 GiB VRAM free on Q4_K_XL (49% slots). **T17 (2026-12-31, Basalt v0.3.20):** prefill +8.8%/+8.1%, load -32%/-29%, decode noise; KV sweep `k8v4/q4_0/nvfp4/k8v5` all run (KV 2.0-2.9 vs 3.2 GiB at 256K), quality on par. **Still open:** T7, T8 Strata KV sweep on 0.1.99, T9, T10, T11, T12, llama.cpp b13586, PolyStrata Phase 2-3, engine 0.1.99 re-check of IQ4_XS/GSQ/Swift, v3.5 3-bit quants untested. | `T16/T17 done; rest TBD (Pending Run)` - see [additional-testing.md](../additional-testing.md), [strata-q4kxl-v35.md](strata-q4kxl-v35.md), [basalt-v0.3.20.md](basalt-v0.3.20.md). |
| **DSpine2 / PolyStrata** | **DSpine2 (blocked, not measured):** no support in the three engines; only path is SGLang 1.0.0 + `sglang-dspine` (not installed); official target ~44–56 GiB vs 24 GB; local probe `ready_for_benchmark=false` ([dspine.md](dspine.md)). **PolyStrata (Phase 1 measured, not promoted):** `strata-poly` 0.1.66 loaded `UD-IQ4_XS`/`UD-Q4_K_XL`/custom-`--custom-gguf` `GSQ-RCO-Q4_K_S` and completed 22 arms × 3 runs = 66 runs (MTP, DFlash2, `--no-draft`; 32K–256K). 128K IQ4_XS MTP 4,810/181.3, DFlash2 5,116/195.8 vs Strata 0.1.83 T4 7,861/218.6 and 8,219/263.0; 256K IQ4_XS MTP 4,819/169.7, DFlash2 5,033/170.0; GSQ-Q4_K_S 128K MTP 5,443/175.6, DFlash2 5,617/184.4, 256K MTP 5,035/151.5, DFlash2 5,359/170.7 vs T5 Strata 7,455/242.7 @120K and 6,872/222.2 @233K. Phase 2 quality not run; default thinking high caveat; DFlash2 engine label Q4_0. Raw `results/polystrata-2026-12/`; report [polystrata.md](polystrata.md). | DSpine2 blocked; PolyStrata Phase 1 done (22 arms), Phase 2–3 pending — not promoted. |

---

## 5. Fair Comparison & Correctness Gate Rules

- **One GPU server at a time**: check port/VRAM; stop previous server (Muse/Qwen4/Basalt/DeepSeek share the same RTX 4090), wait for idle VRAM (<2,000 MiB), then start.
- **Pin provenance**: engine version/commit/binary hash, model revision and quant, sampling, context, KV type, spec/draft arm, GPU/RAM/display/RAM-speed state. Keep raw JSON under `results/` (new timestamped files; never overwrite old results).
- **Never blur allocated context vs actual prompt tokens** or short-prompt decode vs filled-context decode; record actual `prompt_tokens`/`completion_tokens`, configured context and reserve.
- **Throughput cells**: unique random nonce at prompt start, `cache_prompt:false`/engine `0 reused`, explicit sampling (`temperature`, `top_p`, `top_k`/`seed`), `max_tokens` recorded, SSE/client wall clock; noise threshold 5%; single-sample cells labelled.
- **Mandatory correctness gate** for any new engine/config (`scripts/run_cross_engine_eval.py` + `scripts/run_context_sweep.py`):
  - identity/template sanity (no special-token leak; observed reply recorded)
  - `17×23 = 391` reasoning probe
  - strict JSON schema validation
  - `is_prime` Python code generation + local 6-case execution
  - baseline 3-run decode timing
  - calibrated 3-depth multi-needle (`10%/50%/90%`) at actual 64K/128K/256K (and 4K/16K/192K full ladder) with `filled-context decode` and `warm prefix + ~1K append`
  - six-problem? Use existing `scripts/t5-reasoning.py` / `scripts/t6-six-problems.py` for six-problem exact JSON
  - VRAM/RAM evidence and raw logs saved.
- **Reporting**: keep engine-native comparisons separate from controlled A/B; state non-identical variables (quant, pack, KV, drafter) and do not call cross-engine/cross-quant differences a controlled A/B.
