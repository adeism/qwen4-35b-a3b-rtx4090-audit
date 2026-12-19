# T3 — Strata 0.2.27/q4-lite 0.1.74 → 0.2.33/main engine 0.1.83, re-baseline 2026-12-17

Strata was updated on this machine and the 128K/256K matrix re-measured with
the same method as `retest-strata.ps1` (handbook prompt, 368 output tokens,
one request per cell). Result: **IQ4_XS prefill up 11–15%, decode down 4–16%;
Q4_K_XL prefill down 19–25%; VRAM up ~0.7–1.4 GB.**

## Update performed

| Step | Result |
|---|---|
| Terminal 0.2.27 → 0.2.33 (official installer from the `v0.2.33` feed, checksum + signature ok) | `strata 0.2.33 (build 0.1.83)`; the old terminal remains at `terminal\0.1.74.2` |
| `strata update --yes` | Qwen4 engine **0.1.74 → 0.1.83** (533 MB, CUDA 13) + Control 0.1.83; engine 0.1.74 is still installed (`strata components use 0.1.74` can revert) |
| Backup 0.2.27 configs | `logs/configs/backup-strata-0.2.27/` (all `strata-qwen4-*.json*`) |

### Environment drift found before benchmarking (not caused by the update)

`C:\StrataModels` **was already gone** from disk before T3 started, even though
both configs pointed at `--pack C:\StrataModels\packs\qwen4-35b-a3b-ud-*` and
its tokenizer. `strata models inspect` reported `missing_or_invalid` (4
components missing) even before the update. Data for the old q4-lite pack did
not remain; `D:\StrataModels` only contains Qwen3.8 models. The fix:

1. **Tokenizer** re-fetched from `Qwen/Qwen4-35B-A3B` folder
   `tokenizer-compat/` + `generation_config.json` at the root; all four files
   **matched exactly the SHA-256 pinned by 0.1.83** (`TOKENIZER_FILES`), then
   extracted with `strata_tokenizer.extract_hf(..., pre='qwen35')`
   → `vocab_size 248,077` → `C:\StrataModels\packs\qwen4-35b-a3b-ud-*\tokenizer\`.
2. **Packs** regenerated with `iq_pack.py --compat-bf16` (0.1.83) from the
   trunk view already in the HF snapshot (`trunk40-UD-IQ4_XS.gguf`,
   `trunk40.gguf`) to `C:\StrataModels\packs\qwen4-35b-a3b-ud-iq4_xs` and
   `...\ud-q4_k_xl`:
   `dense.bin 809,652,736 B`, `index.txt 901 tensors (252 native, 302 compat-bf16)`,
   arena 0.75 GiB; expert-profile, mtp-rt, mmproj-BF16 remain the old ones.
3. Both base configs in `D:\Github\qwen3.8\Strata\` were minimally updated:
   `cwd` → `terminal\0.1.83`, `vision.exe` → `0.1.83`, other arguments
   **unchanged** (`--kv-resident 65536`, `--vram-reserve-mib 512`,
   `--prefill 4096`, `qwen4_mtp_spec 3`, vision on; effort IQ4_XS `off`,
   Q4_K_XL `high`). `strata models inspect` for both: **present, 0 issues**.

Scripts changed for T3: `scripts/retest-strata.ps1` (server/engine to 0.1.83,
cell `cwd`, output files tagged `results\<Tag>-<cell>.json` so they do not
overwrite the baseline; now passes `--engine-label`), `scripts/bench-strata.py`
(`--engine-label`, old default preserved).

## Engine evidence used

Server log per cell (e.g. `logs\s128-iq4-int8-mtpon-server.log`) and engine
log `D:\Github\qwen3.8\Strata\strata-qwen4-*.log`:

```
engine started: ...\components\shapes\q4_lite\engine\0.1.83-windows-x86_64-cuda-cuda13\strata.exe ...
strata serve: prompt 233813 tokens = 0 reused + 233813 read in 43532 ms (5371.0 tok/s),
              368 generated in 2140 ms (171.9 tok/s), drafts accepted 187 of 278, 6 checkpoints
strata serve: decode expert cache hit rate: 95.9% (140865 hits / 146880 lookups)
strata serve: KV streaming: 96.13% of 2372320 block reads hit VRAM, 370.2 MiB read from RAM
strata generate: KV streaming: 65536 of 262144 cells per QSA layer in VRAM, the K/V in 2.58 GiB of pinned RAM
```

MTP is active (`drafts accepted` 69–72% on IQ4 int8 on), vision loads
`strata-vision.exe` 0.1.83 (one early warning pointed the reader in the config
at 0.1.74 — fixed in the base config). `kv-resident 65536` means only the
first 65,536 cells per QSA layer are in VRAM; the rest of K/V is in RAM
(pinned, 2.58 GiB at 256K).

## Results (mean of runs, tok/s; VRAM = peak `nvidia-smi` after generate)

Baseline = last repo numbers for the same cell (IQ4 128K int8 uses the
2026-12-09 retest; other cells use the 2026-12-07 table, Strata q4-lite
0.1.74). `t3new` = pass 1, `t3r2` = pass 2; two 256K cells were repeated 3×
(`t3r3`, `t3r3b`).

| Cell | Baseline 0.1.74 (p/d) | 0.1.83 mean (p/d) | Δ prefill | Δ decode | New VRAM |
|---|---|---|---|---|---|
| s128-iq4-int8-mtpoff | 7,032.5 / 188.4 | **8,049.4** / 167.1 | **+14.5%** | −11.3% | 22,429 |
| s128-iq4-int8-mtpon | 7,029.3 / 262.2 | **7,882.2** / 231.8 | **+12.1%** | −11.6% | 23,336 |
| s128-iq4-fp16-mtpon | 5,551.5 / 243.9 | 5,364.4 / 203.9 | −3.4% | −16.4% | 23,620 |
| s128-q4kxl-int8-mtpon | 7,117.4 / 216.4 | **5,345.1** / 193.0 | **−24.9%** | −10.8% | 23,646 |
| s256-iq4-int8-mtpoff | 6,564.5 / 176.5 | **7,439.2** / 157.1 | **+13.3%** | −11.0% | 22,537 |
| s256-iq4-int8-mtpon | 6,561.7 / 227.0 | **7,363.6** / 218.7 | **+12.2%** | −3.7% | 23,501 |
| s256-iq4-q4_0-mtpon | 6,368.1 / 231.7 | **7,075.1** / 217.6 | **+11.1%** | −6.1% | 23,198 |
| s256-q4kxl-int8-mtpon | 6,511.5 / 186.8 | **5,294.2** / 169.8 | **−18.7%** | −9.1% | 23,600 |

Raw per-run numbers (prefill / decode / completion tokens):

| Cell | Pass 1 (`t3new`) | Pass 2 (`t3r2`) | Pass 3 |
|---|---|---|---|
| s128-iq4-int8-mtpoff | 7,758.0 / 167.3 / 368 | 8,340.9 / 166.9 / 368 | — |
| s128-iq4-int8-mtpon | 7,724.0 / 226.1 / 368 | 8,040.5 / 237.4 / 368 | — |
| s128-iq4-fp16-mtpon | 5,160.7 / 206.0 / 368 | 5,568.0 / 201.8 / 368 | — |
| s128-q4kxl-int8-mtpon | 4,730.4 / 196.7 / 368 | 5,959.9 / 189.3 / 368 | — |
| s256-iq4-int8-mtpoff | 7,373.4 / 159.2 / 368 | 7,505.0 / 154.9 / 368 | — |
| s256-iq4-int8-mtpon | 7,140.6 / 218.4 / 107 | 7,553.1 / 226.3 / 178 | 7,397.0 / 211.4 / 368 |
| s256-iq4-q4_0-mtpon | 7,021.8 / 211.8 / 368 | 7,082.3 / 211.2 / 104 | 7,121.3 / 229.8 / 98 |
| s256-q4kxl-int8-mtpon | 5,350.1 / 172.3 / 368 | 5,238.4 / 167.2 / 368 | — |

Number notes:
- The 128K IQ4 int8 off/on baseline in the table uses the 2026-12-09 retest
  (`7,032.5/188.4` and `7,029.3/262.2`). The repo's 2026-12-07 table recorded
  `7,236/197.8` and `7,242/250.9` — against those numbers, prefill +8–11% and
  decode −12% / −7%. Direction of the conclusion is the same.
- **Early stop**: the old benchmark prompt said "Ignore the handbook. Write…",
  and on the new engine the model sometimes refused and stopped on its own
  (107/178/104/98 tokens, not 368). Decode is still computed from the tokens
  produced. Two 256K cells (int8 MTP-on and q4_0) were repeated 3× to reduce
  this effect.
- The Q4_K_XL runs use effort `high` (as in the baseline: reasoning
  649 chars in the 128K baseline; 550–788 chars on 0.1.83). IQ4_XS effort is
  `off` and now has 0 reasoning chars.
- Inter-pass variation is large: Q4_K_XL prefill at 128K 4,730 vs 5,960
  (+26% run-to-run). Mean of 2–3 runs is used, not a single sample.
- VRAM rose from baseline 20,988–22,856 to 22,429–23,646 MiB (+~0.7–1.4 GB).
  At 256K Q4_K_XL leaves ~0.9 GB free and the engine log itself suggests
  `--vram-reserve-mib 960` (currently 512); with this configuration decode is
  still 170–172 tok/s.

## Conclusions T3

1. **IQ4_XS prefill rises consistently 11–15%** on engine 0.1.83 (128K & 256K).
   This is a real gain for prompt-reading workloads (codebase).
2. **IQ4_XS decode drops 4–12%** (MTP on 128K −12%; MTP off −11%; fp16 −16%;
   256K q4_0 −6%; 256K MTP on −4%). 0.1.83 reads faster and writes slower on
   IQ4_XS.
3. **Q4_K_XL: prefill drops 19–25%** at both context sizes; decode drops
   ~9–11%. It does not collapse (expert cache 95.9% hit at 256K; still
   ~170 tok/s), but this route is slower for long prompts than 0.1.74.
4. **q4_0 KV at 256K still does not win** (217.6 vs 218.7 int8, within noise)
   — same as the 2026-12-07 conclusion.
5. **fp16 KV remains slower** than int8 (prefill 5,364 vs 7,882; decode 204 vs
   232) and uses the most VRAM. Stay on int8.
6. Recommended presets after re-baseline:
   - `strata-balanced`/`speed` (IQ4_XS, int8, MTP on, 262K/128K): keep; prefill
     up, decode slightly down. For 256K consider `--vram-reserve-mib` 640–960
     if free VRAM is < 1 GiB.
   - `strata-quality` (Q4_K_XL): if prefill matters, engine 0.1.74 is still
     installed and can be selected with `strata components use 0.1.74`; on
     0.1.83 Q4_K_XL only wins as a quality option with a large prefill penalty.
   - For long chat (decode-dominated), IQ4_XS 0.1.74 is ~11% faster; for
     prompt-dominated work 0.1.83 is ~12% faster.
7. Quality/needle verification through `/v1/chat/completions` was not repeated
   in T3 (this benchmark measures throughput). That goes into T4/ab-reasoning/
   real-test if needed.

## Artifacts

- Summary + all runs: `results\t3-strata-rebaseline-2026-12-17.json`
- First smoke (model refused the prompt, stopped at 128 tokens):
  `results\t3-smoke-128-ok.json`
- Per-run: `results\t3new-*.json`, `results\t3r2-*.json`, `results\t3r3*.json`,
  `results\t3new-summary.json`, `results\t3r2-summary.json`,
  `results\t3r3*-summary.json`
- Server log per cell: `logs\<cell>-server.log` / `.err`; engine log:
  `D:\Github\qwen3.8\Strata\strata-qwen4-35b-a3b-ud-*.log`
- Config backup: `logs\configs\backup-strata-0.2.27\`
- New packs: `C:\StrataModels\packs\qwen4-35b-a3b-ud-iq4_xs`,
  `C:\StrataModels\packs\qwen4-35b-a3b-ud-q4_k_xl`
