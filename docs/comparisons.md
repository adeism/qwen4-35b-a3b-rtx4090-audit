# Comparison tables

Cross-read summary of numbers already measured on this machine (RTX 4090 24 GB;
see `README.md` / `docs/full-audit.md` for full context). Cell format: **prefill /
decode tok/s**, plus VRAM where available. Single-sample rows (368 output
tokens) are called out.

Raw data: `results/`. Updated 2026-12-09 (after the MTP `252c8a4e` update).
T3–T6 follow-up rows (2026-12-17/19) are in the T-series reports and repeated
here where a PolyStrata comparison needs them.

**Strata version note (2026-12-20):** the legacy baseline matrix rows in this
file were measured on Terminal 0.2.27 / `q4-lite` 0.1.74; T3–T5 measured the
local main engine `0.1.83` on Terminal 0.2.33 (`0.1.74` still installed).
Upstream latest release v0.2.35 (2026-12-19) offers `q4-lite` 0.1.84 for
Windows CUDA 13 and Control 0.1.85; no rows have been re-run on
0.1.84/0.1.85. Evidence:
[`../results/qwen4-2026-12/strata-update-check-2026-12-20.json`](../results/qwen4-2026-12/strata-update-check-2026-12-20.json).

**PolyStrata status note (2026-12-20):** Phase 0 smoke passed and **Phase 1
core throughput matrix complete** (22 arms × 3 runs = 66 runs, 0 failures;
32K/64K/128K/256K; MTP, DFlash2, `--no-draft`; `UD-IQ4_XS`, `UD-Q4_K_XL`, and
`GSQ-RCO-Q4_K_S` installed via `--custom-gguf`; `strata-poly` 0.1.66 /
`v0.2.20-poly.16`). Phase 1 results are in `results/polystrata-2026-12/phase1/`
and summarised in §6; Phase 2 quality/lossless checks and Phase 3 experimental
switches were not run and PolyStrata is not promoted. Full report:
[`engines/polystrata.md`](engines/polystrata.md); plan:
[`polystrata-plan.md`](polystrata-plan.md).

---

## 1. UD-IQ4_XS vs UD-Q4_K_XL

| | UD-IQ4_XS | UD-Q4_K_XL |
|---|---|---|
| GGUF size | 29.84 GiB | 33.75 GiB |
| Fits fully in 24 GB | **yes**, all weights resident | no, experts spill to host |
| Chat template / tokenizer | same | same |

**Strata q4-lite 0.1.74, vision on, int8 KV, MTP on:**

| Ctx | UD-IQ4_XS | UD-Q4_K_XL |
|---|---|---|
| 131,072 | **7,242 / 250.9** / 21,934 MiB ¹ | 7,117 / 216.4 / 22,856 MiB |
| 262,144 | **6,562 / 227.0** / 22,132 MiB | 6,512 / 186.8 / 22,854 MiB |

¹ 2026-12-09 retest with the new MTP: 7,029 / **262.2** / 21,964 MiB.

**llama.cpp b13029:**

| Ctx | UD-IQ4_XS | UD-Q4_K_XL |
|---|---|---|
| ~110-120K | **7,083 / 145.0** (+MTP) | 2,235 / 86.6 |
| 128K | **7,101 / 126.1** (no MTP, codebase) | 1,853 / 89.1 (f16 KV) |
| 192K | - | 1,803 / 52.5 |
| 256K | - | 1,754 / 61.3 |

**Reading:** IQ4_XS wins decode by 1.2-2.5x and wins prefill by a wide margin on
llama.cpp (4x), because Q4_K_XL has to stream ~20 GB of experts over PCIe.
Q4_K_XL only makes sense when the extra quality is needed, or on Strata whose
expert cache absorbs the spill. On Strata the 128K decode gap is only ~15%; on
llama.cpp it is ~40-70%.

---

## 2. Strata vs Basalt

Basalt-RTX40 v0.3.3 (NVFP4 `.basalt` pack, 42.3 GiB, not GGUF), thinking off,
same prompt and 368 output tokens. **Not a pure engine comparison**: engine and
quant differ at the same time.

| Ctx | Strata IQ4_XS | Strata Q4_K_XL | Basalt NVFP4 |
|---|---|---|---|
| 32K | 7,154 / 254.3 | - | **8,555** / 200.0 |
| 120K | 7,242 / 250.9 | 7,117 / 216.4 | **10,481** / 183.9 |
| 233K | 6,562 / **227.0** | 6,512 / 186.8 | 10,392 / 155.9 |

**Reading:** Basalt leads prefill by 47-59%, Strata leads decode by 15-45%. At
233K Basalt reads the prompt in 22.3 s vs Strata's ~35 s, but Strata generates
at 227 tok/s vs 156. Six-problem quality is the same: 4/6 thinking off, 6/6
thinking on.

> Basalt was stopped on 2026-12-09 for the MTP tests. Restart it with
> `D:\basalt-rtx40\run-basalt.ps1`.

---

## 3. MTP vs DFlash

`--spec-type` in build 13029 accepts: `draft-simple, draft-eagle3, draft-mtp,
draft-dflash, draft-dspark, draft-dflash2, draft-lilicorr, ngram-simple,
ngram-map-k, ngram-map-k4v, ngram-mod, ngram-cache`.

| Spec type | Binary support | Measured data in this repo |
|---|---|---|
| `draft-mtp` | yes | **yes** - see the "MTP update" table in README |
| `draft-dflash` | yes (flag name) | **no** - no dflash draft head exists for Qwen4 |
| `draft-dspark`, `draft-eagle3`, `draft-lilicorr` | yes (flag names) | no - require a matching draft model |
| `ngram-mod` / `ngram-simple` | yes | with the old MTP: 119 → 101 tok/s (worse) |

**MTP status (new head):**

| Configuration | n-max 2 | n-max 3 | n-max 4 |
|---|---|---|---|
| 32K decode | 243.1 | 277.2 | **286.8** |
| 32K acceptance (last position) | 0.984 | 0.978 | 0.886 |
| 128K decode | 212.0 | 251.6 | **260.2** |
| 128K acceptance | 0.901 | 0.986 | 0.990 |

Q4_K_XL after the graft (32K, `--cpu-moe`, 12 GB expert cache, n-max 3):
2,348 / 167.5 tok/s, acceptance 1.000.

**128K head-to-head, new MTP** (different prompt builders per engine, 368
output tokens - ratios are not a pure comparison):

| Engine | Prefill | Decode |
|---|---|---|
| llama.cpp n-max 2 | 7,227 | 212.0 |
| llama.cpp n-max 3 | 7,215 | 251.6 |
| llama.cpp n-max 4 | 7,276 | 260.2 |
| Strata (MTP on) | 7,029 | **262.2** |
| Strata (MTP off) | 7,032 | 188.4 |

**MTP vs DFlash cannot be concluded yet:** the binary supports
`draft-dflash`, but Qwen4-35B-A3B has no dflash draft head file. The one
experiment left: run `--spec-type draft-dflash` with the existing MTP head via
`-md`. If the server refuses at load time, that proves incompatibility; if it
runs, benchmark with the same prompt.

---

## 4. DSpine2 (upstream only — not measured on this RTX 4090)

[`DSpine2`](engines/dspine.md) (`tencent/Qwen4-35B-A3B-DSpine2-b8`) is a
Tencent parallel block drafter for Qwen4-35B-A3B: Apache-2.0,
`model.safetensors` 1,217,486,672 bytes (~1.13 GiB), 608.7M params, 5 layers,
**block 8** (1 anchor + 7 proposals), 128K training, target config
`Qwen/Qwen4-35B-A3B-FP8`.

**Upstream mean accepted length (including the target bonus token, not tok/s):**
4.02 overall and 5.12 at 64K–128K. Baselines in the model card: Native MTP
(block 4) 2.50, DFlash2 RadixArk (block 8) 3.07, DMTP (block 8) 3.55. Per task:
Code Gen 4.11, Code Editing 4.82, Tool Calling 4.73, Math 4.19, Knowledge QA
3.56, Long-Doc QA 3.96, JSON & SQL 4.02, Chat & Writing 3.37.

| Path | Support | Evidence |
|---|---|---|
| `llama.cpp b12966` / local `b13029` / `b13400` | **No** | `--spec-type` list has no `draft-dspine`; upstream PR #31941 (DSpine v1 Qwen3-8B/27B) is open/unmerged |
| `Strata q4-lite 0.1.74` / local `0.1.83` (Terminal 0.2.27 / 0.2.33) | **No** | drafting modes `auto, mtp, dflash2, off` |
| `Basalt-RTX40 v0.3.3` / local `v0.3.12` | **No** | `--drafter dflash2` or `mtp`; no DSpine mention in local docs |
| SGLang 1.0.0 + `sglang-dspine` | **Official path** | Not installed on this machine (`results/qwen4-2026-12/dspine-probe-2026-12-20.json`) |

**24 GB blocker:** SGLang lists target sizes ~106 GiB BF16 / ~56 GiB FP8 /
~44 GiB NVFP4 (incl. PLE). Its smallest validated NVFP4 recipe is RTX 5090
32 GB (~27.9–29.6 GiB VRAM with PLE host offload); no 24 GB recipe is
validated. Probe/benchmark tooling is in
[`../scripts/probe-dspine.ps1`](../scripts/probe-dspine.ps1) and
[`../scripts/bench-dspine.py`](../scripts/bench-dspine.py); no launcher is
added while upstream `DSPINE` vs `DSPINE2` naming differs.

---

## 5. Test idea backlog

Time estimates include one model load per arm.

| # | Idea | Why | Time | Priority |
|---|---|---|---|---|
| 1 | n-max 2/3/4 at 128K, IQ4_XS | 128K preset was still n-max 2; at 32K depth 3-4 is much faster, but 128K VRAM is tight | ~15 min | ✅ done |
| 2 | Benchmark Q4_K_XL after the MTP graft | grafted + hash matched, not yet tested | ~5 min | ✅ done |
| 3 | Strata vs llama.cpp head-to-head with the new MTP, same prompt, 128K | both engines now use the same head, making the core audit comparison fair | ~15 min | ✅ done |
| 4 | Trial `--spec-type draft-dflash` with the MTP head | cheap; likely rejected, but removes the open question | ~5 min | P2 |
| 5 | `ngram-mod` on top of the new MTP, n-max 3 | the "worse" result was measured with the old head | ~5 min | P2 |
| 6 | Strata KV sweep (int8/fp16/q4_0) at 128K/256K with the new MTP | fp16 used to be slower; q4_0's advantage vanished after `--kv-resident` | ~30 min | P2 |
| 7 | MTP head Q4_K (1.58 GB) vs Q8_0 (2.01 GB) | saves ~0.4 GB VRAM; Unsloth claims the same acceptance | ~10 min | P2 |
| 8 | Basalt vs Strata vs llama.cpp on all current builds | Basalt was last measured on Dec 7 | ~20 min | P3 |
| 9 | Reasoning A/B `high`/`xhigh` with the new MTP | MTP speeds up the thinking phase; the six-problem set already exists | ~20 min | P3 |
| 10 | Vision on/off with the new MTP | previously only 1-3% (noise) | ~10 min | P3 |
| 11 | `--ple q8`, UD-IQ3_XXS, 512K | the remaining "Not proven" list in README | ~60 min | P3 |
| 12 | DSpine2 Qwen4 bring-up (SGLang 1.0.0 + `sglang-dspine`) | Probe + bench client done; blocked: SGLang/plugin not installed, target ~44–56 GiB, no validated 24 GB recipe, flag name `DSPINE` vs `DSPINE2` to verify | blocked | P3 / blocked |
| 13 | Re-benchmark Strata on `q4-lite` 0.1.84 / Control 0.1.85 | Local engine 0.1.83 already covered by T3–T5; upstream v0.2.35 offers 0.1.84 for Windows CUDA 13 + Control 0.1.85; no rows on those yet | pending | P1 |
| 14 | PolyStrata Qwen4 bring-up (candidate #4) | **Phase 1 complete 2026-12-20** (22 arms × 3 runs = 66 runs, 32K–256K, 0 failures): 128K IQ4_XS MTP 4,810 / 181.3, DFlash2 5,116 / 195.8 (vs Strata 0.1.83 T4 7,861 / 218.6 and 8,219 / 263.0); 256K IQ4_XS MTP 4,819 / 169.7, DFlash2 5,033 / 170.0; Q4_K_XL 128K MTP 5,084 / 162.6, DFlash2 5,492 / 190.2; custom-`--custom-gguf` GSQ-RCO-Q4_K_S 128K MTP 5,443 / 175.6, DFlash2 5,617 / 184.4, 256K MTP 5,035 / 151.5, DFlash2 5,359 / 170.7 (vs T5 Strata 120K 7,455 / 242.7, 233K 6,872 / 222.2). Not promoted; Phase 2 quality and Phase 3 switches not run. Report: [`engines/polystrata.md`](engines/polystrata.md); raw: `results/polystrata-2026-12/` | Phase 1 done; Phase 2–3 pending | P2 |

---

## 6. PolyStrata (`strata-poly` 0.1.66 / `v0.2.20-poly.16`) — Phase 0–1, 2026-12-20

Phase 0 smoke passed (one chat reply `OK`, 15 prompt / 2 completion tokens;
`loaded=true`, `max_context=131072`, `api_key=false`). **Phase 1 throughput**
(3-run means, tok/s; 0 failures; see [`engines/polystrata.md`](engines/polystrata.md)
for ranges, acceptance, VRAM/RAM and caveats):

| Quant | Ctx | Arm | Prefill / Decode (mean, n=3) | VRAM peak poll / after (MiB) |
|---|---|---|---:|---|
| `UD-IQ4_XS` | 32K | MTP | 5,321.0 / 207.7 | 18,180 / 17,310 |
| `UD-IQ4_XS` | 32K | DFlash2 | 5,474.9 / 244.6 | 18,164 / 17,311 |
| `UD-IQ4_XS` | 64K | MTP | 5,282.2 / 198.2 | 18,241 / 17,370 |
| `UD-IQ4_XS` | 64K | DFlash2 | 5,430.7 / 207.2 | 18,189 / 17,347 |
| `UD-IQ4_XS` | 128K | MTP | 4,810.4 / 181.3 | 18,161 / 17,226 |
| `UD-IQ4_XS` | 128K | DFlash2 | 5,116.4 / 195.8 | 18,146 / 17,249 |
| `UD-IQ4_XS` | 128K | `--no-draft` | 5,171.8 / 145.9 | 18,119 / 17,170 |
| `UD-Q4_K_XL` | 128K | MTP | 5,084.0 / 162.6 | 18,187 / 17,157 |
| `UD-Q4_K_XL` | 128K | DFlash2 | 5,491.6 / 190.2 | 18,188 / 17,165 |
| `UD-IQ4_XS` | 256K | MTP | 4,819.5 / 169.7 | 18,105 / 17,174 |
| `UD-IQ4_XS` | 256K | DFlash2 | 5,033.1 / 170.0 | 18,347 / 17,444 |
| `UD-Q4_K_XL` | 256K | MTP | 5,347.5 / 147.8 | 18,463 / 17,433 |
| `UD-Q4_K_XL` | 256K | DFlash2 | 5,670.0 / 166.8 | 18,456 / 17,432 |
| `GSQ-RCO-Q4_K_S` | 32K | MTP | 5,569.8 / 199.2 | 18,423 / 17,543 |
| `GSQ-RCO-Q4_K_S` | 32K | DFlash2 | 5,883.7 / 204.5 | 18,412 / 17,549 |
| `GSQ-RCO-Q4_K_S` | 64K | MTP | 5,643.0 / 182.7 | 18,413 / 17,549 |
| `GSQ-RCO-Q4_K_S` | 64K | DFlash2 | 5,997.3 / 190.5 | 18,394 / 17,542 |
| `GSQ-RCO-Q4_K_S` | 128K | MTP | 5,443.0 / 175.6 | 18,378 / 17,454 |
| `GSQ-RCO-Q4_K_S` | 128K | DFlash2 | 5,617.0 / 184.4 | 18,413 / 17,506 |
| `GSQ-RCO-Q4_K_S` | 128K | `--no-draft` | 5,465.4 / 137.4 | 18,367 / 17,408 |
| `GSQ-RCO-Q4_K_S` | 256K | MTP | 5,035.2 / 151.5 | 18,371 / 17,447 |
| `GSQ-RCO-Q4_K_S` | 256K | DFlash2 | 5,359.1 / 170.7 | 18,399 / 17,486 |

**Reading:** PolyStrata loads and serves the audit's GGUF files (including the
ISTA-DASLab `GSQ-RCO-Q4_K_S` build installed via `--custom-gguf`; this release's
`--family qwen4-gsq` lists only IQ2_S/Q2_K_XL/IQ3_XXS/IQ3_S) and the Phase 1
matrix completed cleanly, but its measured prefill/decode at the primary
128K/256K cells is below the current Strata 0.1.83 rows (T3/T4/T5) and the
legacy matrix; on Q4_K_XL it is closer but decode is still lower than T3, and
GSQ-RCO-Q4_K_S is below T5's Strata rows (120K 7,455 / 242.7; 233K
6,872 / 222.2). Lower VRAM peak comes from PolyStrata's own ~17.5 GiB WDDM
cliff cap leaving ~6 GiB free, not from a leaner model footprint (IQ4_XS MTP
8,849/10,496 experts in VRAM; Q4_K_XL MTP 7,092/10,496; GSQ-Q4_K_S MTP
8,882/10,496). Caveats: request omitted `reasoning_effort`, so PolyStrata
default thinking (`high`) applied (285–1,657 reasoning chars/run; 4 UD runs
ended `answer_chars=0`, none GSQ), DFlash2 engine label was `Q4_0`,
GSQ-Q4_K_S was header-matched custom input, and prefill declined run 1 → run 3
in every arm. Phase 2 quality/lossless and Phase 3 switches remain untested;
not promoted.
