# T5 — GSQ-RCO-Q4_K_S and GSQ-RCO-Q3_K_XXS on Strata 0.2.33 (engine 0.1.83), 2026-12-17

Two ISTA-DASLab K-quant builds (GSQ + RCO) installed via `setup.py` 0.1.83,
throughput measured at 16K / 120K / 233K tokens, then tested with the
six-problem set (off/high/xhigh) and a 4-fact needle at 120K and 233K.

**Summary:** GSQ-RCO-Q4_K_S = all 10,240 experts resident in VRAM (22.8 GB
used), **120K 7,455 / 242.7 tok/s** (mean of 3 runs) and **233K 6,872 /
222.2** — on par with IQ4_XS 0.1.83 (prefill −5–7%, decode +2–5%), with
quality close to Q4_K_XL (upstream KLD 0.021 vs 0.053 IQ4_XS). The upstream
RTX 4090 claim of 406 tok/s did not reproduce on our prose prompt (262–271),
but six-problem reasoning text reached **319–375 tok/s**. Q3_K_XXS reads much
slower (4.1–4.7k) but decodes +13–17% faster and uses only 16.7 GB VRAM; its
quality is lower (off 0/6, high 5/6, xhigh 6/6).

## Installation

`setup.py` 0.1.83 run with:

```
--family qwen4-35b-a3b --model GSQ-RCO-Q4_K_S (then Q3_K_XXS)
--models-dir C:\StrataModels\models --data-dir C:\StrataModels
--context 262144 --kv int8 --mtp on --effort off --vision yes
--vram-reserve-mib 512 --port 18099 --no-start --yes
```

Obstacle hit: the terminal 0.1.83 bundled Python has no `pip` module
(`No module named pip`) even though all runtime packages are installed.
Solution: write the stamp `terminal\0.1.83\python\.strata-pip.json` (+ `.os` =
`win32`) from `setup.runtime_packages()`, so the pip step is skipped. Setup
wrote the config and `.bat` into the terminal 0.1.83 folder, then copied them
to `D:\Github\qwen3.8\Strata\`; `strata models list` now shows both as
`present`.

| | GSQ-RCO-Q4_K_S | GSQ-RCO-Q3_K_XXS |
|---|---|---|
| shard 1 (ISTA-DASLab rev `fb2076cf`) | 19.49 GiB (20,924,383,520 B) | 13.47 GiB (14,460,526,880 B) |
| shard 2 = Q8_0 token table (Unsloth UD-Q6_K_XL shard 2) | 20.27 GiB (21,760,487,616 B) | shared |
| mmproj-BF16.gguf | 0.84 GiB (copied from the existing snapshot) | shared |
| trunk40 from `qwen4_split_gguf.py` | 19.03 GiB, 1021 tensors, 320 split | 13.01 GiB |
| pack `iq_pack.py --compat-bf16` | dense.bin 1.87 GB, 901 tensors (231 native, 241 compat-bf16), arena 1.74 GiB | own pack |
| MTP (from `blk.40` inside shard 1) | `mtp-rt-blk40`: experts.bin 453 MB + dense.bin 67.7 MB | same |
| VRAM after load + expert cache | ~22,788–22,920 MiB (free ±1.6–1.9 GiB) | **16,682 MiB** (free ±8.2 GiB) |

Note: installing Q3 updated the shared `mtp-rt-blk40` folder to the "Qwen's
new version" from the Q3 shard 1; both the Q4_K_S and Q3_K_XXS configs point
at that folder.

Config (setup defaults, not tuned): `--kv int8 --kv-resident 32768
--max-context 262144 --vram-reserve-mib 512 --expert-cache auto --prefill 4096`,
MTP `qwen4_mtp_mode on`, `qwen4_mtp_spec 3`, `thinking off`, `effort off`,
vision on. For comparison with T3 a Q4_K_S 128K variant was created:
`max-context 131072`, `kv-resident 65536` (`logs/configs/t5-q4ks-128k.json`).

## Throughput (handbook prompt, prose question "Write roughly 350 words…", 368 tokens)

All via `/v1/chat/completions` streaming; prefill = prompt_tokens /
first token, decode = (completion−1)/(total−first). The engine log confirms
the same numbers (e.g. 119,928 tokens read in 15,692 ms = 7,643 tok/s, 368
tokens in 1,487 ms = 247.5 tok/s, drafts accepted 173/277).

### GSQ-RCO-Q4_K_S

| Context | Prompt tokens | Prefill | Decode | Config |
|---|---|---|---|---|
| 16K run 1 | 16,451 | 6,845.9 | 271.5 | 262K cfg (kv-res 32768) |
| 16K run 2 | 16,454 | 4,061.4 | 266.0 | 262K cfg |
| 16K run 3 | 16,453 | 6,335.6 | 262.1 | 128K cfg (kv-res 65536) |
| 16K run 4 | 16,452 | 6,861.1 | 262.2 | 128K cfg |
| 120K run 1 | 119,928 | 7,591.8 | 247.7 | 262K cfg |
| 120K run 2 | 119,928 | 7,385.3 | 237.6 | 262K cfg |
| 120K run 3 | 119,929 | 7,387.3 | 242.7 | 128K cfg |
| 233K run 1 | 233,818 | 6,871.9 | 222.2 | 262K cfg |
| short prompt (569 tok, 127 output) | 569 | 835.5* | 273.3 | 262K cfg |

\* 569-token prompt is too short for a meaningful prefill number.

Means: 16K **6,026** prefill (range 4,061–6,861 — run 2 is a clear negative
outlier) / **265.4** decode; 120K **7,454.8** / **242.7**; 233K 6,871.9 / 222.2.
Engine log: expert cache auto fills **10,240 slots (all experts, 15.78 GiB)**
in VRAM; MTP drafts accepted 166–176 of 272–282 (61–64%). KV streaming
96–98.8% block-read hit VRAM (`kv-resident 32768`; remaining K/V 2.58 GiB in
pinned RAM at 262K).

### GSQ-RCO-Q3_K_XXS

| Context | Prompt tokens | Prefill | Decode |
|---|---|---|---|
| 16K run 1 | 16,452 | 4,661.8 | 291.5 |
| 16K run 2 | 16,451 | 4,441.5 | 289.8 |
| 120K run 1 | 119,927 | 4,690.8 | 279.9 |
| 120K run 2 | 119,930 | 4,338.2 | 267.8 |
| 233K run 1 | 233,818 | 4,094.7 | 248.4 |

Means: 16K **4,551.6** / **290.6**; 120K **4,514.5** / **273.9**; 233K
4,094.7 / 248.4. Drafts accepted 161–174 of 263–277 (~62–66%). VRAM after
load 16,682 MiB → **±8.2 GiB free** after expert cache (unused; could go to
a larger `--kv-resident` or parallel).

### Upstream claim (Strata 0.2.32 notes, RTX 4090, 0.1.81, ctx 128K)

| Upstream claim | Measured here (16K, 368-token prose) | Note |
|---|---|---|
| Q4_K_S 8,094 prefill / 406 decode | 6,336–6,861 / 262–271 (128K cfg 6,336–6,861 / 262) | prefill −15–22%, decode −33–35% |
| Q3_K_XXS 5,883 prefill / 400 decode | 4,442–4,662 / 290–292 | prefill −21–25%, decode −27% |

The 406 decode figure did not appear on our prose prompt under any config
(kv-resident 32768 or 65536, ctx 128K or 262K). On the six-problem text,
however, Q4_K_S reached **368–375 tok/s** and Q3_K_XXS **421–458 tok/s**
— so the upstream "writing" numbers depend heavily on text/draft acceptance
(our prose acceptance was only 61–64%).

## Six-problem (6 arithmetic problems, temp 0.7 / top_p 0.9 / seed 42, 2 runs/arm)

| Model | Arm | Correct | Wall | Completion tok | Reasoning chars | Decode | Wrong answers |
|---|---|---|---|---|---|---|---|
| Q4_K_S | off | 4/6; 2/6 | 4.45 / 1.57 s | 821; 516 | 0 | 323.5; 348.3 | C=126, E=136; then B=5,C=776,E=136,F=55 |
| Q4_K_S | high (budget 20k) | **6/6; 6/6** | 5.50 / 4.92 s | 1,975; 1,782 | 2,912; 2,535 | 375.2; 368.4 | — |
| Q4_K_S | xhigh (budget 20k) | **6/6; 6/6** | 5.29 / 6.54 s | 1,845; 2,054 | 2,887; 3,079 | 365.6; 319.0 | — |
| Q3_K_XXS | off | **0/6; 0/6** | 4.36 / 2.58 s | 1,024; 1,024 (exhausted, no JSON) | 0 | 422.9; 421.4 | no JSON |
| Q3_K_XXS | high (budget 20k) | **5/6; 5/6** | 14.4 / 14.1 s | 6,296; 6,371 | 8,082; 8,179 | 452.1; 454.0 | D=338,350 (should be 385) |
| Q3_K_XXS | xhigh (budget 20k) | **6/6; 6/6** | 45.6 / 16.6 s | 20,064; 7,561 | 26,788; 10,081 | 445.3; 457.9 | — |

- Q4_K_S reproduces the audit baseline pattern: thinking off gets arithmetic
  wrong (C, E), `high` is already 6/6 in ~5 s — same sweet spot, with a
  smaller model than Q4_K_XL.
- Q3_K_XXS is clearly weaker: without thinking it emits no JSON within
  1,024 tokens; `high` consistently misreads problem D (computes the sum of
  squares 1..100 = 338,350); `xhigh` gets 6/6 but one run used the whole
  20,000-token budget (45.6 s).

## Needle retrieval 4 facts (5% / 30% / 62% / 93%, thinking high, budget 4096)

| Model | Prompt | Needles | Prefill | Decode | Completion | Reasoning chars |
|---|---|---|---|---|---|---|
| Q4_K_S | 119,980 tok | **4/4** | 7,360.8 | 343.1 | 105 | 199 |
| Q4_K_S | 233,868 tok | **4/4** | 6,488.1 | 301.9 | 112 | 227 |
| Q3_K_XXS | 119,980 tok | **4/4** | 4,412.3 | 360.0 | 118 | 314 |
| Q3_K_XXS | 233,868 tok | **4/4** | 4,100.2 | 338.5 | 112 | 227 |

Q4_K_S 233K answer: `1: ap-southeast-3 / 2: 47 retry attempts per job /
3: Rahmawati / 4: 0x9F3A-B71C` — 4/4 correct, correct order. Q3_K_XXS is also
4/4 at both lengths (233K answer identical). The needle test does not
distinguish Q4_K_S from Q3_K_XXS here; the quality difference shows up in
arithmetic.

## Comparison with other builds on engine 0.1.83 (T3 data, same-day)

| Build | 120K prefill/decode | 233K prefill/decode | Load VRAM |
|---|---|---|---|
| UD-IQ4_XS (T3, 128K cfg kv-res 65536 / 256K cfg) | **7,882 / 231.8** | **7,364 / 218.7** | 23,336 / 23,501 MiB |
| UD-Q4_K_XL (T3) | 5,345 / 193.0 | 5,294 / 169.8 | 23,646 / 23,600 MiB |
| **GSQ-RCO-Q4_K_S** | 7,455 / **242.7** | 6,872 / **222.2** | **22,788–22,920 MiB** |
| **GSQ-RCO-Q3_K_XXS** | 4,515 / **273.9** | 4,095 / **248.4** | **16,682 MiB** |

- **Q4_K_S vs IQ4_XS:** prefill −5% (120K) / −7% (233K), decode +5% / +2%,
  VRAM ~0.6–0.7 GB lower savings, and upstream quality much closer to BF16
  (KL 0.021 vs 0.053). On this machine Q4_K_S is a viable IQ4_XS alternative:
  slightly slower reading, slightly faster writing, better quality.
- **Q3_K_XXS vs Q4_K_S:** prefill −39–40%, decode +13–17%, VRAM −6.1 GB,
  but lower six-problem quality. A candidate for VRAM headroom / larger
  context / parallel, not a quality replacement.
- **Q3_K_XXS vs IQ4_XS:** prefill far slower (−40%), decode faster (+15–25%),
  VRAM 6.8 GB lower.
- Q4_K_S beats Q4_K_XL on every metric (prefill +25–39%, decode +12–31%,
  same VRAM) — Q4_K_XL is no longer competitive on 0.1.83.

## Conclusions T5

1. **GSQ-RCO-Q4_K_S passes**: 4/4 needle at 120K and 233K; six-problem
   `high`/`xhigh` 6/6; throughput on par with IQ4_XS with higher quality
   (upstream KLD claim) and lower VRAM. Recommendation: main candidate for
   24 GB when quality is prioritized; prefill-dominated work stays on IQ4_XS.
2. **Q3_K_XXS is only for VRAM/headroom**: 16.7 GB, 8.2 GB free after expert
   cache, highest decode (248–292 tok/s) but prefills at 4.1–4.7k and lower
   quality (off 0/6, high 5/6, xhigh 6/6). Needle still 4/4.
3. **Upstream 406 tok/s claim did not reproduce** on prose prompts (262–271),
   but was reached on reasoning text (368–375 Q4_K_S; 421–458 Q3_K_XXS).
   The 16K prefill figures are also lower (6,336–6,861 vs the 8,094 claim).
   This is a cross-engine-version comparison (0.1.81 → 0.1.83) with
   non-identical prompts — recorded as a difference, not a verdict.
4. The 8.2 GB of spare VRAM on Q3_K_XXS is unused: tuning candidates are
   `--kv-resident 262144` (all K/V in VRAM) or `--parallel` — not yet tested.

## Artifacts

- Aggregate: `results\t5-gsq-rco-2026-12-17.json`
- Q4_K_S throughput: `results\t5-*.json`; Q3: `results\t5q3-*.json`
- Reasoning: `results\t5-reasoning-gsq-q4ks.json`, `results\t5q3-reasoning.json`
- Needle: `results\t5-needle-120k.json`, `t5-needle-233k.json`,
  `t5q3-needle-120k.json`, `t5q3-needle-233k.json`
- Install log: `logs\t5-install.log`, `logs\t5-install-q3.log`
- Configs: `D:\Github\qwen3.8\Strata\strata-qwen4-35b-a3b-gsq-rco-q4_k_s.json`,
  `...-gsq-rco-q3_k_xxs.json`, variant `logs\configs\t5-q4ks-128k.json`
- Engine/server log: `terminal\0.1.83\strata-qwen4-35b-a3b-gsq-rco-*.log`,
  `logs\t5-*.log`
- Model/pack: `C:\StrataModels\models\qwen4-35b-a3b\*` (2 shard1 GSQ, shared
  shard2 Q8_0, 2 trunk40, mtp-rt-blk40, mmproj),
  `C:\StrataModels\packs\qwen4-35b-a3b-gsq-rco-*`
- New scripts: `scripts\t5-reasoning.py`, `scripts\t5-needle.py`
