# 2026-12-08 — MTP Dec 7 update and Basalt RadixArk NVFP4 pack

Follow-up to the 2026-12-07 matrix. Two changes were measured on the same machine
(RTX 4090 24 GB, i9-13900K, 128 GB, Windows 11):

1. **Strata:** the Dec 7 MTP Q8_0 sidecar replaces the Dec 5 one, for both
   UD-Q4_K_XL and UD-IQ4_XS.
2. **Basalt:** the pack was rebuilt from the RadixArk NVFP4 checkpoint
   (calibrated expert scales) instead of the BF16-converted NVFP4 pack.

Raw data: `results/mtp-ab-*`, `results/basalt-ab-*`, `results/aider-*`.

## 1. Strata MTP A/B

Method: identical prompts (~119.92k tokens at 128K; 233.81k at 256K; fixed nonce),
6 runs per arm, `--spec 3 --spec-min-p 0.5`, `--kv int8`, `--max-context` 131072 or 262144,
Strata 0.1.74.
Run 2–6 reuse the prompt cache; decode is measured from the first token.

| Quant | MTP | Prefill | Decode (mean ± sd) | Draft accepted | Proposals/request |
|---|---|---:|---:|---:|---:|
| UD-Q4_K_XL | Dec 5 | 7,090 tok/s | 227.6 ± 8.8 | 76.6% | ~190 |
| UD-Q4_K_XL | **Dec 7** | 7,154 tok/s | **241.5 ± 5.8** | 65.3% | ~217 |
| UD-IQ4_XS | Dec 5 | 7,218 tok/s | 227.0 ± 33.4 | 76.8% | 190 |
| UD-IQ4_XS | **Dec 7** | 7,152 tok/s | **256.6 ± 2.5** | 61.0% | 282 |
| UD-IQ4_XS @ 262,144 | Dec 5 | 6,448 tok/s | 219.1 ± 2.7 | 73.1% | ~71 |
| UD-IQ4_XS @ 262,144 | **Dec 7** | 6,545 tok/s | **249.0 ± 6.6** | 73.8% | ~78 |
| UD-Q4_K_XL @ 262,144 | Dec 5 | 6,240 tok/s | 205.1 ± 10.4 | 74.8% | ~165 |
| UD-Q4_K_XL @ 262,144 | **Dec 7** | 6,188 tok/s | **219.9 ± 6.1** | 69.4% | ~237 |

- Q4_K_XL: **+6.1%** decode (Welch t≈3.2, p≈0.01 at n=6).
- IQ4_XS: **+13.0%** including one 158.9 tok/s stall in the old arm; **+6.6%**
  excluding it. The updated MTP is also far more stable (sd 33.4 → 2.5).
- **At 256K** (ctx 262,144, 233,813-token prompt) the gain is larger: **+13.6%**
  (219.1 → 249.0 tok/s), prefill unchanged, acceptance 73.1% → 73.8%.
- At 256K the **Q4_K_XL** build gains **+7.2%** (205.1 → 219.9 tok/s); its experts
  partly live in RAM, so it is slower than IQ4_XS but the direction is the same.
- Prefill and MTP VRAM unchanged (928 → 926 MiB). Decode is the only metric that moves.
- The lower acceptance **rate** is expected: the new drafter accepts longer chains
  (drafts 2–3), so it proposes more drafts per request. Mean accepted length rises,
  the rate falls. `--mtp-hnorm stream` vs `pooled` made no difference
  (233.6 vs 235.0 tok/s).

Sidecar: `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` (2,006,805,984 B,
SHA-256 `09ee7b…d7cf6`), converted with `tools/mtp_qwen4_rt.py` to a slim `mtp-rt`
(no `token_embd`/`output`; same VRAM footprint as the old runtime).

## 2. Basalt RadixArk NVFP4 pack

RadixArk `Qwen4-35B-A3B-NVFP4` (ModelOpt, calibrated expert scales) converted with
Basalt's `convert.py --checkpoint` into `Qwen4-35B-A3B-RadixArk-NVFP4.basalt`
(42.257 GiB, 17 sections). The pack carries vision + the MTP drafter from the
checkpoint; it has **no DFlash2** (not part of that checkpoint).

A 128-wide PLE vs the converter's 160 constant required a local patch
(`convert_qwen4_fix.py`), and `--sections-from` was dropped after the vocabulary
check refused the pair.

### Speed (120K prompt, ctx 131072, kv int8, resident experts)

| Arm | Prefill (`pp`) | Decode (`tg`) | Acceptance |
|---|---:|---:|---:|
| Old pack, spec 8 (DFlash2) | 10,426 tok/s | 196.3 tok/s | 61% |
| **RadixArk, spec 8 (MTP)** | 10,300 tok/s | **263.3 tok/s** | 56% |
| Old pack, spec 0 | 10,696 tok/s | 164.3 tok/s | — |
| RadixArk, spec 0 | 10,604 tok/s | 164.3 tok/s | — |

- Weights are equivalent: without drafting both decode 164.3 tok/s, prefill equal.
- The RadixArk pack's **MTP drafter is 34% faster** than the old pack's DFlash2.
- Quality per Basalt's teacher-forced table: RadixArk KLD 0.0196 / top-1 95.69%
  vs old pack 0.0230 / 95.19% (closer to BF16).

### 256K (ctx 262,144; 233,811-token prompt)

| Arm | Prefill (`pp`) | Decode (tg) | Bench decode | Acceptance |
|---|---:|---:|---:|---:|
| Old pack, spec 8 (DFlash2) | 10,538 tok/s | 200.2 tok/s | 169.8 (162.9–176.6) | 64% |
| **RadixArk, spec 8 (MTP)** | 10,307 tok/s | **214.2 tok/s** | **186.0** (179.8–192.3) | 53% |

The gain narrows at 256K: **+7.0%** on the engine's `tg` (200.2 → 214.2) and
**+9.5%** on the bench, versus +34% at 128K. KV (int8, ~3.3 GB) and the experts
that spill to RAM dominate at this context; prefill is unchanged.

### aider polyglot smoke (5 tasks)

| Pack | Passed | Tasks |
|---|---:|---|
| Old NVFP4 | 3/5 | pass: go counter, go wordy, rust pig-latin; fail: js palindrome-products, js zipper |
| RadixArk | 4/5 (pass@2 80%) | pass: go bowling, go simple-linked-list, python rest-api, rust robot-name; fail: go matrix |

Caveat: aider selected a different task set for each arm, so this is not a paired
comparison and n=5. It shows both packs in the same class, with no sign of
degradation on RadixArk. The older “1/5” figure came from a different 5-task set
(go scale-generator, java rest-api, js forth, js sum-of-multiples, python paasio).

## 3. 2026-12-07 matrix (context)

| Benchmark | qwen4-basalt-nvfp4 | qwen4-strata-q4kxl |
|---|---:|---:|
| aider_polyglot | 20% (1/5) | 80% (4/5) |
| gpqa | 20% (2/10) | 30% (3/10) |
| arc_agi (ARC-AGI-1) | 40% (4/10) | 40% (4/10) |
| arc_agi (ARC-AGI-2) | 0% (0/10) | 0% (0/10) |
| hle | 0% (0/10) | 0% (0/10) |
| swe_bench | 0% (0/3, 3 errors) | 0% (0/3, 2 errors) |
| **Overall** | **8%** | **22%** |

Smoke subset; 3–20 tasks per benchmark. Aider is the only cell with a large gap,
and at n=5 it is one task away from a tie (Fisher p≈0.21). Treat it as a signal,
not proof. Full table: `results/benchmark-matrix-2026-12-07.csv`.
