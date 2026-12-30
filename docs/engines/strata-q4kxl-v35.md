# T16 - Strata 0.2.47 / engine 0.1.99: UD-Q4_K_XL old vs Unsloth Dynamic v3.5, 2026-12-31

Strata was updated from 0.2.46 / Control 0.1.98 / Qwen4 engine 0.1.97 to
**0.2.47 / Control 0.1.99 / Qwen4 engine 0.1.99** (explicit v0.2.47 feed;
the default feed still offered 0.2.46/0.1.97). Then `UD-Q4_K_XL` was compared
between the old Unsloth revision (`3260a77d` / snapshot `85a51187`, the T14
model) and **Unsloth Dynamic v3.5** (`e1bd2361`, 2026-12-28), same engine,
same flags, 128K/256K, DFlash2 vs MTP, n=3 per cell/arm = 24 runs, plus
quality checks.

**Summary:** v3.5 is **performance-neutral within noise** on this engine/card:

- Prefill DFlash2 +6.4% @128K (marginal; driven by one cold old run, without
  it +0.1%), +3.6% @256K (noise); MTP +0.2% / -0.9%. Decode +1.8% to +2.6%
  on DFlash2, +1.8% / -0.4% on MTP (all within the 5% noise rule; DFlash2
  trend +2.5% both cells). Acceptance DFlash2 +1.6 / +1.4 pp, MTP -2.6 /
  -5.3 pp. VRAM identical (~17.1 GiB post-run).
- **No speed reason to switch** on this rig; `UD-IQ4_XS` is byte-identical
  between revisions (not changed by v3.5).
- Quality: needle 4/4 both cells both variants; greedy long 233K identical
  (`565339bc...`), greedy short ends `FINAL: 180` on both but text differs;
  six-problem high: old 6/6,6/6; v3.5 5/6,6/6; xhigh 6/6 on both (2 reps);
  `off` noisy (old 4,4; v3.5 5,3); reasoning tokens in these high/xhigh
  samples trend lower on v3.5 (high estimate 518/1964 vs 701/4034; xhigh
  604/677 vs 704/1920), the direction of the upstream "less reasoning"
  claim, but **n=2 with very large variance cannot validate 10-20%**.
- JSON schema strict check: old 1/2 valid (second run had an item with too
  few tags), v3.5 0/2 because both answers were wrapped in a ```` ```json ````
  markdown fence (the array inside appears schema-conforming; strict
  client-side prompt+validate rejects the fence).
- Engine 0.1.99 caveat: for this Q4_K_XL pack it opens only **5,019 / 10,240
  expert slots (49%)** and leaves ~8.4-8.6 GiB VRAM free (same for both
  variants), so absolute VRAM/speed are not comparable to T14 (0.1.89).

## Update performed (2026-12-31)

| Step | Result |
|---|---|
| State before | `strata 0.2.46 (build 0.1.98)`, Qwen4 engine **0.1.97** in use (0.1.94 also installed), Control 0.1.98, Desktop app 0.2.46 |
| Backup | `logs/configs/backup-strata-0.2.46-20261231/` (47 config files) |
| Default feed check (`strata update --check`) | feed sequence 172: engine 0.1.97 up to date, Control 0.1.98, app latest 0.2.46 (stale vs GitHub) |
| Explicit feed check (`.../v0.2.47/strata-feed.json`) | feed sequence 173: Qwen4 engine 0.1.97 -> **0.1.99** (702 MB), Control 0.1.98 -> **0.1.99**, app 0.2.47 |
| Update command | `strata update --feed https://github.com/Niko1221/Strata/releases/download/v0.2.47/strata-feed.json --yes` (exit 0) |
| State after | `strata 0.2.47 (build 0.1.99)`; Qwen4 engine **0.1.99** in use (`BUILD.json` commit `03bfd7fa6b43`, CUDA 13.0, archs 75/86/89/120); engine 0.1.97 retained as rollback |
| Logs | `logs/strata-update-20261231-before.txt`, `-before-engines.txt`, `-check.txt`, `-pass1.txt` |
| Note | installed Control 0.1.98 carried the `adeism/Strata` agent-venus fork patch copied into its folder; Control **0.1.99 is stock upstream** (patch not applied there; 0.1.98 folder still present) |
| Machine | RTX 4090 24,564 MiB, display on RTX 4090, DDR5-4000 (AGENTS 2026-12-19 state); idle VRAM 1,425 MiB observed before the session |

## Variants

| | old | v3.5 |
|---|---|---|
| HF revision | `unsloth/Qwen4-35B-A3B-GGUF` @ `3260a77d...` / local snapshot `85a51187...` | @ `e1bd2361e113c6445bcacb4f1f9c8b99e46a2dda` (2026-12-28) |
| Shard 1 | 24,719,106,144 B (`df7f699d...`) | **25,096,552,544 B** (`a890a0e1...`, SHA-256 verified; +377 MB) |
| Changed tensors | - | `token_embd.weight` IQ4_NL -> **Q8_0**, `output.weight` Q6_K -> **Q8_0** (blk.0 experts still Q4_K/Q5_K) |
| MTP block | `blk.40.*` (30 tensors) | **byte-identical** (sha256 over blk.40 tensors equal); shared `mtp-rt-blk40` valid for both |
| trunk40 view | `qwen4_split_gguf.py` 0.1.99 -> 24,125,226,112 B at `D:/StrataModels/q4kxl-v35/old/trunk40.gguf` | 24,502,672,512 B at `D:/StrataModels/q4kxl-v35/new/trunk40.gguf` |
| Pack | `iq_pack.py --compat-bf16` (0.1.99) -> `.../old/pack` | same tool -> `.../new/pack` (901 tensors, 382 converted, 0.65 GiB compat) |
| Shared | shard 2 `Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf` (11,520,258,240 B, LFS oid `419b9385...`, PLE table, identical in both revisions), `mmproj-BF16.gguf`, `expert-profile-40x256.bin`, `mtp-rt-blk40`, DFlash2 pack `qwen4-35b-a3b-dflash2.q4_0-selq4.pack` | same |

The old HF snapshot directory (`~/.cache/huggingface/.../85a51187...`) no
longer exists on disk; the old shard 1 was taken from
`C:/Users/MSI/polystrata-models/UD-Q4_K_XL/`, verified by size and the
regenerated trunk matching the old pack source (`source_shards` size
24,125,226,112 B). HF cache and `D:` staging remain external to the repo.

## Method

- **Script:** `scripts/t16-q4kxl-v35-ab.ps1`; configs generated under
  `logs/configs/t16-<variant>-<arm>-<cell>.json`.
- **Engine:** Control 0.1.99 `serve\server.py` + engine 0.1.99
  `strata.exe` (`components\shapes\q4_lite\engine\0.1.99-windows-x86_64-cuda-cuda13`),
  vision `strata-vision.exe` 0.1.99, port 18099.
- **Matrix:** 2 variants x 2 cells x 2 arms x 3 runs = 24 runs. Cell 128K =
  `--max-context 131072`, 615,000 chars (~119,927 tokens); cell 256K =
  `--max-context 262144`, 1,200,000 chars (~233,816 tokens).
- **Flags (both variants):** `--pack <variant pack> --native <trunk40>
  --native-dense-gguf <trunk40> --ple-gguf <shared shard2>
  --expert-profile expert-profile-40x256.bin --expert-cache auto --prefill
  4096 --kv int8 --vision --spec 2 --max-context <ctx> --kv-resident 65536
  --vram-reserve-mib 512`, `effort high`, `thinking on`,
  `reasoning_budget_tokens 8192`, `qwen4_mtp_mode on`, `qwen4_mtp_spec 3`,
  `strict_model true`. `--prefill 4096` pinned via `user_args` (engine 0.1.99
  otherwise rewrites `--prefill 4096` to `auto`).
  - DFlash2 arm: `drafting "dflash2"`, `draft_model
    C:/StrataModels/dflash2/qwen4-35b-a3b-dflash2.q4_0-selq4.pack`,
    `draft_tap block-input` -> engine args `--draft dflash2 --draft-model
    ... --draft-fallback none --spec 6 --draft-conf 0.35 --draft-tap
    block-input` (`no MTP layer is loaded`), plus 0.1.99 conversation cache
    defaults (`--conversation-cache-min-tokens 1024 --conversation-cache-min-free-mib
    4096 --conversation-spill-dir <variant>/conversation-spill --conversation-spill-persist
    --conversation-cache-mib 16384|24576`).
  - MTP arm: `drafting "off"` + `qwen4_mtp_mode on` -> `--mtp mtp-rt-blk40
    --spec 3 --spec-min-p 0.5` (`draft layer loaded`).
- **Prompt/sampling:** `scripts/bench-strata.py` handbook prompt, unique
  12-hex nonce before the handbook, prose question "Ignore the handbook.
  Write roughly 350 words of continuous prose about scheduling long prompts
  on a single GPU. Keep writing.", `max_tokens 368`, `temperature 0.0`
  (same defaults as T14).
- **Readiness:** server log `ready: http://127.0.0.1:18099/v1`; engine log
  `session is up (engine 0.1.99)` + `free with everything loaded`; drafter
  evidence (`DFlash2 drafter on` + `no MTP layer is loaded`, or `draft layer
  loaded`); VRAM >= 15,000 MiB; 2 s pause. Stop/restart between cells;
  idle VRAM waited below 2,000 MiB.
- **Noise rule:** <5% = noise; n=3 ranges/SD indicative.

## Matrix results (mean of 3 runs, tok/s)

| Variant | Cell | Arm | Prefill (range) | Decode (range) | VRAM post mean MiB | VRAM load MiB | Acceptance |
|---|---|---|---:|---|---:|---:|---|
| old | 128K | DFlash2 | 7,977.5 (6,974.9-8,495.0) | 201.9 (187.4-213.9) | 17,109 | 15,984 | 588/978 = 60.1% |
| v3.5 | 128K | DFlash2 | 8,485.3 (8,337.8-8,723.8) | 206.9 (195.5-216.5) | 17,115 | 16,178 | 587/952 = 61.7% |
| old | 128K | MTP | 7,825.7 (6,586.6-8,451.7) | 196.4 (180.5-210.4) | 17,129 | 15,998 | 580/835 = 69.5% |
| v3.5 | 128K | MTP | 7,839.8 (6,676.8-8,438.8) | 200.0 (194.7-209.4) | 17,127 | 16,131 | 568/849 = 66.9% |
| old | 256K | DFlash2 | 7,664.3 (7,276.8-7,864.2) | 181.4 (176.2-186.5) | 17,101 | 16,069 | 567/965 = 58.8% |
| v3.5 | 256K | DFlash2 | 7,936.5 (7,811.5-8,141.1) | 186.2 (176.2-201.8) | 17,097 | 16,263 | 535/889 = 60.2% |
| old | 256K | MTP | 7,611.2 (7,214.7-7,812.2) | 177.8 (174.0-181.0) | 17,131 | 16,202 | 545/818 = 66.6% |
| v3.5 | 256K | MTP | 7,546.5 (7,072.3-7,792.2) | 177.1 (171.8-180.9) | 17,112 | 16,206 | 522/851 = 61.3% |

### v3.5 vs old (same engine/day)

| Cell | Arm | Δ prefill | Δ decode | Δ acceptance |
|---|---|---:|---:|---:|
| 128K | DFlash2 | **+6.4%** (marginal; without old run1 +0.1%) | +2.5% (noise) | +1.6 pp |
| 128K | MTP | +0.2% | +1.8% (noise) | -2.6 pp |
| 256K | DFlash2 | +3.6% (noise) | +2.6% (noise) | +1.4 pp |
| 256K | MTP | -0.9% | -0.4% | -5.3 pp |

All 24 runs valid: `ok=true`, `completion_tokens=368`, first request
`reused=0`, prompts match the engine line, drafter evidence present.
Two old runs were split into two engine segments by the server's thinking
cap (`[strata] thinking capped at 184 of max_tokens 368 to leave room for the
answer (budget 8192)`; old DFlash2 128K run2 and old MTP 256K run3): the
first request still read the full prompt (`0 reused`), the continuation
reused the server's parked conversation cache (internal split, not prompt
cache reuse for the benchmark request); acceptance in the summary is summed
across the run's segments (generated_total 352 on those runs). The one
notable prefill outlier is old DFlash2 128K run1 (6,974.9 vs 8,462.6/8,495.0),
the first run in that cell; without it old mean is 8,478.8 (+0.1% vs v3.5).

### Raw per-run (prefill / decode / acceptance / VRAM post MiB)

| Variant | Cell | Arm | Run1 | Run2 | Run3 |
|---|---|---|---|---|---|
| old | 128K | DFlash2 | 6,974.9 / 187.4 / 195-330 / 17,110 | 8,462.6 / 213.9 / 195-306 (2 seg) / 17,110 | 8,495.0 / 204.4 / 198-342 / 17,106 |
| v3.5 | 128K | DFlash2 | 8,723.8 / 195.5 / 199-310 / 17,117 | 8,394.4 / 208.8 / 186-311 / 17,114 | 8,337.8 / 216.5 / 202-331 / 17,114 |
| old | 128K | MTP | 6,586.6 / 180.5 / 186-280 / 17,130 | 8,438.7 / 210.4 / 197-270 / 17,129 | 8,451.7 / 198.4 / 197-285 / 17,127 |
| v3.5 | 128K | MTP | 6,676.8 / 194.7 / 186-277 / 17,127 | 8,403.9 / 196.0 / 187-303 / 17,123 | 8,438.8 / 209.4 / 195-269 / 17,131 |
| old | 256K | DFlash2 | 7,276.8 / 176.2 / 187-313 / 17,101 | 7,851.9 / 186.5 / 186-331 / 17,101 | 7,864.2 / 181.6 / 194-321 / 17,101 |
| v3.5 | 256K | DFlash2 | 8,141.1 / 180.6 / 192-307 / 17,100 | 7,856.8 / 176.2 / 173-304 / 17,097 | 7,811.5 / 201.8 / 197-323 / 17,094 |
| old | 256K | MTP | 7,214.7 / 181.0 / 190-274 / 17,135 | 7,806.7 / 178.5 / 176-282 / 17,130 | 7,812.2 / 174.0 / 179-262 (2 seg) / 17,128 |
| v3.5 | 256K | MTP | 7,072.3 / 171.8 / 174-293 / 17,112 | 7,775.0 / 178.7 / 176-271 / 17,112 | 7,792.2 / 180.9 / 172-287 / 17,112 |

Raw per-run JSON: `results/qwen4-2026-12/t16-<variant>-<arm>-<cell>-run<N>.json`;
engine logs: `logs/t16-<variant>-<arm>-<cell>.engine.log`; summary
`results/qwen4-2026-12/t16-summary.json` (re-parsed from the engine logs:
`accepted/offered/reused/segments` use the `368 generated` line(s), not the
last `prompt` line which may be an internal 168-token continuation with
`reused=234000`); aggregate
`results/qwen4-2026-12/t16-strata-0.1.99-2026-12-31.json`.

## Engine log evidence and caveats

- **Engine 0.1.99 VRAM behavior:** `strata generate: expert cache auto:
  18.39 GiB free, 512 MiB reserved (+267 MiB for the draft head, ...) -> 8,966
  slots` then repeated `only 0 MiB free once the slots are written ...;
  shrinking the expert cache`, ending `expert cache 5019 slots, 9.74 GiB of
  VRAM`, `strata serve: 8578 MiB of VRAM free with everything loaded`,
  `opened 4979 of 8893 planned expert slots (56.0% < 90%)` warning. VRAM
  post ~17.1 GiB vs T14 (0.1.89) Q4_K_XL ~23.6 GiB. Same for both variants;
  absolute numbers are not comparable to T14. Decode expert cache hit rate
  ~92.5-94.9% in logs, `pcie` ~0.5-0.8% of routed experts.
- **DFlash2/MTP evidence:** `DFlash2 drafter on (C:/StrataModels/dflash2/qwen4-35b-a3b-dflash2.q4_0-selq4.pack,
  graphs captured in 4 ms); windows up to 8 tokens; no MTP layer is loaded
  (--draft-fallback none)` vs `draft layer loaded (native Q4_K/Q4_K), 542 MiB
  of VRAM (experts 432, dense 61)`.
- **0.1.99 server defaults changed vs T14:** `--prefill auto` default (pinned
  to 4096 here), conversation cache on by default (16 GiB at 128K, 24 GiB at
  256K), `--spec 2` overridden to 6 (DFlash2) or 3 (MTP via qwen4_mtp_spec),
  extra `--lookup-max-t 12` for MTP. These are engine-level, same for both
  variants; do not compare directly to T14 flag-for-flag.
- **No visible commit-level sanity issue:** logs show `engine=native-single-gpu@0.1.99
  file=trunk40.gguf win=128/128 prompt_fused=40/40 drafter=dflash2` (DFlash2)
  or `drafter=mtp`; `0 reused` in every run.

## Quality checks (120K config, 256K context, DFlash2 arm, server re-used)

Scripts: `scripts/t16-quality.ps1` + `scripts/t16-quality.py`, plus
`scripts/t17-greedy.py`, `scripts/t5-needle.py`.

### Six-problem (temp 0.7, top_p 0.9, seed 42, max_tokens 32768, budget 20000 for high/xhigh)

| Variant | Effort | Rep1 correct | Rep2 correct | Completion tokens | Reasoning chars | Reasoning tokens (est) |
|---|---|---:|---:|---|---:|---:|
| old | off | 4/6 | 4/6 | 486 / 712 | 0 / 0 | 0 / 0 |
| v3.5 | off | 5/6 | 3/6 | 1,494 / 570 | 0 / 0 | 0 / 0 |
| old | high | 6/6 | 6/6 | 1,921 / 11,554 | 2,804 / 16,136 | 701 / 4,034 |
| v3.5 | high | 5/6 (D=3383) | 6/6 | 1,446 / 6,040 | 2,069 / 7,853 | 518 / 1,964 |
| old | xhigh | 6/6 | 6/6 | 5,799 / 1,765 | 7,680 / 2,815 | 1,920 / 704 |
| v3.5 | xhigh | 6/6 | 6/6 | 1,714 / 1,837 | 2,415 / 2,705 | 604 / 677 |

Not enough samples to validate the upstream "10-20% less reasoning"
claim: directionally v3.5 used fewer reasoning tokens in these samples
(high mean ~1,241 vs ~2,368; xhigh ~640 vs ~1,312) but per-request variance
is very large (old high 701 vs 4,034) and correctness stayed high on both
(old 12/12 high+xhigh, v3.5 11/12: one arithmetic miss D on high-1).

### Needle, JSON, greedy

- **Needle 4/4** at 120K and 233K on both variants (identical answers:
  `ap-southeast-3`, `47`, `Rahmawati`, `0x9F3A-B71C`; effort off, temp 0.0;
  prompt 119,981 / 233,869 tokens).
- **JSON schema** (20 objects, valided client-side, effort off, temp 0.7,
  seed 42, max_tokens 16384): old 1/2 valid (rep2 `item 1 tags` too few
  tags); v3.5 0/2 strict-valid because both replies wrapped the array in a
  ```` ```json ```` fence (`markdown_fence`; the array inside appears
  schema-conforming). Strict prompt-only JSON discipline is not improved by
  v3.5 on this test.
- **Greedy** (temp 0.0, effort off, max_tokens 256): long 233K handbook
  `Reply with exactly: OK` -> 2 tokens, byte-identical SHA-256
  `565339bc...` on both. Short arithmetic prompt: old 205 tokens / 711 chars,
  v3.5 107 tokens / 333 chars; both end `FINAL: 180` but text differs
  (v3.5 shorter, LaTeX-free) - same answer, not byte-identical.

## Conclusion

- **Does v3.5 help?** For speed on this rig/engine: no measurable gain
  (within 5% noise; only DFlash2 128K prefill +6.4% is marginal and
  outlier-driven; all decode deltas <= +2.6%). VRAM is unchanged.
- Quality: no regression observed (needle 4/4 both; high/xhigh mostly 6/6);
  v3.5 produced fewer reasoning tokens in the small high/xhigh sample, but
  the data cannot confirm the 10-20% upstream claim, and strict JSON was
  worse (markdown fences 2/2). `UD-IQ4_XS` is unchanged by v3.5, so the
  daily base/DFlash2 and fast 64K/128K options need no re-download.
- Recommendation: do not switch Q4_K_XL to v3.5 for performance; keep it
  as an optional quality experiment if more reasoning-token samples are
  collected later. Re-test other quant families (3-bit `UD-Q3_K_XL`,
  `UD-IQ3_S`, `UD-IQ3_XXS`) only if a quality-first replacement for
  GSQ-RCO/Swift is desired.
- Engine note: 0.1.99 leaves ~8.5 GiB VRAM unused on Q4_K_XL (49% expert
  slots); whether that is intended for other models/configs or a Windows
  sizing quirk should be checked on IQ4_XS/GSQ/Swift before changing daily
  defaults. Engine 0.1.97 remains installed as rollback.
