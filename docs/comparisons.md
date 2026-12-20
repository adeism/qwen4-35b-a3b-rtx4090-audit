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

**PolyStrata status note (2026-12-20):** Phase 0 smoke passed — `strata-poly`
0.1.66 (`v0.2.20-poly.16`) loaded `UD-IQ4_XS` on `:18096` (131,072 ctx,
`q8_0`, embedded MTP, vision off) and answered one chat request (`OK`,
15 prompt / 2 completion tokens). No throughput or quality rows yet; see
`results/polystrata-2026-12/` and [`polystrata-plan.md`](polystrata-plan.md).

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
| 14 | PolyStrata Qwen4 bring-up (candidate #4) | Phase 0 smoke passed 2026-12-20: `strata-poly` 0.1.66 (`v0.2.20-poly.16`) loaded `UD-IQ4_XS` on `:18096` (131,072 ctx, `q8_0`, embedded MTP, vision off) and answered one chat request (`OK`, 15/2 tokens); no throughput/quality rows yet. Plan: [`polystrata-plan.md`](polystrata-plan.md). Raw: `results/polystrata-2026-12/` | Phase 0 done; Phase 1 pending | P2 |
