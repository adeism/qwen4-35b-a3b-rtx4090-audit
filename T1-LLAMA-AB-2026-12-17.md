# T1 — llama.cpp b13029 (Unsloth) vs b13400/v1.2.0 (upstream), 2026-12-17

Same-day A/B on this RTX 4090 24 GB. Initial hypothesis (from the v1.2.0
release notes): in-graph MoE cache (#33963), scratch prefill reuse (#33473),
and pipelined direct I/O change the old conclusion that `--load-mode none` is
mandatory and `--moe-cache-mib auto` works. **That hypothesis was not
proven** — details below.

## Provenance (important for interpretation)

| | Old | New |
|---|---|---|
| Binary | `C:\Users\MSI\.unsloth\llama.cpp\build\bin\Release\llama-server.exe` | `C:\Users\MSI\qwen4-a3b-bench\llama-b13400\llama-server.exe` |
| Version | 1.1.1-dev build 13029 `19c1e868c` | 1.2.0-dev build 13400 `e14727229` |
| Build | MSVC 19.44, Unsloth team | Clang 22.1.8, ggml-org prebuilt `win-cuda-13.5-x64` |

Known confound: different compilers (MSVC vs Clang) and the Unsloth b13029
build may carry its own patches — the old log already contained "MoE cache
lookups of small batches run on the device", which upstream advertises as the
new feature #33963. So these numbers compare **the binaries available on this
machine today**, not a pure upstream-vs-old verdict. The CUDA 13 runtime from
Unsloth's torch is used by both (same PATH setup in `launch-profile.ps1`);
`--list-devices` verified CUDA0 on both.

**Breaking change found:** `--moe-cache-mib auto` is **rejected** by b13400
(`invalid stoi argument`; the help text dropped `|auto`). Old launchers that
do not set `-MoeCacheMiB` will fail to start with the new exe. In this test
the new arm uses explicit values 8192 (IQ4_XS; the log shows the cache is
disabled because all layers are resident) and 12288 (Q4_K_XL).

## Method

Same as the repo's Dec 9 retest: `scripts\bench.ps1`/`bench.py` (seed 1234,
`cache_prompt:false`, `ignore_eos:true`, temp 0/top_k 1, 368 output tokens),
the same prompt builder, mlproj vision loaded on CPU (default launcher),
KV q8_0, ubatch 1024, `--load-mode none` except the load-mode arm. Actual
prompts 30,664–30,670 tokens (32K) and 120,033–120,042 tokens (128K). One
sample per cell — per repo protocol, differences below 5% are treated as
noise; here almost all deltas are far above that and directionally consistent
across every paired arm.

## Results — UD-IQ4_XS

Prefill / decode tok/s. The Dec 9 old numbers (repo) are included as reference,
not as the main comparison (different day).

### 32K ctx, fill ±30.7K

| Arm | b13029 old | b13400 new | Δ prefill | Δ decode | Dec 9 (repo) |
|---|---|---|---|---|---|
| MTP off | 7,430 / 139.5 | 8,602 / 127.3 | **+15.8%** | −8.7% | 7,083* / 146.0 |
| n-max 2 | 6,797 / 231.2 | 7,535 / 187.4 | +10.9% | −18.9% | 244.0 |
| n-max 3 | 6,573 / 251.1 | 7,348 / 216.4 | +11.8% | −13.8% | 277.2 |
| n-max 4 | 6,722 / 282.7 | 7,705 / 239.9 | +14.6% | −15.1% | 286.8 |

*Dec 9 prefill is from a separate chat-API run (110K prompt).

Acceptance per position @32K: n2 old (1.000, 1.000) vs new (1.000, 0.984);
n3 old (0.989, 0.978, 0.978) vs new (0.979, 0.968, 0.957);
n4 old (1.000, 0.986, 0.986, 0.986) vs new (**0.949, 0.936, 0.910, 0.897**).

### 128K ctx, fill ±120K

| Arm | b13029 old | b13400 new | Δ prefill | Δ decode | Dec 9 (repo) |
|---|---|---|---|---|---|
| n-max 2 | 5,877 / 178.8 † | 6,886 / 167.0 | **+17.2%** | −6.6% | 212.0 |
| n-max 3 | 5,711 / 219.8 | 7,096 / 204.0 | +24.3% | −7.2% | 251.6 |
| n-max 4 | 5,901 / 210.7 | 7,067 / 201.7 | +19.8% | −4.3% | 260.2 |

† The first run of this arm collapsed in prefill (221 tok/s, 542 s; normal
VRAM placement 19,222 MiB on GPU, per-chunk stall pattern in the log) and was
**discarded as an environment anomaly**; the table uses the rerun (5,877 /
178.8). The raw file remains as `t1old-128k-n2-*` for the audit trail.

Acceptance @128K: n3 both builds (1.000, 0.98, 0.97); n4 old
(1.000, 0.986, 0.986, 0.986) vs new (**0.964, 0.916, 0.831, 0.711**) — draft
position 4 collapses on the new build, so n-max 4 no longer pays off
(201.7 < n3 204.0). On the old build today n4 is also ≤ n3 (210.7 < 219.8),
unlike the Dec 9 curve — one sample per cell, do not over-read.

Peak VRAM at 128K today is 23,716–24,012 MiB on both builds (repo Dec 9:
23,390) — fuller than the old records; do not raise ubatch above 1024.

## Results — UD-Q4_K_XL, `--cpu-moe`, 12 GiB cache, 32K, n-max 3

| Build / load-mode | Prefill | Decode | Peak VRAM |
|---|---|---|---|
| b13029, none (Dec 9: 2,348 / 167.5) | 2,402 | 146.4 | 17,611 |
| b13400, none | **1,081** | 147.6 | 17,121 |
| b13400, auto | 927 | 135.5 | 17,107 |
| b13400, dio | 1,177 | 158.9 | 17,121 |

- Prefill for the spilling quant **drops −55%** on the new build (decode
  unchanged). New log: `borrow_create: the MoE cache does not use the compute
  buffer: 318.76 MiB are free during generation and one layer needs 546.63
  MiB` — scratch reuse (#33473) does not engage in this configuration.
- The load-mode hypothesis **is not proven**: `auto` is still worst
  (927/135.5); `dio` is slightly best (1,177/158.9) but within one-sample
  noise against `none`. `--load-mode none` remains the right default in both
  builds.

## Conclusions T1

1. **Prefill IQ4_XS: the new build wins consistently** (+11% to +24%, 7/7 arms).
2. **MTP decode: the new build loses consistently** (−4% to −19%, 7/7 arms),
   partly because draft-position 3–4 acceptance dropped. The daily preset
   `run-speed.ps1` (128K, n-max 3) today: old 219.8 vs new 204.0 tok/s.
3. **Do not move the Q4_K_XL quality preset to b13400** — prefill is halved.
4. Practical recommendation: keep Unsloth b13029 as the default; b13400 only
   makes sense for prefill-dominated IQ4_XS workloads (reading a codebase,
   short answers) where the decode penalty is not noticeable.
5. Follow-up to get a clean upstream verdict: build b13400 from source with
   MSVC+CUDA13 (removing the compiler confound), then repeat the Q4_K_XL
   prefill cell and the IQ4_XS n4 cell. Until then, treat the decode delta as
   "the Clang prebuilt binary is slower here".

## Artifacts

- Summary of all arms: `results/t1-llama-ab-2026-12-17.json`
- Per-arm: `results/t1{old,new}-*.json` (including rerun `t1old-128k-n2r-*`
  and anomaly arm `t1old-128k-n2-*`)
- New binary help: `logs/llama-server-help-b13400.txt` (gitignored)
- Script changes for this test: `launch-profile.ps1` now accepts
  `-ServerExe` and `-LoadMode`; `retest-mtp.ps1` passes them through (and now
  actually forwards `-MoeCacheMiB`, which was not wired before).
