# T2 — DFlash2 vs MTP in llama.cpp, 2026-12-17

Closes the old backlog item "no dflash draft head for Qwen4": Unsloth added
two DFlash2 GGUFs in the `MTP/` folder (commit `3260a77…`, ~Dec 9). Measured
same-day on this RTX 4090 24 GB against built-in MTP (T1) and without spec
(T1).

**Short answer: DFlash2 does not replace MTP here.** It is slower on average,
with far lower acceptance and **very unstable across runs** (128K old build:
one run at 288.9 tok/s, the next three at 98.9–103.9).

## Artifacts tested

| File | Size | Notes |
|---|---|---|
| `dflash-Qwen4-35B-A3B-Q8_0.gguf` | 431,124,544 B | `general.architecture=dflash`, 81 tensors, block 8, 5 tap layers [20,24,28,32,36], top-16 selector; `general.tags` = speculative-decoding, dflash2 |
| `dflash-Qwen4-35B-A3B-Q4_K_M.gguf` | 240,357,440 B | smaller variant |

Downloaded to `C:\Users\MSI\qwen4-a3b-bench\models\dflash\` (outside the repo,
gitignored). Used with `--spec-type draft-dflash -md <file>`; the log confirms
`common_speculative_impl_draft_dflash: adding speculative implementation
'draft-dflash2'` — so this is really the DFlash2 path, not a fallback.
(Upstream names the flag `draft-dflash2`/`draft-dflash`; `draft-dflash` on
b13400 maps to the `draft-dflash2` implementation.)

Same method as T1: `scripts\retest-dflash.ps1` (new) → `launch-profile.ps1`
+ `bench.ps1`/`bench.py`, seed 1234, `cache_prompt:false`, `ignore_eos:true`,
temp 0/top_k 1, 368 output tokens, prompt ±30.7K / ±120K tokens, IQ4_XS, KV q8_0,
ubatch 1024, vision mmproj on CPU, `-moe-cache-mib 8192`, `--load-mode none`.

## Results

Prefill / decode tok/s. The MTP and off comparators are the same-day T1 arms
(`results/t1-llama-ab-2026-12-17.json`); one sample per cell.

### b13029 (old Unsloth build)

| Ctx | Arm | Prefill | Decode | Mean draft len | Acceptance pos-1.. |
|---|---|---|---|---|---|
| 32K | **MTP n3** (T1) | 6,573 | **251.1** | 3.90 | 0.989, 0.978, 0.978 |
| 32K | MTP n4 (T1) | 6,722 | 282.7 | 3.95 | 1.000, 0.986, 0.986, 0.986 |
| 32K | DFlash2 Q8 n6 | 6,805 | 151.8 | 2.41 | 0.493, 0.329, 0.263, 0.178, 0.079, 0.066 |
| 128K | **MTP n3** (T1) | 5,711 | **219.8** | 2.95 | 1.000, 0.978, 0.968 |
| 128K | MTP n4 (T1) | 5,901 | 210.7 | 2.99 | 1.000, 0.986, 0.986, 0.986 |
| 128K | DFlash2 Q8 n6, run 1 | 5,180 | **288.9** | **6.44** | 1.000, 0.930, 0.895, 0.877, 0.877, 0.860 |
| 128K | DFlash2 Q8 n6, run 2 | 5,240 | 98.9 | 2.18 | 0.601, 0.321, 0.167, 0.048, 0.036, 0.012 |
| 128K | DFlash2 Q8 n6, run 3 | 5,297 | 103.9 | 2.24 | 0.530, 0.409, 0.165, 0.085, 0.037, 0.012 |
| 128K | DFlash2 Q8 n6, run 4 | 5,421 | 99.1 | 2.13 | 0.552, 0.314, 0.140, 0.064, 0.035, 0.029 |

The 128K run 1 is a **positive outlier** that did not reproduce: mean accepted
length 6.44 (near the n6 cap) then fell to 2.13–2.24 in the next three runs
with the identical prompt builder, seed, and parameters. Mean of the four
128K runs = 147.7 tok/s vs MTP n3 219.8.

### b13400 (upstream v1.2.0)

| Ctx | Arm | Prefill | Decode | Mean draft len | Peak VRAM |
|---|---|---|---|---|---|
| 32K | **MTP n3** (T1) | 7,348 | **216.4** | 3.90 | 21,885 |
| 32K | MTP n4 (T1) | 7,705 | 239.9 | 3.88 | 21,811 |
| 32K | DFlash2 Q8 n6 (run 1) | 7,419 | 185.5 | 3.37 | 22,173 |
| 32K | DFlash2 Q8 n6 (run 2) | 7,408 | 141.5 | 2.52 | 22,149 |
| 32K | DFlash2 Q8 n3 | 7,382 | 124.7 | 1.95 | 22,146 |
| 32K | DFlash2 Q8 n8 | 7,508 | 122.5 | 2.13 | 22,175 |
| 32K | DFlash2 Q4_K_M n6 | 7,400 | 122.7 | 2.13 | 21,992 |
| 128K | **MTP n3** (T1) | 7,096 | **204.0** | 3.94 | 23,814 |
| 128K | DFlash2 Q8 n6 | 7,359 | 123.9 | 2.30 | 23,460 |

Acceptance for all DFlash2 arms is in `results/t2-*.json` (`summary.acceptance`).
N-max 3 and 8 did not help; Q4_K_M is not better than Q8_0 (and mean len is
exactly the same 2.13, so it is not a precision issue). On b13400 DFlash2
never beat MTP in the same configuration either.

## Identity check (greedy answer unchanged)

One greedy request (temp 0, top_k 1, seed 42, `ignore_eos`, 96 output tokens,
prompt = 2 questions + list of numbers) was run on the DFlash2 n6 server and
on the no-spec server, both b13029, ctx 32K, IQ4_XS q8_0:

| Arm | Output | Length | Decode |
|---|---|---|---|
| DFlash2 n6 | JSON `logs/t2-identity-old-dflash.json` | 404 chars | 139.8 tok/s |
| no spec | JSON `logs/t2-identity-old-off.json` | 404 chars | 132.4 tok/s |

`identical: True` — 404/404 characters are byte-for-byte identical. So
drafting did not change the answer for this example. (n=1, one short prompt —
sanity check only, not quality evidence.)

Incident note while running this check: a leftover server process
(`llama-server.exe` b13029, PID 22856) was still holding 21.7 GB VRAM and the
first attempt hung; the process was stopped, then the check was repeated with
two separate server logs (`132616` with spec, `132644` without spec) and VRAM
returned to 1.3 GB.

## Conclusions T2

1. **MTP remains the right drafter** in llama.cpp for Qwen4-35B-A3B on this
   machine. DFlash2 lost in every equivalent cell, except one non-reproduced
   128K run on the old build.
2. **DFlash2 variance is extreme** (mean len 6.44 → 2.13 across runs). That
   alone is a practical reason not to use it: throughput is unpredictable.
3. **Q4_K_M does not help** (122.7 tok/s, at or below Q8_0) and does not save
   meaningful VRAM (21,992 vs 22,173 MiB).
4. Therefore old backlog item #4 is closed as **tested and rejected**;
   prioritize T3 (Strata) / T5 (GSQ-RCO) next.

## Artifacts

- Aggregate: `results/t2-dflash-ab-2026-12-17.json` (11 arms)
- Per-arm: `results/t2*-summary.json` + `results/t2*-dflash.json`
- New script: `scripts/retest-dflash.ps1`
- Identity: `logs/t2-identity-old-dflash.json`, `logs/t2-identity-old-off.json`
- Server logs: `logs/server-128k-20261217-1*.log.err` (gitignored)
