# T4 - Strata 0.2.33 (engine 0.1.83): DFlash2 vs MTP, UD-IQ4_XS, 2026-12-19

DFlash2 (`"drafting": "dflash2"`, spec 6, conf 0.35) compared directly with
the MTP sidecar (`"drafting": "off"`, MTP `spec 3`) on Strata engine 0.1.83
with IQ4_XS at 128K and 256K context. Prompt, base config, machine, and bench
method are the same for both arms; only the drafter arm and `--max-context`
changed.

**Summary:** on Strata 0.1.83 DFlash2 **wins decode** and **uses less VRAM**,
unlike the T2 result in llama.cpp (where DFlash2 lost) and the old Basalt
result.

- **128K: decode 263.0 vs 218.6 tok/s (+20.3%)**, prefill 8,219 vs 7,861
  (+4.6%, within noise). All 6 DFlash2 runs (253.4–274.4) sit above all 6 MTP
  runs (156.7–248.1); median 263.9 vs 228.3.
- **256K: decode 238.4 vs 222.1 tok/s (+7.3%)** when all 6 runs are counted.
  On the **full-368-token subset** (pass 2 only): 232.0 vs 221.1 (+4.9%, at
  the 5% noise threshold). So at 256K DFlash2 is at least on par, tending
  slightly faster; a big-win claim is not supported by the full subset.
- **Prefill unchanged** (deltas +4.6% / −0.1% / +3.8%, all noise).
- **VRAM ~0.2–0.5 GiB lower**: 23,381 vs 23,922 MiB (128K) and 23,564 vs
  23,892 MiB (256K), mean of post-generate observations.
- **Greedy identity identical** for the short prompt and the 615K-char
  handbook (byte-for-byte identical answer, 0 reasoning chars).
- DFlash2 acceptance is actually lower (59.1% / 54.9% vs 64.0% / 65.2%), but
  its draft window is up to 8 tokens vs MTP's 3 tokens; the log confirms no
  fallback to MTP on the DFlash2 arm.

## Method

- Engine: Strata terminal 0.2.33, `q4_lite` engine **0.1.83**
  (`...\components\shapes\q4_lite\engine\0.1.83-windows-x86_64-cuda-cuda13\strata.exe`)
  via `serve\server.py` port 18099.
- Base config: `D:\Github\qwen3.8\Strata\strata-qwen4-35b-a3b-ud-iq4_xs.json`
  (`--kv int8`, `--kv-resident 65536`, `--prefill 4096`, `--expert-cache auto`,
  `--vram-reserve-mib 512`, vision on, effort off, thinking on).
- Cell configs (`logs/configs/t4-iq4xs-<arm>-<cell>.json`) only change
  `--max-context` and the `drafting` field:
  - DFlash2: `drafting: "dflash2"` -> engine receives `--draft dflash2
    --draft-model C:\StrataModels\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack
    --draft-fallback none --mtp-draft-vocab ...\draft_vocab_latin.bin --spec 6
    --draft-conf 0.35 --draft-tap block-input` (no `--mtp`).
  - MTP: `drafting: "off"` + `qwen4_mtp_mode: "on"`, `qwen4_mtp_spec: 3`,
    sidecar `...\UD-IQ4_XS\mtp-rt` (Q8_0/Q8_0).
- Cells: **128K** = `--max-context 131072`, 615,000-char prompt (~119.9K tokens);
  **256K** = `--max-context 262144`, 1,200,000-char prompt (~233.8K tokens).
- Prompt: builder `scripts/real-test.py` via `scripts/bench-strata.py`, unique
  12-hex nonce at the start of the handbook on every run, prose question
  "Write roughly 350 words of continuous prose about scheduling long prompts
  on a single GPU. Keep writing."; `max_tokens=368`.
- Two passes (`t4`, `t4r2`), 3 runs per cell/arm each = **6 runs per cell/arm
  (24 runs total)**. Server + engine stopped and VRAM checked idle (<2,000
  MiB) between arms.
- VRAM recorded with `nvidia-smi --query-gpu=memory.used` after load and after
  each generate; the report numbers are post-generate observations (not a
  time-series average).
- Noise rule: differences below 5% are treated as noise.

## Results

### Summary (mean of all valid runs, tok/s)

| Cell | Arm | n | Prefill mean (range) | Decode mean (range) | VRAM post-run mean (range) MiB | VRAM load MiB | Acceptance |
|---|---|---:|---|---|---|---:|---|
| 128K | DFlash2 | 6 | **8,219.4** (8,110.5–8,345.4) | **263.0** (253.4–274.4) | **23,381** (23,320–23,450) | 23,225–23,359 | 1,069/1,810 = 59.1% |
| 128K | MTP | 6 | 7,860.5 (7,441.2–8,220.9) | 218.6 (156.7–248.1) | 23,922 (23,868–23,981) | 23,880–23,968 | 1,042/1,627 = 64.0% |
| 256K | DFlash2 | 6 | 7,234.4 (6,698.1–7,659.8) | **238.4** (226.4–248.4) | **23,564** (23,297–23,727) | 23,617–23,720 | 672/1,225 = 54.9% |
| 256K | MTP | 6 | 7,240.6 (6,940.2–7,604.3) | 222.1 (206.8–236.5) | 23,892 (23,809–23,960) | 23,833–23,968 | 964/1,478 = 65.2% |

### DFlash2 vs MTP impact

| Cell | Subset | Δ prefill | Δ decode | Δ VRAM mean | Δ acceptance |
|---|---|---|---:|---:|---:|
| 128K | all 6 runs (all 368 tok) | +4.6% (noise) | **+20.3%** | **−541 MiB** | −4.9 pp |
| 256K | all 6 runs (including early stops) | −0.1% | **+7.3%** | **−328 MiB** | −10.3 pp |
| 256K | full 368 tokens only (n=3 DFlash2, n=5 MTP) | +3.8% (noise) | **+4.9%** (noise threshold) | −188 MiB | −10.4 pp |

Full-368-token subset at 256K: DFlash2 prefill 7,517.0 (SD 124.1), decode
232.0 (SD 9.6), VRAM 23,720 MiB, acceptance 506/930 = 54.4%; MTP prefill
7,243.4 (SD 279.9), decode 221.1 (SD 11.9), VRAM 23,908 MiB, acceptance
884/1,364 = 64.8%. Because +4.9% is still below the 5% threshold, this is read
as "on par with a tendency for DFlash2 to be faster", not a statistical win.

### Early stops (refusals) in 256K pass 1

Three DFlash2 256K pass 1 runs stopped on their own at 111/130/81 tokens and
one MTP run at 157 tokens (`finish_reason=stop`); their answers refuse the
"ignore the handbook" instruction (treated as prompt injection). Pass 2 of
both arms produced the full 368 tokens for every run, and all 128K runs also
produced 368 tokens. Decode is still computed from the tokens generated.
Because the required method uses 368 output tokens, the full-368 subset table
above is the primary reference for 256K; the all-run numbers are included for
transparency.

### Raw per-run data

| Pass | Cell | Arm | Run | Prompt tok | Out tok | Prefill | Decode | VRAM MiB | Acceptance |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | 128K | DFlash2 | 1 | 119,929 | 368 | 8,328.2 | 268.5 | 23,359 | 179/290 = 61.7% |
| 1 | 128K | DFlash2 | 2 | 119,926 | 368 | 8,189.8 | 269.1 | 23,356 | 179/288 = 62.2% |
| 1 | 128K | DFlash2 | 3 | 119,926 | 368 | 8,112.2 | 259.3 | 23,355 | 175/290 = 60.3% |
| 2 | 128K | DFlash2 | 1 | 119,929 | 368 | 8,345.4 | 253.4 | 23,320 | 171/318 = 53.8% |
| 2 | 128K | DFlash2 | 2 | 119,928 | 368 | 8,230.2 | 274.4 | 23,450 | 190/306 = 62.1% |
| 2 | 128K | DFlash2 | 3 | 119,927 | 368 | 8,110.5 | 253.4 | 23,447 | 175/318 = 55.0% |
| 1 | 128K | MTP | 1 | 119,930 | 368 | 7,804.2 | 221.6 | 23,881 | 186/281 = 66.2% |
| 1 | 128K | MTP | 2 | 119,926 | 368 | 7,505.2 | 214.7 | 23,870 | 163/260 = 62.7% |
| 1 | 128K | MTP | 3 | 119,930 | 368 | 7,441.2 | 156.7 | 23,868 | 170/283 = 60.1% |
| 2 | 128K | MTP | 1 | 119,926 | 368 | 8,220.9 | 235.0 | 23,968 | 172/271 = 63.5% |
| 2 | 128K | MTP | 2 | 119,930 | 368 | 8,169.7 | 248.1 | 23,967 | 179/252 = 71.0% |
| 2 | 128K | MTP | 3 | 119,929 | 368 | 8,022.0 | 235.4 | 23,981 | 172/280 = 61.4% |
| 1 | 256K | DFlash2 | 1 | 233,818 | 111 | 6,698.1 | 248.4 | 23,624 | 58/105 = 55.2% |
| 1 | 256K | DFlash2 | 2 | 233,818 | 130 | 7,037.0 | 244.3 | 23,297 | 67/117 = 57.3% |
| 1 | 256K | DFlash2 | 3 | 233,818 | 81 | 7,120.7 | 241.7 | 23,302 | 41/73 = 56.2% |
| 2 | 256K | DFlash2 | 1 | 233,814 | 368 | 7,659.8 | 243.0 | 23,727 | 179/310 = 57.7% |
| 2 | 256K | DFlash2 | 2 | 233,816 | 368 | 7,455.3 | 226.4 | 23,723 | 161/297 = 54.2% |
| 2 | 256K | DFlash2 | 3 | 233,817 | 368 | 7,435.8 | 226.5 | 23,710 | 166/323 = 51.4% |
| 1 | 256K | MTP | 1 | 233,817 | 157 | 7,227.0 | 227.0 | 23,809 | 80/114 = 70.2% |
| 1 | 256K | MTP | 2 | 233,817 | 368 | 6,940.2 | 236.5 | 23,822 | 200/293 = 68.3% |
| 1 | 256K | MTP | 3 | 233,816 | 368 | 6,980.9 | 214.3 | 23,859 | 172/267 = 64.4% |
| 2 | 256K | MTP | 1 | 233,817 | 368 | 7,604.3 | 206.8 | 23,948 | 157/262 = 59.9% |
| 2 | 256K | MTP | 2 | 233,818 | 368 | 7,371.0 | 229.4 | 23,953 | 188/271 = 69.4% |
| 2 | 256K | MTP | 3 | 233,816 | 368 | 7,320.5 | 218.4 | 23,960 | 167/271 = 61.6% |

## Engine log evidence (not assumptions)

DFlash2 arm — server log:

```
[strata] drafting: DFlash2 alone (--draft dflash2, --draft-conf 0.35)
[strata] drafting: draft vocabulary: draft_vocab_latin.bin (by this computer's language: id)
```

Engine log (`logs/t4-iq4xs-dflash2-128k.engine.log`,
`logs/t4r2-iq4xs-dflash2-256k.engine.log`, etc.):

```
strata dflash2: 62102-token draft head (99.5 MiB), drafter 327 MiB of VRAM (Q4_0 weights)
strata dflash2: selector codebooks: Q4_0 rows (about 174 MiB less than bf16)
strata serve: DFlash2 drafter on (C:\StrataModels\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack,
  graphs captured in 4-10 ms); windows up to 8 tokens; no MTP layer is loaded (--draft-fallback none)
strata serve: prompt 119929 tokens = 0 reused + 119929 read in 14315 ms (8378.1 tok/s),
  368 generated in 1374 ms (267.9 tok/s), drafts accepted 179 of 290, 6 checkpoints
```

The engine-started line for the DFlash2 arm includes `--draft dflash2 ...
--spec 6 --draft-conf 0.35 --draft-tap block-input` and no `--mtp`; the log
explicitly states `no MTP layer is loaded (--draft-fallback none)`, so the T4
numbers are not an MTP fallback (the 0.2.32 bug).

MTP arm — engine log:

```
strata mtp: draft layer loaded (native Q8_0/Q8_0), 926 MiB of VRAM (experts 816, dense 65),
  files read in 0.46 s (1924 MiB/s)
strata serve: --lookup-max-t 12: MTP windows up to 3 tokens, window sizes 1,2,3,4,5,12
strata serve: prompt 119930 tokens = 0 reused + 119930 read in 15284 ms (7846.9 tok/s),
  368 generated in 1662 ms (221.4 tok/s), drafts accepted 186 of 281, 6 checkpoints
```

The 256K log also confirms the same arms: `strata serve: prompt 233818 tokens
... drafts accepted 41 of 73` (DFlash2) and `strata serve: prompt 233817 tokens
... drafts accepted 200 of 293` (MTP). KV streaming blocks are identical
between arms (~97% block read hit VRAM, ~1.3–2.6 GiB K/V in pinned RAM), so
the difference is not from KV.

## Greedy identity check

`scripts/t4-greedy.ps1` + `scripts/t4-greedy.py`, temperature 0.0, same 128K
cell config for both arms, 256 max tokens:

| Case | Prompt tok | Out tok | DFlash2 | MTP | Identical? |
|---|---:|---:|---|---|---|
| short (arithmetic 17*23 + 19*7) | 55 | 41 | `524` (47 chars) | `524` (47 chars) | **yes**, answer + reasoning |
| long (615K-char handbook, 4 needle questions) | 119,981 | 36 | 4 answer lines (51 chars) | 4 answer lines (51 chars) | **yes**, answer + reasoning |

The long answer is exactly the same on both arms: `1: ap-southeast-3`,
`2: 47`, `3: Rahmawati`, `4: 0x9F3A-B71C` (4/4 correct). Reasoning chars = 0
on both arms.

## Conclusions T4

1. **DFlash2 on Strata 0.1.83 is the decode winner at 128K**: +20.3% mean
   (263.0 vs 218.6 tok/s), with non-overlapping ranges. Prefill +4.6% is still
   noise; VRAM is ~0.53 GiB lower.
2. **256K: DFlash2 is on par to slightly faster** (+7.3% all runs; +4.9% full
   368-token subset, below the noise threshold), with ~0.2–0.3 GiB lower VRAM.
   Do not claim a big win at 256K.
3. **Output quality unchanged** in the greedy test (byte-for-byte identical,
   including 4/4 needles). Lower acceptance does not mean slower: DFlash2 uses
   windows up to 8 tokens vs MTP's 3.
4. **Different from T2 (llama.cpp) and old Basalt**: DFlash2's advantage
   depends on the engine implementation; on Strata 0.1.83 with IQ4_XS + KV
   int8 it is a reasonable default for B300/4090 24 GB, especially at 128K,
   with more VRAM headroom. At 256K, keep an eye on acceptance/early stops.
5. **Evidence limits**: one machine (RTX 4090 24 GB), IQ4_XS only, temperature
   0.7, 2 passes × 3 runs per cell; not yet tested with Q4_K_XL/GSQ or vision.

## Artifacts

- Aggregate JSON: `results\t4-strata-dflash2-2026-12-19.json`
- Pass summaries: `results\t4-summary.json`, `results\t4r2-summary.json`
- Per-run: `results\t4-iq4xs-*.json`, `results\t4r2-iq4xs-*.json`,
  `results\t4smoke-*.json`
- Greedy: `results\t4greedy-compare.json`, `results\t4greedy-*-short.json`,
  `results\t4greedy-*-long.json`
- Cell configs: `logs\configs\t4-iq4xs-dflash2-128k.json`,
  `...-256k.json`, `...delta mtp...`, `logs\configs\t4greedy-*.json`
- Server/engine logs: `logs\t4-iq4xs-*-server.log`, `logs\t4r2-iq4xs-*-*.log`,
  `logs\t4-*.engine.log`, `logs\t4r2-*.engine.log`, `logs\t4-run.log`,
  `logs\t4r2-run.log`
- Scripts: `scripts\t4-dflash2.ps1`, `scripts\t4-greedy.ps1`,
  `scripts\t4-greedy.py`
- DFlash2 pack: `C:\StrataModels\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack`
- VRAM idle after all servers/engines stopped: 1,679 MiB (nvidia-smi).
