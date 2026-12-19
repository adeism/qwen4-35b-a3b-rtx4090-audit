# T6 - Basalt-RTX40 v0.3.3 vs v0.3.12, RadixArk NVFP4 pack, 120K/233K, 2026-12-19

Fair A/B of **v0.3.3 vs v0.3.12 on the same RadixArk NVFP4 pack** with the
Basalt-RTX40 engine, 120K and 233K context. Prompt, bench script, sampling,
server flags, and machine are the same for both arms; only the engine binary
differs. Both versions use the MTP drafter from the same pack (`--spec 8`),
not DFlash2.

**Summary:** v0.3.12 is **faster than v0.3.3 in both cells**, far above the
5% noise threshold:

- **120K: decode 221.3 vs 193.4 tok/s (+14.4%)**, prefill 10,757.8 vs
  9,394.3 tok/s (+14.5%). All 3 v0.3.12 runs (decode 215.9-228.1) sit above
  all 3 v0.3.3 runs (189.6-199.6).
- **233K: decode 200.3 vs 167.1 tok/s (+19.9%)**, prefill 10,577.4 vs
  9,607.8 tok/s (+10.1%). All 3 v0.3.12 runs (decode 193.9-207.3) sit above
  all 3 v0.3.3 runs (162.1-171.9).
- **Acceptance rose while fewer drafts were offered**: 59.5% vs 53.1%
  (+6.4 pp) with 808 vs 988 drafts @120K; 59.6% vs 56.0% (+3.6 pp) with
  812 vs 911 drafts @233K. The drafter is more efficient, not guessing more.
- **VRAM practically the same**: post-run mean 23,736 vs 23,804 MiB @120K
  (-68 MiB) and 23,694 vs 23,694 MiB @233K (0 MiB); load 22,728 vs 22,738 MiB
  and 22,780 vs 22,745 MiB.
- **Quality**: six-problem smoke shows the same pattern in both versions —
  effort `none` 5/6 (problem E wrong), effort `high` 6/6 with reasoning.
  This test is one run per effort/version, not part of the 368-token speed
  cells.
- **MTP confirmed in both versions' logs** (`basalt mtp: draft layer loaded`,
  `draft head over 106568 tokens`); no DFlash2 path.
- **Historical baselines are not method-equivalent**: the old RadixArk v0.3.3
  figures (decode 241 @120K / 186 @233K) used temp 0.0, default thinking,
  fixed nonce + prompt cache, and did not wait for load to finish. Do not mix
  them as a direct A/B with T6 numbers; see the historical comparison section.

## Method

- **Arms**: `basalt.exe` Basalt-RTX40 v0.3.3 (206,982,144 bytes,
  `D:\basalt-rtx40\v0.3.3\basalt-rtx40-v0.3.3-windows-x64\bin\basalt.exe`)
  vs v0.3.12 (210,572,800 bytes,
  `D:\basalt-rtx40\v0.3.12\basalt-rtx40-v0.3.12-windows-x64\bin\basalt.exe`).
- **Pack**: `D:\basalt-rtx40\models\Qwen4-35B-A3B-RadixArk-NVFP4.basalt`
  (45,373,380,949 bytes), served model `Qwen4-35B-A3B RadixArk NVFP4`, drafter
  MTP sidecar inside the pack (no DFlash2 section).
- **Same server flags for both versions**:
  `serve <pack> --python D:\basalt-rtx40\venv\Scripts\python.exe --port 18098
  --host 127.0.0.1 --max-context <131072|262144> --kv int8 --ple-io ram
  --vision dynamic --max-running 1 --spec 8 --reasoning-effort high
  --reasoning-budget-tokens 8192 --resident-experts`.
- **Cells**: **120K** = `--max-context 131072`, target prompt 615,000 chars
  (119,935-119,937 tokens); **233K** = `--max-context 262144`, target prompt
  1,200,000 chars (233,823-233,825 tokens).
- **Prompt**: builder `scripts\real-test.py` (`build_document`); user message
  = `Run nonce <unique 12-hex>. Ignore it.` + handbook 615K/1.2M chars + prose
  question "Ignore the handbook. Write roughly 350 words of continuous prose
  about scheduling long prompts on a single GPU. Keep writing."; `max_tokens=368`.
- **Sampling explicit in the request payload**: `temperature 0.7`, `top_p 0.9`,
  `reasoning_effort "none"`, stream. The server header does print the defaults
  `temp=1.0 top_p=0.95 top_k=20`; that is not T6's actual sampling. The engine
  log confirms output without reasoning (`reasoning_chars=0`; `reasoning 0`).
- **No prompt cache**: a unique random 12-hex nonce at the start of every
  prompt; every T6 engine log shows `0 reused + N read`.
- **Readiness**: wait for server log `weights loaded` AND `nvidia-smi` VRAM
  ≥ 15,000 MiB, then a 2 s pause before the first request. `/v1/models` is
  not used as a readiness marker (it can answer before weights/drafter/table
  finish loading).
- **Runs**: fresh server + engine per cell per version; **3 runs per cell per
  version = 6 runs per version (12 runs total)**. Between cells, server/engine
  are stopped and idle VRAM checked back below 2,000 MiB.
- **Metrics**: client decode `(completion_tokens - 1) / (total_s - t_first_token_s)`;
  client prefill `prompt_tokens / t_first_token_s`; cross-checked with the
  engine line `basalt serve: prompt ...` (pp, tg, `drafts accepted a of b`)
  and the server line `s1 done` (pp, tg, acc, dl, ttft, hit=expert-cache hit).
  VRAM recorded via `nvidia-smi --query-gpu=memory.used` after load and after
  each generate; table figures are post-generate observations.
- **Noise rule**: differences < 5% are treated as noise. Ranges and Welch t
  (n=3) are reported as indication, not the basis for a single claim.
- **Six-problem smoke**: `scripts\t6-six-problems.py` after the 120K cell of
  each version; two requests (`reasoning_effort` none then high, `max_tokens
  32768`, temp 0.7, top_p 0.9) with the same six problems/answers as
  `D:\basalt-rtx40\ab-basalt.py`.

## Results

### Summary (mean of 3 valid runs per cell/version, tok/s)

| Cell | Version | n | Client prefill mean (range) | Client decode mean (range) | Engine tg mean | Engine pp mean | Server ttft (s) | VRAM post mean (range) MiB | VRAM load MiB | Acceptance |
|---|---|---:|---|---|---:|---:|---:|---|---:|---|
| 120K | v0.3.3 | 3 | 9,394.3 (8,651.2-9,850.2) | 193.4 (189.6-199.6) | 193.5 | 9,739.9 | 12.43 | 23,804 (23,784-23,822) | 22,738 | 525/988 = 53.1% |
| 120K | v0.3.12 | 3 | **10,757.8** (9,982.5-11,176.3) | **221.3** (215.9-228.1) | **221.0** | **11,108.8** | 10.87 | **23,736** (23,721-23,759) | 22,728 | **481/808 = 59.5%** |
| 233K | v0.3.3 | 3 | 9,607.8 (9,274.3-9,816.9) | 167.1 (162.1-171.9) | 167.4 | 9,813.8 | 24.03 | 23,694 (23,686-23,709) | 22,745 | 510/911 = 56.0% |
| 233K | v0.3.12 | 3 | **10,577.4** (10,437.9-10,734.4) | **200.3** (193.9-207.3) | **200.3** | **10,785.1** | 21.77 | 23,694 (23,667-23,719) | 22,780 | **484/812 = 59.6%** |

Decode SD: 5.4 / 6.2 (120K v0.3.3 / v0.3.12) and 4.9 / 6.7 (233K). Prefill SD:
649.0 / 672.2 and 291.9 / 149.0. Server-side agrees with the client: server tg
222.5 vs 194.3 (+14.5%) @120K and 201.5 vs 168.0 (+19.9%) @233K; server pp
11,109.0 vs 9,740.0 (+14.1%) and 10,785.0 vs 9,813.7 (+9.9%).

### Impact of v0.3.12 vs v0.3.3

| Cell | Δ client prefill | Δ client decode | Δ engine tg | Δ engine pp | Δ server ttft | Δ acceptance | Δ VRAM post mean |
|---|---:|---:|---:|---:|---:|---:|---:|
| 120K | **+14.5%** | **+14.4%** | **+14.2%** | **+14.1%** | -12.6% | +6.4 pp | -68 MiB |
| 233K | **+10.1%** | **+19.9%** | **+19.6%** | **+9.9%** | -9.4% | +3.6 pp | 0 MiB |

All speed deltas are far above the 5% noise threshold. In both cells, decode
and prefill **all 3 v0.3.12 runs sit above all 3 v0.3.3 runs** (non-overlapping
ranges). Welch t (n=3, indicative): 120K decode t=5.86 (df 3.93), prefill
t=2.53 (df 4.0); 233K decode t=6.91 (df 3.66), prefill t=5.12 (df 2.98).
v0.3.12 offered 180 fewer drafts (120K) and 99 fewer (233K) with higher
acceptance, so total drafts per output token are more efficient.

### Raw per-run

| Cell | Version | Run | Prompt tok | Out tok | Client prefill | Client decode | Engine tg | Acceptance | VRAM post MiB | Client TTFT (s) | Total (s) | Nonce |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| 120K | v0.3.3 | 1 | 119,936 | 368 | 8,651.2 | 191.0 | 191.2 | 171/313 = 54.6% | 23,784 | 13.86 | 15.79 | `t60.3.3120k1e3aa300c` |
| 120K | v0.3.3 | 2 | 119,935 | 368 | 9,681.5 | 199.6 | 199.6 | 184/345 = 53.3% | 23,806 | 12.39 | 14.23 | `t60.3.3120k280ded20f` |
| 120K | v0.3.3 | 3 | 119,937 | 368 | 9,850.2 | 189.6 | 189.8 | 170/330 = 51.5% | 23,822 | 12.18 | 14.11 | `t60.3.3120k355f8d743` |
| 120K | v0.3.12 | 1 | 119,937 | 368 | 9,982.5 | 228.1 | 227.3 | 169/277 = 61.0% | 23,721 | 12.02 | 13.62 | `t60.3.12120k15d422ca7` |
| 120K | v0.3.12 | 2 | 119,937 | 368 | 11,114.7 | 219.9 | 219.9 | 156/266 = 58.6% | 23,759 | 10.79 | 12.46 | `t60.3.12120k278a6ca1b` |
| 120K | v0.3.12 | 3 | 119,937 | 368 | 11,176.3 | 215.9 | 215.9 | 156/265 = 58.9% | 23,728 | 10.73 | 12.43 | `t60.3.12120k3a88dfc01` |
| 233K | v0.3.3 | 1 | 233,824 | 368 | 9,274.3 | 167.3 | 167.6 | 162/290 = 55.9% | 23,709 | 25.21 | 27.41 | `t60.3.3233k1ec269465` |
| 233K | v0.3.3 | 2 | 233,824 | 368 | 9,816.9 | 171.9 | 172.2 | 186/321 = 57.9% | 23,686 | 23.82 | 25.95 | `t60.3.3233k2265d37fb` |
| 233K | v0.3.3 | 3 | 233,824 | 368 | 9,732.1 | 162.1 | 162.4 | 162/300 = 54.0% | 23,686 | 24.03 | 26.29 | `t60.3.3233k3be7444b9` |
| 233K | v0.3.12 | 1 | 233,824 | 368 | 10,437.9 | 207.3 | 206.9 | 166/272 = 61.0% | 23,719 | 22.40 | 24.17 | `t60.3.12233k1cce32b39` |
| 233K | v0.3.12 | 2 | 233,823 | 368 | 10,559.8 | 193.9 | 194.0 | 158/277 = 57.0% | 23,697 | 22.14 | 24.04 | `t60.3.12233k29bafdeef` |
| 233K | v0.3.12 | 3 | 233,825 | 368 | 10,734.4 | 199.7 | 199.9 | 160/263 = 60.8% | 23,667 | 21.78 | 23.62 | `t60.3.12233k343b559db` |

All 12 runs valid: `ok=true`, `completion_tokens=368`, `reasoning_chars=0`,
unique nonces (12/12), and client prompt tokens match the engine line
`basalt serve: prompt N tokens = 0 reused + N read`.

## Engine log evidence (not assumptions)

Engine line (`C:\Users\MSI\.cache\basalt\6bfcb9bb3f8ad8a0\engine.log`) and
the per-cell/version server log:

- **MTP drafter loaded in both versions** (the RadixArk pack has no DFlash2
  section; no DFlash2/`--draft` lines in the server arguments):
  - v0.3.3: `basalt mtp: draft layer loaded, 423 MiB of VRAM (experts 216,
    dense 42)` @120K and `571 MiB` @233K; `basalt mtp: draft head over 106568
    tokens (221.1 MiB)`; server header `spec=8`.
  - v0.3.12: `basalt mtp: draft layer loaded, 429 MiB of VRAM (experts 216,
    dense 42)` @120K and `577 MiB` @233K; `basalt mtp: draft head over 106568
    tokens (221.1 MiB)`; server header `spec=8`.
- **Session and completion lines**: v0.3.3 `session is up (engine
  Basalt-RTX40-v0.3.3)` 09:18:51 / 09:20:29; v0.3.12 `session is up (engine
  Basalt-RTX40-v0.3.12)` 09:22:29 / 09:24:05. Example engine line for the
  120K v0.3.3 run 2:
  `basalt serve: prompt 119935 tokens = 0 reused + 119935 read in 12296 ms
  (9752.0 tok/s), 368 generated in 1844 ms (199.6 tok/s), drafts accepted 184
  of 345, 1 checkpoints`; v0.3.12 run 1:
  `prompt 119937 tokens = 0 reused + 119937 read in 10985 ms (10924.8 tok/s),
  368 generated in 1619 ms (227.3 tok/s), drafts accepted 169 of 277, 1
  checkpoints`. Server line `s1 done` matches (`pp=119937/0c 11.0s 10925t/s
  tg=368 229.0t/s acc=61% dl=1.8 ttft=11.1s end=length hit=100.0%
  pcie=0.0%`).
- **No prompt cache**: all 12 T6 engine lines state `0 reused + N read`;
  `hit=` in `s1 done` is expert-cache hit (98.6-100.0%), not prompt cache.
- **The 20.27 GiB n-gram/PLE table is present in both versions** (system
  RAM), not a new v0.3.12 feature:
  - v0.3.3: server log `loading the n-gram table into system ram
    ... 20.3/20.3 GiB`; `loaded 19.7GiB 37.6s cuda0=19.2GiB ram=0.5GiB`; engine
    log `basalt: PLE table 20.27 GiB staged in anonymous RAM`.
  - v0.3.12: server log `loaded 39.9GiB 33.4s cuda0=19.2GiB ram=0.5GiB
    n-gram table=20.2GiB`; engine log `basalt: n-gram table 20.27 GiB: its RAM
    taken in 1.2 s`. The `loaded` difference (19.7 vs 39.9 GiB) is reporting
    format (v0.3.12 sums the table), not an extra 20 GiB or a change in GPU
    placement (`cuda0=19.2GiB`, `ram=0.5GiB` identical).
- **Behavior differences visible in the logs**: v0.3.3 uses `prompt chunk
  auto: 65536 tokens`, v0.3.12 `prompt chunk auto: 16384 tokens` plus `prompt
  path warmed by two internal prompts of 16385 and 8449 tokens (both read) in
  2.9 s`; v0.3.12 also prints `basalt verify: window up to 8 tokens ... (100%
  VRAM resident: zero-doorbell graph)`. T6 does not isolate which change
  caused the gain; these are log notes only.
- **Stale line note**: the v0.3.3 120K summary kept the last 6 drafter lines
  at readiness; one `09:17:30 draft head tiers` line came from the previous
  server. The active-session 120K lines are 09:18:50 `draft layer loaded` /
  09:18:51 `session is up` / 09:19:18 `draft head over`; all measured runs
  were between 09:19:37-09:26:00.
- **Post-generate VRAM** is consistent: ~23.7 GiB (VRAM post-run figures in
  the table), with 1.7-2.0 GiB free while everything is loaded. Idle VRAM
  after all servers/engines were stopped: **1,636 MiB** (`nvidia-smi`; final
  check 1,758 MiB, still < 2,000 MiB).

## Historical comparison (different method - do not mix)

### A. Old-method v0.3.3 RadixArk (Dec 8, `basalt-arm.ps1` + `bench-strata.py`)

| Cell | Bench decode | Engine tg | Note |
|---|---:|---:|---|
| 120K | 241.0 (runs 239.8 / 242.1) | 263.2 | server `s1 done`: pp=119923/0c 11.6s 10300t/s tg=368 263.3t/s acc=56% dl=2.3 ttft=11.8s (run 2 reused 119,919 tokens) |
| 233K | 186.0 (runs 192.3 / 179.8) | 207.2 | server `s1 done`: pp=233811/0c 22.7s 10307t/s tg=368 214.2t/s acc=53% (run 2 reused 233,807 tokens) |

Method differences vs T6: **temperature 0.0**, top_p unset, server-default
reasoning high/budget 168 (`thinking budget reached`), a completely different
question ("which region is the Helios ingestion service deployed in? One
line."), fixed nonce `mtpab1208fix` so run 2 hit the prompt cache, and
`/v1/models` answered before load finished so the first request queued
mid-load (t_first client ~49.8 s vs server ttft 11.8 s; client prefill
2,406/3,832 tok/s invalid). Therefore **241/186 is not an A/B baseline for
T6**: the same v0.3.3 under T6's controlled method gives 193.4/167.1 tok/s.
Most of the gap comes from method (sampling/thinking/prompt/cache), not a
binary regression. Comparing T6 v0.3.12 (221.3/200.3) to the old figures
gives -8.2% @120K and +7.7% @233K, but this cross-method comparison is not a
valid claim.

### B. Old pack `Qwen4-35B-A3B-NVFP4.basalt` v0.3.3, 1-run prose (`basalt-bench.py`)

`basalt-bench.py` uses temp 0.7 / top_p 0.9 / effort none, the same prose
question, 368 tokens, 1 run per cell:

| Cell | Old pack v0.3.3 decode | T6 RadixArk v0.3.3 | T6 RadixArk v0.3.12 | v0.3.12 vs old pack |
|---|---:|---:|---:|---:|
| 120K | 183.9 | 193.4 (+5.2%) | 221.3 | **+20.3%** |
| 233K | 155.9 | 167.1 (+7.2%) | 200.3 | **+28.5%** |

Old pack prefill 10,481.1 / 10,391.5 vs T6 v0.3.12 10,757.8 (+2.6%) /
10,577.4 (+1.8%); v0.3.3 T6 9,394.3 (-10.4%) / 9,607.8 (-7.5%). **Different
pack and only 1 run for the old pack**, so this is an indication, not a
controlled comparison. The only valid A/B comparison in T6 is v0.3.12 vs
v0.3.3 on the same RadixArk pack (Results section).

## Six-problem smoke (quality)

| Version | Effort | Correct | Out tokens | Wall (s) | tok/s | Reasoning chars | Wrong answers |
|---|---|---:|---:|---:|---:|---:|---|
| v0.3.3 | none | 5/6 | 809 | 2.75 | 330.1 | 0 | E=136 (should be 115) |
| v0.3.3 | high | 6/6 | 1,906 | 5.00 | 398.7 | 2,868 | - |
| v0.3.12 | none | 5/6 | 823 | 3.08 | 311.2 | 0 | E=109 (should be 115) |
| v0.3.12 | high | 6/6 | 1,986 | 6.26 | 327.0 | 3,174 | - |

Both versions failed the same problem E at effort `none` and got all 6/6 at
effort `high`; the engine log also records `0 reused` and `reasoning 0` for
effort `none`. The wall/tok/s figures here come from the short prompt
(~261-262 tokens), one run per effort/version, and are **not** part of the
368-token speed cells.

## Limitations

- One machine (RTX 4090 24 GB), one pack (RadixArk NVFP4), KV int8, effort
  none, temperature 0.7, 368-token prose prompt; n=3 per cell/version.
- T6 compares only the two endpoint binaries; it does not isolate
  intermediate release changes (releases 0.3.4-0.3.12 include the Ada decode
  path restoration in v0.3.8 and KV prefill changes in v0.3.11; v0.3.12 itself
  is a bug-fix release). Specific mechanism claims beyond the logs are not
  supported by T6's design.
- No greedy identity/needle test in T6; quality is represented by the
  six-problem smoke above.
- The v0.3.12 server header prints default sampling (`temp=1.0 top_p=0.95
  top_k=20`), but T6 requests explicitly send 0.7/0.9/effort none.
- Historical figures 241/186 and 183.9/155.9 use different methods/packs and
  must not be used as direct A/B comparators.

## Conclusions T6

1. **v0.3.12 is faster than v0.3.3 on the same RadixArk NVFP4 pack**:
   decode **+14.4%** @120K (221.3 vs 193.4 tok/s) and **+19.9%** @233K (200.3
   vs 167.1 tok/s); prefill **+14.5%** and **+10.1%**; server ttft down
   12.6% and 9.4%. All v0.3.12 runs sit above all v0.3.3 runs and the
   differences are far above the 5% noise threshold.
2. **Drafter efficiency rose**: acceptance +6.4 pp / +3.6 pp with fewer drafts
   offered (808 vs 988 and 812 vs 911); MTP drafter is active in both versions.
3. **No VRAM cost**: post-run mean practically the same (23,736 vs 23,804 MiB
   @120K; 23,694 vs 23,694 MiB @233K) and both versions load the 20.27 GiB
   table in system RAM with the same GPU placement (`cuda0=19.2GiB`).
4. **Quality on par in the smoke**: 5/6 effort none (same wrong problem E),
   6/6 effort high in both versions.
5. **Upgrading to v0.3.12 is supported by the data for the RadixArk NVFP4
   pack**; claims of a win/loss against the old 241/186 baseline are invalid
   because the method differs. For production comparison, repeat with
   production questions/sampling and a greedy check if needed.

## Artifacts

- Aggregate JSON: `results\t6-basalt-2026-12-19.json`
- Per-version summaries: `results\t6-v0.3.3-summary.json`,
  `results\t6-v0.3.12-summary.json`
- Per-run: `results\t6-v0.3.3-{120k,233k}-run{1,2,3}.json`,
  `results\t6-v0.3.12-{120k,233k}-run{1,2,3}.json`
- Six-problem: `results\t6-v0.3.3-six-problems.json`,
  `results\t6-v0.3.12-six-problems.json`
- Scripts: `scripts\t6-basalt.ps1`, `scripts\t6-bench-basalt.py`,
  `scripts\t6-six-problems.py`, `scripts\real-test.py`
- Console log: `logs\t6-v033-console.log`, `logs\t6-v0312-console.log`
- Server logs: `logs\t6-v0.3.3-120k-server.log`,
  `logs\t6-v0.3.3-233k-server.log`, `logs\t6-v0.3.12-120k-server.log`,
  `logs\t6-v0.3.12-233k-server.log`
- Engine log: `C:\Users\MSI\.cache\basalt\6bfcb9bb3f8ad8a0\engine.log`
- Binaries: `D:\basalt-rtx40\v0.3.3\basalt-rtx40-v0.3.3-windows-x64\bin\basalt.exe`,
  `D:\basalt-rtx40\v0.3.12\basalt-rtx40-v0.3.12-windows-x64\bin\basalt.exe`
- Pack: `D:\basalt-rtx40\models\Qwen4-35B-A3B-RadixArk-NVFP4.basalt`
- Historical baseline: `docs/mtp-and-basalt.md`,
  `results\basalt-ab-radix-*.json`, `results\basalt-*-prose.json`
- Idle VRAM after all servers/engines were stopped: **1,636 MiB** (`nvidia-smi`;
  final check 1,758 MiB).
