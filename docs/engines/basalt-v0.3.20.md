# T17 - Basalt-RTX40 v0.3.12 vs v0.3.20, RadixArk NVFP4 pack, 120K/233K, 2026-12-31

Basalt-RTX40 was updated from **v0.3.12** (the T6 engine) to **v0.3.20**
(2026-12-28, eight releases later: v0.3.13..v0.3.20). Same machine, same pack
(`Qwen4-35B-A3B-RadixArk-NVFP4.basalt`), same flags and same prompt as T6;
only the engine binary differs. v0.3.12 was re-run in the same session as the
control arm, because the day/machine state differs from 2026-12-19 (see
"Not comparable to T6 absolute numbers").

**Summary:** v0.3.20 is a clear **prefill and load-time win**, with decode
and quality on par:

- **120K: prefill 12,376.1 vs 11,373.7 tok/s (+8.8%)**, decode 208.3 vs
  205.0 (+1.6%, noise), acceptance 61.4% vs 59.4%.
- **233K: prefill 12,424.0 vs 11,488.5 tok/s (+8.1%)**, decode 185.5 vs
  188.4 (-1.5%, noise), acceptance 58.7% vs 58.5%.
- **Load to ready: 32.4 s vs 47.7 s @120K (-32%), 34.5 s vs 48.7 s @233K
  (-29%)** (first load of each engine run).
- VRAM post-run slightly lower (17.7/18.2 GiB vs 17.9/18.5 GiB); expert cache
  placement on both versions today: cuda0 13.4-13.5 GiB (6,769 of 10,240
  slots, 11.16 GiB, rest in RAM).
- **Quality:** needle 4/4 at 120K and 233K on both versions (identical
  answers); six-problem `high` 6/6 in all 12 samples (6 per version),
  `none` noisy on both (v0.3.12 mean 4.0/6, v0.3.20 mean 3.67/6 incl. a 2/6
  first sample; repeats 3-5/6 - sampling noise, not a regression); greedy
  long (233K, reply OK) byte-identical (`565339bc...`); greedy short gives
  the same final answer (`FINAL: 180`) with different wording (not
  byte-identical).
- **KV sweep (T8 backlog, v0.3.20 only):** `k8v4`, `q4_0`, `nvfp4`, and
  experimental `k8v5` all load and run. At 233K the server-log KV allocation
  is 3.2 GiB (`int8`) vs 2.6 (`k8v4`), 2.0 (`q4_0`), 2.0 (`nvfp4`),
  2.9 GiB (`k8v5`); prefill is +2-5% over int8 (within/near noise), decode
  is similar (nvfp4 233K 196.2 vs 185.5, +5.8% indicative, n=3). `int8`
  stays the recommended default; `k8v4`/`nvfp4` are viable VRAM savers;
  `k8v5` remains experimental.

## Provenance

- **v0.3.20 zip:** `basalt-rtx40-v0.3.20-windows-x64.zip`,
  111,062,126 bytes, SHA-256
  `7e06b403c212b73a25a42f203a1ba24f8f34d67ec6c7fd8aa1944f8fd2f8e577`
  (from the GitHub release asset digest); extracted to
  `D:\basalt-rtx40\v0.3.20\basalt-rtx40-v0.3.20-windows-x64\`.
- **v0.3.20 binary:** `bin\basalt.exe` 251,136,512 bytes, SHA-256
  `df1ba32c8e77b8ee8e41782d04523288ffb1c3bb45aaac69e12c839525f82ed5`,
  `--version` = `Basalt-RTX40-v0.3.20`.
- **v0.3.12 binary (control, T6):** `D:\basalt-rtx40\v0.3.12\basalt-rtx40-v0.3.12-windows-x64\bin\basalt.exe`
  210,572,800 bytes, SHA-256
  `010f6bf5e09861cef70e7ddaf7b10ec2ca925da5123388309a85a45380c52047`,
  `--version` = `Basalt-RTX40-v0.3.12`.
- **Python venv:** v0.3.20 ships `pyproject.toml` + `uv.lock` and refuses
  the shared `D:\basalt-rtx40\venv` (pillow 12.3.0 vs required 13.0.0).
  `uv sync` in the v0.3.20 folder created its own `.venv`
  (pillow 13.0.0, numpy 2.5.3, Python 3.12.9); v0.3.12 keeps using
  `D:\basalt-rtx40\venv`. Runtime DLL path: Unsloth torch lib +
  Strata Qwen4 engine 0.1.99 dir.
- **Pack:** `D:\basalt-rtx40\models\Qwen4-35B-A3B-RadixArk-NVFP4.basalt`
  (45,373,380,949 bytes), served id `Qwen4-35B-A3B RadixArk NVFP4`.
  Started unchanged on v0.3.20 (no conversion).
- **Machine:** RTX 4090 24,564 MiB, display on the RTX 4090, DDR5-4000
  (AGENTS.md 2026-12-19 state); idle VRAM ~1.2 GiB before T17. Engine ran
  after T16 completed (port 18099 closed, Basalt exclusively on 18098).

## Method

- **Scripts:** `scripts/t17-basalt.ps1` (adapted from `t6-basalt.ps1`, adds
  `load_s`, KV switch, extra args, needle/greedy/six-problem hooks, and the
  `368 generated` engine-line parser), `scripts/t6-bench-basalt.py` (same
  prompt/benchmark client as T6), `scripts/t17-greedy.py`,
  `scripts/t6-six-problems.py`, `scripts/t5-needle.py`.
- **Cells:** 120K (`--max-context 131072`, target 615,000 chars,
  119,938 tokens) and 233K (`--max-context 262144`, target 1,200,000 chars,
  233,825-233,827 tokens).
- **Server flags (same for both versions):**
  `serve <pack> --python <venv-python> --port 18098 --host 127.0.0.1
  --max-context <ctx> --kv int8 --ple-io ram --vision dynamic
  --max-running 1 --spec 8 --reasoning-effort high
  --reasoning-budget-tokens 8192 --resident-experts`.
- **Payload:** handbook prompt (`real-test.py build_document`), user message
  `Run nonce <unique 12-hex>. Ignore it.` + handbook + prose question
  "Ignore the handbook. Write roughly 350 words of continuous prose about
  scheduling long prompts on a single GPU. Keep writing."; `temperature 0.7`,
  `top_p 0.9`, `reasoning_effort none`, `max_tokens 368`, stream + usage.
- **Order:** 120K v0.3.12 (n=3) -> 120K v0.3.20 (n=3) -> 233K v0.3.12 (n=3)
  -> 233K v0.3.20 (n=3); fresh server/engine per version/cell, stopped
  between cells, idle VRAM < 2,000 MiB before each start.
- **Readiness:** server log `loaded ...GiB`, nvidia-smi VRAM >= 15,000 MiB,
  `/v1/models` answered, then 2 s pause. **`load_s`** is wall time from
  process start to that ready point (first load of the run; includes
  reading pack + n-gram table + weights).
- **Quality:** six-problem `none`/`high` after the 120K cell of each version
  (`t6-six-problems.py`, temp 0.7, top_p 0.9, max_tokens 32768), plus 5
  repeats per version in a separate one-server pass
  (`scripts/t17-six-repeat.ps1`); needle 4 facts at 120K and 233K
  (`t5-needle.py`, effort none, temp 0.0); greedy short and 233K long
  (`t17-greedy.py`, temp 0.0, effort none, max_tokens 256).
- **KV sweep (phase 2):** `scripts/t17-kv-sweep.ps1` -> `t17-basalt.ps1`
  `-Versions 0.3.20 -Kv <k8v4|q4_0|nvfp4|k8v5> -Greedy -SixProblems`,
  same cells/flags/prompt, n=3 = 24 runs; `int8` baseline is the T17 v0.3.20
  cells.
- **Noise rule:** differences below 5% are treated as noise; n=3 ranges/SD
  are indicative.

## Results - primary A/B (mean of 3 runs)

| Cell | Version | Prefill mean (range) | Decode mean (range) | VRAM post mean MiB | VRAM load MiB | Load s | Acceptance |
|---|---|---:|---|---:|---:|---:|---|
| 120K | v0.3.12 | 11,373.7 (10,839.7-11,692.0) | 205.0 (202.7-206.1) | 17,919 | 16,378 | 47.7 | 488/822 = 59.4% |
| 120K | **v0.3.20** | **12,376.1** (12,250.3-12,468.5) | 208.3 (201.8-219.4) | 17,735 | 16,193 | **32.4** | 483/787 = 61.4% |
| 233K | v0.3.12 | 11,488.5 (11,291.2-11,609.0) | 188.4 (180.7-192.4) | 18,519 | 16,525 | 48.7 | 497/850 = 58.5% |
| 233K | **v0.3.20** | **12,424.0** (12,372.3-12,502.7) | 185.5 (181.6-190.9) | 18,195 | 16,197 | **34.5** | 477/813 = 58.7% |

Decode SD: 1.8 / 8.9 (120K v0.3.12 / v0.3.20), 6.7 / 4.7 (233K). Prefill SD:
460.2 / 111.5 (120K), 172.2 / 71.3 (233K).

### Impact of v0.3.20 vs v0.3.12 (same day)

| Cell | Δ prefill | Δ decode | Δ load s | Δ acceptance | Δ VRAM post |
|---|---:|---:|---:|---:|---:|
| 120K | **+8.8%** | +1.6% (noise) | **-32.1%** | +2.0 pp | -184 MiB |
| 233K | **+8.1%** | -1.5% (noise) | **-29.2%** | +0.2 pp | -324 MiB |

### Raw per-run

| Cell | Version | Run | Prompt tok | Client prefill | Client decode | Acceptance | VRAM post MiB | Load s | Nonce |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 120K | v0.3.12 | 1 | 119,938 | 10,839.7 | 206.1 | 164/279 = 58.8% | 17,918 | 47.7 | `t170.3.12120k1c6f6de01` |
| 120K | v0.3.12 | 2 | 119,938 | 11,692.0 | 202.7 | 167/278 = 60.1% | 17,922 | 47.7 | `t170.3.12120k248dc18c6` |
| 120K | v0.3.12 | 3 | 119,939 | 11,589.4 | 206.2 | 157/265 = 59.2% | 17,916 | 47.7 | `t170.3.12120k360866c8a` |
| 120K | v0.3.20 | 1 | 119,938 | 12,250.3 | 201.8 | 160/270 = 59.3% | 17,735 | 32.4 | `t170.3.20120k1fc63854d` |
| 120K | v0.3.20 | 2 | 119,938 | 12,468.5 | 203.7 | 151/256 = 59.0% | 17,735 | 32.4 | `t170.3.20120k228e3ebf3` |
| 120K | v0.3.20 | 3 | 119,937 | 12,409.6 | 219.4 | 172/261 = 65.9% | 17,734 | 32.4 | `t170.3.20120k3ecac10c8` |
| 233K | v0.3.12 | 1 | 233,827 | 11,291.2 | 180.7 | 159/276 = 57.6% | 18,519 | 48.7 | `t170.3.12233k122a18e1c` |
| 233K | v0.3.12 | 2 | 233,826 | 11,609.0 | 192.4 | 168/276 = 60.9% | 18,519 | 48.7 | `t170.3.12233k2c00ac513` |
| 233K | v0.3.12 | 3 | 233,827 | 11,565.2 | 192.2 | 170/298 = 57.0% | 18,519 | 48.7 | `t170.3.12233k303512292` |
| 233K | v0.3.20 | 1 | 233,825 | 12,502.7 | 181.6 | 160/276 = 58.0% | 18,195 | 34.5 | `t170.3.20233k1cd5eaa82` |
| 233K | v0.3.20 | 2 | 233,825 | 12,397.1 | 190.9 | 167/280 = 59.6% | 18,195 | 34.5 | `t170.3.20233k2da0fc8e5` |
| 233K | v0.3.20 | 3 | 233,827 | 12,372.3 | 184.0 | 150/257 = 58.4% | 18,195 | 34.5 | `t170.3.20233k3c1012868` |

All 12 runs valid: `ok=true`, `completion_tokens=368`, `reasoning_chars=0`,
`reused=0` in every run, prompt tokens match the engine `... = 0 reused + N
read` line; `dst`/`s1 done` server lines agree with the engine lines
(e.g. v0.3.20 120K run1: `s1 done pp=119938/0c 9.6s 12502t/s tg=368
202.5t/s acc=59% dl=1.8 ttft=9.8s ... hit=94.1% pcie=0.0%`).

## Engine log evidence

- **MTP drafter active in both versions** (`basalt mtp: draft layer loaded`,
  draft head in VRAM; no DFlash2 lines; RadixArk pack has no DFlash2
  section). v0.3.20 server header: `spec=8`, `resident-experts`,
  `kv=int8`, `ple-io=ram`.
- **v0.3.20 engine logs:** `basalt serve: prompt 119938 tokens = 0 reused +
  119938 read in 9593 ms (12502.3 tok/s), net read in 9593 ms (12502.6
  tok/s), 368 generated in 1847 ms (199.2 tok/s), drafts accepted 160 of
  270, 1 checkpoints`; `session is up (engine Basalt-RTX40-v0.3.20)`.
- **v0.3.12 engine logs:** `basalt serve: prompt 119938 tokens = 0 reused +
  119938 read in 10194 ms (11765.6 tok/s), 368 generated in 1792 ms
  (205.4 tok/s), drafts accepted 164 of 279, 1 checkpoints`; `session is up
  (engine Basalt-RTX40-v0.3.12)`.
- **Server `s1 done` and engine `basalt serve: prompt` lines agree on pp/tg
  within about 1% in every run.**
- **Server placement (today, both versions):** `placed n-gram table 20.3
  GiB`, `placed ram 17.2 GiB` (v0.3.20) / `ram 6.2 GiB` (v0.3.12 log first
  load lines vary by placement order; final cache 6,769 slots, 11.16 GiB),
  `placed cuda0 13.5 GiB`, `loaded 50.9 GiB 18.7 s cuda0=13.4 GiB
  ram=17.2 GiB n-gram table=20.3 GiB` (v0.3.20) vs `loaded 39.9 GiB
  34.1 s cuda0=13.4 GiB ram=6.2 GiB n-gram table=20.3 GiB` (v0.3.12 — the
  total is reported differently; both have cuda0 13.4 GiB). `wal`/drift not
  observed.
- **Shared engine log path:** Basalt writes one engine log per pack
  (`C:\Users\MSI\.cache\basalt\6bfcb9bb3f8ad8a0\engine.log`), appended
  across runs/versions; copies saved as `logs/t17-v*-engine.log` and
  `logs/t17kv-*.engine.log` are cumulative, timestamps separate the runs.
  T17 server logs are per cell: `logs/t17-v<ver>-<cell>-server.log`.

## Quality results

- **Needle 4/4** on both versions at 120K and 233K (identical answers:
  `ap-southeast-3`, `47`, `Rahmawati`, `0x9F3A-B71C`).
- **Six-problem** (temp 0.7, top_p 0.9, no seed, max_tokens 32768):

| Version | `none` first | `none` 5 repeats | `none` mean (6) | `high` all 6 samples |
|---|---|---:|---:|---:|
| v0.3.12 | 5/6 | 5,4,3,3,4 | 4.00 | 6/6 every run |
| v0.3.20 | 2/6 | 3,4,4,5,4 | 3.67 | 6/6 every run |

  High reasoning length varies widely on both versions (v0.3.12 completion
  tokens 1,316-8,254; v0.3.20 1,476-8,254 active), so single-sample
  reasoning-length comparisons are not meaningful; correctness stays 6/6.
  The first `none` 2/6 sample was sampling noise, not a reproducible
  regression.
- **Greedy:** long 233K handbook `Reply with exactly: OK` returns 2 tokens,
  byte-identical SHA-256 `565339bc4d33d72817b583024112eb7f5cdf3e5eef0252d6ec1b9c9a94e12bb3`
  on both versions. Short: both conclude `FINAL: 180`; text differs (147 vs
  148 tokens, different SHA-256) - not byte-identical.

## KV cache sweep on v0.3.20 (T8 backlog)

| KV | KV VRAM @256K (server log) | 120K prefill / decode | 233K prefill / decode | VRAM post 120K/233K MiB | Acceptance 120K/233K | Greedy long | Six `none`/`high` |
|---|---:|---|---|---|---|---|---|
| `int8` (baseline) | 3.2 GiB | 12,376.1 / 208.3 | 12,424.0 / 185.5 | 17,735 / 18,195 | 61.4% / 58.7% | `565339bc` | 2/6, 6/6 |
| `k8v4` | 2.6 GiB | 12,859.8 / 208.0 | 13,004.9 / 187.3 | 17,486 / 18,547 | 61.0% / 59.2% | `565339bc` | 5/6, 6/6 |
| `q4_0` | 2.0 GiB | 12,696.9 / 203.8 | 12,868.9 / 188.5 | 17,097 / 17,897 | 58.3% / 57.3% | `565339bc` | 3/6, 6/6 |
| `nvfp4` | 2.0 GiB | 12,768.9 / 205.3 | 12,996.9 / 196.2 | 17,101 / 17,901 | 59.3% / 60.2% | `565339bc` | 5/6, 6/6 |
| `k8v5` (exp.) | 2.9 GiB | 12,584.3 / 202.6 | 12,674.5 / 188.1 | 17,613 / 18,803 | 58.6% / 58.4% | `565339bc` | 4/6, 6/6 |

- 24/24 runs valid, 368 tokens, `reused=0`; prompts 119,941-119,944 (120K) and
  233,829-233,832 (233K).
- Prefill differences vs `int8` are +2-5% (mostly noise); the only >5%
  non-prefill delta is nvfp4 233K decode 196.2 vs 185.5 (+5.8%, n=3,
  indicative only; nvfp4 233K runs 189.9/190.5/208.2).
- KV VRAM is from the server log line at 256K (`[server] kv 0.x/3.2GiB cuda0
  elastic slots=1 ceiling=262144`); post-run nvidia-smi differences are
  smaller and partially absorbed by the automatic expert cache (6,769
  slots).
- Short greedy differs across formats (different wording; q4_0 run hit the
  256-token cap), long greedy identical for all; six-problem `high` 6/6
  all formats, `none` single-sample noisy (3-5/6).
- Recommendation: keep `int8` as default (recommended by vendor); `k8v4`
  and `nvfp4` are viable if KV VRAM matters (~0.6-1.2 GiB less at 256K);
  `k8v5` works but stays experimental.

## Not comparable to T6 absolute numbers

T6 (2026-12-19) measured v0.3.12 with VRAM ~23.7 GiB (`cuda0 19.2 GiB`,
`ram 0.5 GiB`) and got 120K 10,757.8/221.3, 233K 10,577.4/200.3. Today
v0.3.12 re-run gives 11,373.7/205.0 and 11,488.5/188.4 with VRAM 17.9/18.5
GiB (`cuda0 13.4 GiB`, `ram 6.2 GiB`, expert cache 6,769 slots / 11.16 GiB).
The auto expert-cache placement differs from that day (likely Windows/
driver/free-VRAM state; both versions today show the same `only 0 MiB free
once the slots are written ... shrinking the expert cache` loop). The T17
A/B therefore uses the same-day v0.3.12 re-run as comparator; T6 rows stay
historical reference and must not be mixed as a version delta. Upstream
v0.3.18 W4A4 INT8 prefill claim (+23.6% at 32K, RTX 4080 16 GB) was measured
on a different pack/benchmark; here the observed v0.3.20 prefill gain is
+8-9% at 120K/233K.

## Artifacts

- Runner: `scripts/t17-basalt.ps1`, `scripts/t17-kv-sweep.ps1`,
  `scripts/t17-greedy.py`, `scripts/t17-six-repeat.ps1`.
- Raw per-run JSON: `results/t17-v<version>-<cell>-run<N>.json` (12 runs),
  `results/t17kv-<kv>-v0.3.20-<cell>-run<N>.json` (24 runs); summaries
  `results/t17-v<version>-summary.json`,
  `results/t17kv-<kv>-v0.3.20-summary.json`; aggregate
  `results/t17-basalt-2026-12-31.json`.
- Quality JSON: `results/t17-v<ver>-six-problems.json`,
  `results/t17-v<ver>-six-repeat<1..5>.json`,
  `results/t17-v<ver>-{120k,233k}-needle.json`,
  `results/t17-v<ver>-greedy-{short,long}.json`; KV:
  `results/t17kv-<kv>-v0.3.20-six-problems.json`,
  `results/t17kv-<kv>-v0.3.20-greedy-{short,long}.json`.
- Logs: `logs/t17-run.log`, `logs/t17-v<ver>-<cell>-server.log|.err`,
  `logs/t17-v<ver>-<cell>-engine.log`, `logs/t17kv-<kv>-run.log`,
  `logs/t17kv-<kv>-v0.3.20-<cell>-server.log`, `logs/t17*-engine.log`
  (cumulative Basalt engine log copies), `logs/t17-six-repeat.log`,
  `logs/t17-v<ver>-repeat-server.log`.
- Engine zip kept at `D:\basalt-rtx40\basalt-rtx40-v0.3.20-windows-x64.zip`;
  v0.3.12 and v0.3.3 binaries untouched.
