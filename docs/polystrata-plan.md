# PolyStrata Qwen4 bring-up — implementation plan & AI-agent handoff

**Status:** PHASE 0 SMOKE PASSED + **PHASE 1 CORE THROUGHPUT MATRIX COMPLETE
(2026-12-20)** — PolyStrata `strata-poly` 0.1.66 (`v0.2.20-poly.16`) is
installed isolated at `D:\polystrata`, loaded the audit's existing
`UD-IQ4_XS` / `UD-Q4_K_XL` GGUF files and the local `GSQ-RCO-Q4_K_S` file
(installed via `--custom-gguf`) on this RTX 4090 without re-download, and
completed 22 arms × 3 runs = 66 runs (32K/64K/128K/256K; MTP, DFlash2,
`--no-draft`, 0 failures; see the Phase 1 result below). **Not promoted:**
measured prefill/decode is below current Strata 0.1.83 rows (T3–T5) and legacy
rows; **Phase 2 (quality/lossless) and Phase 3 (experimental switches) have
not been run.**
**Date:** 2026-12-20
**Repo:** `D:\Github\qwen4-35b-a3b-rtx4090-audit` (branch `main`, synced with
`origin/main`; `docs/`, `docs/engines/`, `scripts/`, `results/qwen4-2026-12/`
and `AGENTS.md` are the working layout).
**Supersedes:** a draft that lived only in the stale clone
`C:\Users\MSI\qwen4-35b-a3b-rtx4090-audit` (HEAD `12621ad`, 2026-12-09, dirty).
That clone was retired on 2026-12-20 after its unique information (DSpine2
notes, Strata update check, this plan) was ported here. Do not recreate or
work in it.

> [!IMPORTANT]
> This is a handoff plan, not a result. Every number marked "upstream" below
> is a claim from PolyStrata's documentation or release notes, not a
> measurement by this audit. Do not copy upstream tok/s into `README.md`
> headline or comparison tables as measured data.

### Phase 0 result (2026-12-20)

- Release archive `strata-poly-windows-x64-5b8b827ef8390f97.zip` (121,854,879 B,
  SHA-256 `0c88edbc…`) and source archive at `v0.2.20-poly.16` were downloaded
  and verified; source tag commit `bb3381bd…`; engine `BUILD.json`: version
  `0.1.66`, CUDA 13.0, commit `fceeef8f…`.
- Setup ran in a private Python 3.12.9 venv inside
  `D:\polystrata\src\PolyStrata-0.2.20-poly.16\terminal` (`--family qwen4
  --model UD-IQ4_XS --gguf-dir C:\Users\MSI\polystrata-models\UD-IQ4_XS
  --context 131072 --kv q8_0 --vision no --port 18096 --host 127.0.0.1
  --no-browser --data-dir D:\polystrata\PolyStrata-data --yes --no-start
  --output jsonl`), exit 0 in 64.6 s; it verified both local shard SHA-256
  values against the pinned `3260a77d…` revision (no 32 GB re-download).
  Model files were exposed through hardlinks in
  `C:\Users\MSI\polystrata-models\UD-IQ4_XS`; the HF cache snapshot was not
  modified.
- Smoke load: server PID 58996, engine `strata-poly.exe` PID 64144; `/health`
  returned `loaded=true`, `max_context=131072`, `model=qwen4-35b-a3b-ud-iq4_xs`,
  `api_key=false`, `images=false`; ready in ~15.7 s wall (engine log: loaded in
  11.1 s; 8,849 of 10,496 routed experts in VRAM, 14.1 GiB; MTP window 8;
  `--kv q8_0`; `--vram-reserve-mib 1280`; 15 CPU threads).
- Chat smoke: `POST /v1/chat/completions` (prompt "Reply with exactly: OK",
  `max_tokens 64`, `temperature 0`, `reasoning_effort off`) -> HTTP 200 in
  0.458 s, `content="OK"`, 15 prompt tokens, 2 completion tokens, engine log
  `prompt 15 tokens = 0 reused + 15 read ... 2 generated ... drafts accepted 0 of 1`.
- VRAM: peak during startup poll 18,251 MiB; after load 18,253 MiB used /
  5,886 MiB free; post-smoke 17,823 MiB used / 6,316 MiB free (VRAM pressure
  guard shrank the expert cache 8,849 → 8,574 experts, 13.62 GiB). After
  stopping the server: idle 972 MiB used / 23,167 MiB free; ports 18096/18097
  clear.
- Muse Glimmer (`:18097`, PID 63828) was stopped with explicit user approval
  for Phase 0 and **has not been restarted**; PolyStrata server was stopped
  after the smoke test.
- Raw evidence: `results/polystrata-2026-12/polystrata-preflight-2026-12-20.json`
  and `results/polystrata-2026-12/polystrata-smoke-2026-12-20.json` (local logs:
  `D:\polystrata\logs\` and `...\terminal\strata-qwen4-ud-iq4_xs.log`).
- Not done yet: Phase 1 throughput cells, Phase 2 quality/lossless harnesses,
  Phase 3 experimental switches; DFlash2, `UD-Q4_K_XL` and vision are not wired
  or tested yet.

## 1. Objective

Evaluate **`simplexai-labs/PolyStrata`** (`strata-poly` engine for
Qwen4-35B-A3B) on the exact audit rig and add it to the repository only as far
as measurements justify:

1. Establish whether PolyStrata can load and serve the **already-downloaded**
   Qwen4 GGUF files on this Windows 11 / RTX 4090 24 GB machine.
2. Measure the same cells used by this audit (prefill, filled-context decode,
   draft acceptance, peak VRAM/RAM, retrieval/quality checks) and compare
   against the current T1–T6 baselines and the legacy 2026-12-07/09 matrix.
3. Produce a clean `docs/engines/polystrata.md` (or a short
   "Not proven / blocked" note if it fails) and update `README.md` /
   `docs/comparisons.md` / `docs/engines/comparison-matrix.md` only with
   verified results.
4. Do **not** promote PolyStrata to a recommended engine unless the acceptance
   gate in section 8 passes.

## 2. Repository baseline to compare against

Current T1–T6 measured rows on this RTX 4090 24 GB (see `README.md`,
`docs/engines/*.md`):

| Benchmark cell | Repo baseline (current T-series) | Legacy matrix (q4-lite 0.1.74 / Terminal 0.2.27) |
|---|---|---|
| 128K IQ4_XS, MTP | Strata 0.1.83 (T4): **7,860.5 / 218.6** (6 runs; VRAM 23,922 MiB) | 7,242 / 250.9 (2026-12-07); 7,029 / 262.2 (2026-12-09 retest) |
| 128K IQ4_XS, DFlash2 | Strata 0.1.83 (T4): **8,219.4 / 263.0** (6 runs; VRAM 23,381 MiB) | not measured |
| 256K IQ4_XS, MTP | Strata 0.1.83 (T4): **7,240.6 / 222.1** all runs (VRAM 23,892 MiB); full-368 subset 7,243.4 / 221.1 | 6,562 / 227.0; Dec 7 MTP A/B 6,545 / 249.0 ± 6.6 |
| 256K IQ4_XS, DFlash2 | Strata 0.1.83 (T4): **7,234.4 / 238.4** all runs (VRAM 23,564 MiB); full-368 subset 7,517.0 / 232.0 | not measured |
| 128K Q4_K_XL, MTP | Strata 0.1.83 (T3): **5,345.1 / 193.0** (inter-pass spread 4,730–5,960 prefill) | 7,117 / 216.4 |
| 256K Q4_K_XL, MTP | Strata 0.1.83 (T3): **5,294.2 / 169.8** | 6,512 / 186.8; Dec 7 MTP A/B 6,188 / 219.9 ± 6.1 |
| 32K IQ4_XS, MTP n-max 2/3/4 | llama.cpp b13400 (T1): 7,535 / 187.4, 7,348 / 216.4, 7,705 / 239.9; b13029: 6,797 / 231.2, 6,573 / 251.1, 6,722 / 282.7 | 32K decode 286.8 (grafted MTP n-max 4); Strata 32K 7,154 / 254.3 |
| 128K IQ4_XS, MTP n-max 2/3/4 | llama.cpp b13400 (T1): 6,886 / 167.0, 7,096 / 204.0, 7,067 / 201.7; b13029: 5,877 / 178.8, 5,711 / 219.8, 5,901 / 210.7 | 128K n2/n3/n4 7,227 / 212.0, 7,215 / 251.6, 7,276 / 260.2 |
| Q4_K_XL `--cpu-moe` 32K | llama.cpp b13400 1,081 / 147.6 (prefill −55% vs b13029 today 2,402 / 146.4); b13029 Dec 9: 2,348 / 167.5 | — |
| 256K Q4_K_XL | llama.cpp b13029 codebase: 1,754 / 61.3 (248,041 tokens) | 1,754 / 61.3 |
| 120K / 233K NVFP4 | Basalt-RTX40 v0.3.12 (T6, 3 runs): **10,757.8 / 221.3** and **10,577.4 / 200.3**; VRAM 23,736 / 23,694 MiB | v0.3.3: 10,481 / 183.9 and 10,392 / 155.9 |
| Quality checks | T4 greedy identity byte-identical (short + 615K-char handbook); T5 GSQ-RCO six-problem high/xhigh 6/6, needle 4/4; Swift calibrated sweep 7/7 tiers × 3-depth needle PASS | six-problem 4/6 off → 6/6 thinking on; 4/4 retrieval/order |

Current version context:

- **Legacy matrix rows:** Strata Terminal `0.2.27`, `q4-lite` `0.1.74`.
- **Current local Strata (T3–T5):** Terminal `0.2.33`, main engine `0.1.83`
  (`%LOCALAPPDATA%\Strata\terminal\0.1.83`; `VERSION` 0.1.83, `COMMIT`
  `4f07a6b1821ddb9f367ed113d68341d7761b1ceb`); `0.1.74` still installed
  (`strata components use 0.1.74` reverts). Note `docs/additional-testing.md`
  records that 0.2.32 moved Qwen4 runs to the main `strata` engine and removed
  `strata-q4-lite` from the NVIDIA package; keep variables separate.
- **Strata update check (2026-12-20):** upstream latest `v0.2.35` (2026-12-19)
  offers `q4-lite` `0.1.84` for Windows CUDA 13 and Control `0.1.85`; new
  0.1.85 Qwen4 engines are AMD/Mac only. No throughput rows were re-run for
  0.1.83/0.1.84/0.1.85. Evidence:
  `results/qwen4-2026-12/strata-update-check-2026-12-20.json`. **Do not update
  official Strata `0.1.83 → 0.1.84` in the same session as the PolyStrata
  baseline.**
- **Hardware state drift:** legacy rows were measured with the display on the
  Intel iGPU and DDR5-5200. `AGENTS.md` (checked 2026-12-19) records display on
  the RTX 4090 (idle ≈1.9 GiB with no server), RAM at 4000 MT/s (user plans to
  restore 5200 + iGPU). Record actual state for every run; do not change
  BIOS/display/RAM settings.

## 3. What PolyStrata is (verified from upstream 2026-12-20)

- Repo: <https://github.com/simplexai-labs/PolyStrata> (author VecSzn; MIT;
  built on [Niko1221/Strata](https://github.com/Niko1221/Strata); fork/extension,
  not an official Strata release).
- Latest release checked: **`v0.2.20-poly.16`** (published
  `2026-12-17T15:43:51Z`).
- Windows CUDA 13 asset: `strata-poly-windows-x64-5b8b827ef8390f97.zip`,
  **121,854,879 bytes**, SHA-256
  `0c88edbc21f0799761a8595c37563d5f97d3b65fa5aa2673dd0377ed8925df5e`.
  Other assets cover Linux CUDA 13, Windows/Linux HIP, macOS arm64. Verify the
  downloaded archive against this digest before extracting.
- Two engines: upstream Strata engine unchanged for Qwen3.8-Flash-Next /
  Hy4-Flash; **`strata-poly`** for Qwen4-35B-A3B and other models.
- Qwen4 support (`docs/models/qwen4.md`):
  - Reads Unsloth 2-shard GGUF files directly via **mmap** (no `iq_pack.py`
    repack step).
  - **Embedded MTP (`blk.40`) enabled by default**; optional **DFlash2**
    (`RadixArk/Qwen4-35B-A3B-Dflash2`, `model.safetensors` 790,326,352 bytes +
    `config.json` 2,072 bytes, commit
    `cb9d9b21871526620506c9a6fb4d3f5ffff1bdc7`) via `--drafter dflash2` /
    `--draft-model`; `--mtp off` / `--no-draft` to disable drafting.
  - Optional vision `mmproj-BF16.gguf` (902,822,144 bytes, `qwen3vl_merger`);
    PolyStrata's Qwen4 docs pin `unsloth/Qwen4-35B-A3B-GGUF` at commit
    `3260a77d6f04ad2a5b227b1915b6a1d148140fad`.
  - Advertised platforms for Qwen4: Windows/Linux NVIDIA CUDA 13 and AMD HIP,
    macOS Apple Silicon Metal.
  - Exposes an OpenAI-compatible API at `http://127.0.0.1:8080/v1` by default
    (port configurable), plus `/v1/responses` and `/v1/messages`. Reasoning
    effort values: `xhigh`/`high`/`low`/`off` (top-level `reasoning_effort`,
    `medium` maps to `high`); Qwen4 template `preserve_thinking` defaults true;
    when MTP is active and a request omits all sampling parameters the server
    keeps greedy decoding (pass explicit sampling parameters to use them).
  - Setup flags seen in upstream docs: `--family qwen4`, `--model`,
    `--gguf-dir`, `--custom-gguf <path>`, `--inspect <file-or-folder>`,
    `--vision yes`, `--yes`, `--no-start`, `--data-dir`, `--source`, `--build`.
- Features relevant to this audit:
  - Direct GGUF mmap, expert cache / partial offload switches (`--vram-pool`,
    `--vram-physical`, `--ram-experts-mib`, `--lock-experts`, `--adapt-async`,
    `--expert-profile`, `--tail-skip`, `--defer-rank`, `--stage-next`).
  - Embedded MTP, optional DFlash2, draft-vocabulary / draft-head options
    (`--draft-vocab-file`, `--draft-head-q4`, `STRATA_QWEN4_DRAFT_HEAD2=1`),
    batched MTP/DFlash2 (`--batch N`, `--batch-mtp`).
  - QSA indexer tiled kernels (default-on); exact KV block cache
    (`--kv-block-cache [M]`, experimental/off by default; cannot be combined
    with `--kv-resident` or `--basinkv`); sparse long-context KV offload
    (`--basinkv`, **approximate by design**, opt-in).
  - PolyStrata writes its own `%APPDATA%\PolyStrata\settings.json` and a
    `PolyStrata-data` folder next to its install/`--data-dir`.

### Upstream performance claims (not verified here)

From `docs/models/qwen4.md` on **RTX 4090 D 24 GB, Linux CUDA 13**:

- `UD-IQ2_XS`: `--no-draft` `210.5–211.2 tok/s`; embedded MTP `306.4–319.1`;
  DFlash2 `Q8_0` `314.0–399.1`.
- `UD-Q4_K_XL`: `--no-draft` `161.3–166.1`; embedded MTP `207.2–224.6`;
  DFlash2 `245.4`; 8K–256K NIAH `100%` with `--no-draft --kv q8_0`, peak
  `23.7 GiB` VRAM, `96.3%` experts in VRAM.
- Release `v0.2.20-poly.14` claims `UD-IQ2_XS --dflash2` `553.0 tok/s` peak
  (`496.5` avg) on `code`; `v0.2.20-poly.16` claims batched DFlash2 `+72.7%`
  at `c=2` on RTX 4090 D among other mostly 8 GB Laptop/M5 Ultra results.

These claims use different quant/precision (`UD-IQ2_XS` is 24.5 GB, not this
audit's `UD-IQ4_XS` 29.84 GiB / `UD-Q4_K_XL` 33.75 GiB), a different market
card (`RTX 4090 D`), Linux, and different prompt builders. Treat every number
as a hypothesis to test, not as data.

## 4. Machine state & assets (verified 2026-12-20, read-only)

- **GPU:** RTX 4090 24,564 MiB total, driver 616.92. `AGENTS.md` current state
  (checked 2026-12-19): display on the RTX 4090, RAM running 4000 MT/s.
- **CPU/RAM/OS:** i9-13900K 24C/32T; 128 GB DDR5 (127.7 GB visible); Windows 11.
- **Conflicting server at plan time:** Muse Glimmer `llama-server.exe` PID
  63828 (launched from `C:\Users\MSI\muse-glimmer-bench\llama-b13510\bin\`)
  listening on `:18097`, using **17,905 MiB** VRAM (**6,234 MiB free**).
  **Get explicit user approval before stopping it**; it belongs to the sister
  audit (`muse-glimmer-1.5-30b-rtx4090-audit`) and must not be killed silently.
- **Local Qwen4 GGUF cache:** HF cache snapshot
  `%USERPROFILE%\.cache\huggingface\hub\models--unsloth--Qwen4-35B-A3B-GGUF\snapshots\85a51187d937d87d799be9a10fa30732ee31432c`
  containing:
  - `UD-IQ4_XS\` (shard 1 + shard 2 = 29.84 GiB), `UD-Q4_K_XL\` (shard 1 +
    shard 2 = 33.75 GiB) and `mmproj-BF16.gguf` in both tier folders.
  - **Hash verification 2026-12-20 (read-only):** actual SHA-256 of the
    resolved file contents matches the Unsloth revision PolyStrata pins
    (`3260a77d…`, which is also the grafted MTP `252c8a4e` hash):

    | File (snapshot-relative) | Bytes | Actual SHA-256 |
    |---|---|---:|
    | `UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf` | 20,516,282,464 | `9ac1d6d207656af457571f7acd06896f0af1a71c40cd14ea1c99d2c1d2bd1832` |
    | `UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf` | 11,520,258,240 | `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4` |
    | `UD-Q4_K_XL\Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` | 24,719,106,144 | `df7f699db92f4950ec820c89925eb40d912ea6a4c3f0388610b37ffe8a9421e6` |
    | `UD-Q4_K_XL\Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf` | 11,520,258,240 | `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4` |
    | `UD-IQ4_XS\mmproj-BF16.gguf` (and `UD-Q4_K_XL\mmproj-BF16.gguf`) | 902,822,144 | `db3ccef727493272bd338ca87a3e186caaf5fe442118de1c561f7e07ac15a70e` |
    | `mmproj-F16.gguf` (root) | 899,283,200 | `3805de49141d2695d7d399ec67766b9f9d9b5f7b00050c1f3e78b3793be77ac6` |

  - **Snapshot caveat:** the cache metadata names revision `85a51187…`
    (and its LFS oids read `513d029c…` / `c70ce391…`; shard 1 resolves through
    `hub\blobs\bf\bf4ee548…` shared-blob symlink — see `docs/full-audit.md`),
    but the bytes on disk hash to the PolyStrata-pinned revision. So the hash
    caveat is resolved for content: **no 32–36 GB re-download should be
    needed** if the build accepts the local folder; still confirm the option
    (`--gguf-dir` / `--custom-gguf`) does not require a matching HF revision
    name or reject the folder. Never modify/delete the HF cache.
  - **Extra files in the snapshot root (do not touch):** `UD-IQ4_XS\trunk40-UD-IQ4_XS.gguf`
    (19,922,402,432 B), `UD-Q4_K_XL\trunk40.gguf` (24,125,226,112 B),
    `expert-profile-40x256.bin`, `mtp-rt\`, `mtp-rt.old-20261208\`,
    `UD-IQ4_XS-abliterated\` (61.95 GiB incl. links), empty `UD-Q8_K_XL\`,
    plus the `mmproj-BF16` links. Point PolyStrata at the tier folder (or a
    clean copy), not the polluted snapshot root.
- **Local DFlash2 files:** `D:\basalt-rtx40\dflash2\model.safetensors`
  (790,326,352 bytes, SHA-256
  `50dd263ecee4e8e8ec26c1a7c3d3b9630450305483c35cad2f4b60cb7ad3dc9d` — matches
  the RadixArk commit `cb9d9b21…` LFS oid) + `config.json` (2,072 bytes,
  SHA-256 `62812584d0cb5a1824a8141d7996cd546a97df952fe785a8e6e0c07e96a0801f`,
  `DFlash2DraftModel`, 5 layers, block 8). Reusable as-is.
- **Local Strata:** `%LOCALAPPDATA%\Strata\terminal\current` = Terminal 0.2.33
  / engine 0.1.83 (`VERSION` 0.1.83, `COMMIT`
  `4f07a6b1821ddb9f367ed113d68341d7761b1ceb`); `0.1.74` also installed. Keep
  untouched. Install PolyStrata in a separate folder (e.g. `D:\polystrata`,
  does not exist yet) and verify archive SHA-256. PolyStrata writes its own
  `%APPDATA%\PolyStrata\settings.json` and `PolyStrata-data` folder.
- **Ports in use/assigned:** `18097` Muse Glimmer (busy), `18099` Strata/Swift,
  `18098` Basalt, `18936` llama.cpp, `30000` SGLang/DSpine. Use an unused port
  for PolyStrata (e.g. `18096`) and verify with `Get-NetTCPConnection`.
- **Disk:** D: ~100.7 GB free, C: ~44.5 GB free at check time.
- **Repo state:** branch `main` synced with `origin/main`; no PolyStrata code
  or results yet. Existing evidence layout: legacy/T1–T6 raw JSON in
  `results/` root and `results/swift-2026-12/`; live 2026-12-20 probes and
  harness outputs in `results/qwen4-2026-12/`.

## 5. Pre-flight reconnaissance (do first, read-only)

1. Record exact PolyStrata release tag, source commit, Windows archive name and
   SHA-256, and license (expected: `v0.2.20-poly.16`, Windows archive
   `strata-poly-windows-x64-5b8b827ef8390f97.zip`, 121,854,879 bytes, SHA-256
   `0c88edbc…`). Prefer inspecting the source / `setup.py --help` before
   running any installer; no admin rights.
2. Extract the verified archive into an isolated folder (e.g. `D:\polystrata`);
   read `docs/INSTALL.md` and `docs/models/qwen4.md` from that exact version.
   Do not rely solely on README/docs fetched earlier.
3. Check `strata-poly --version` / `--help` and `setup.py --help`; record the
   real option names for `--family qwen4`, `--model`, `--gguf-dir`,
   `--custom-gguf`, `--drafter dflash2`, `--draft-model`, `--mtp off`,
   `--no-draft`, `--kv`, `--max-context`, `--port`, `--vram-reserve-mib`,
   `--vram-pool`, `--basinkv`, `--kv-block-cache`, and how the server is
   started from a generated config.
4. Confirm the local GGUF tier folder can be used read-only
   (`--gguf-dir`/`--custom-gguf` or copied folder) without a new 32–36 GB
   download. If a pinned-revision download is required, stop and get approval
   first (disk and network cost) and put it in a separate folder.
5. Confirm the `mmproj` filename/hash PolyStrata expects (`mmproj-BF16.gguf`,
   902,822,144 bytes) and whether the local `mmproj-F16.gguf` / DFlash2 files
   are accepted. (Local `mmproj-BF16.gguf` already matches the pinned hash in
   both tier folders.)
6. Leave existing `results/` files untouched; all new evidence goes into new
   `results/polystrata-2026-12/` files (and gitignored `logs/polystrata/`).

## 6. Execution plan

### Phase 0 — Smoke load (no benchmark headline) — PASSED 2026-12-20

- [x] Stop/confirm the conflicting Muse Glimmer server only with user approval;
      verify VRAM free with `nvidia-smi`; record idle baseline (Muse PID 63828
      stopped with approval; idle VRAM 972 MiB used / 23,167 MiB free).
- [x] Install/extract PolyStrata isolated under `D:\polystrata`; start
      `strata-poly` on `127.0.0.1:18096` with `--family qwen4`, a single model
      (`UD-IQ4_XS` first), `--max-context 131072`, `--kv q8_0`, MTP default on.
      Confirm listening on loopback only and whether an API key /
      `Authorization: Bearer local` is required. (Done: api_key=false; no
      Authorization header needed; vision off; `--vram-reserve-mib 1280` set by
      setup.)
- [x] Capture: engine version, config JSON path, startup log, port, PID,
      actual context from `/props` or `/v1/status` (whichever exists), peak
      VRAM with `nvidia-smi` polling or `scripts/sample-resources.ps1` (takes
      `-LlamaPid`; pass the server PID). (Done: `/health` + `/v1/models`
      captured; peak poll 18,251 MiB; post-smoke 17,823 MiB.)
- [x] Run one short chat completion (`/v1/models` then a "Reply with exactly:
      OK" chat request) and confirm API/template/tokenizer works. (Done:
      HTTP 200, `content="OK"`, 15 prompt / 2 completion tokens, 0.458 s.)
- [ ] If smoke fails (GGUF hash/revision rejection, OOM, unsupported CUDA),
      stop and record the exact error in `results/polystrata-2026-12/` + plan
      status; do not download 30+ GB or change system state without approval.
      (Not triggered: smoke passed. Keep this step for future reruns.)

### Phase 1 — Core throughput matrix (same prompt builder as the audit)

Use `scripts/real-test.py`'s `build_document()` via `scripts/bench-strata.py`
(OpenAI-compatible `/v1/chat/completions`). `bench-strata.py` in this repo
already accepts `--url`, `--model`, `--target-chars`, `--max-tokens`,
`--nonce`, `--question`, `--out`, and `--engine-label`; `temperature` is
currently hard-coded to `0.0` (no CLI flag) and no sampling block is sent.
Add an additive sampling option (or a small variant under `scripts/`) if a row
needs different sampling, keep default behaviour intact, and record the exact
sampling in every result. Note Qwen4/PolyStrata: when MTP is active and a
request omits all sampling parameters, the server stays greedy; send explicit
sampling parameters in the request (same across arms). Defeat prefix cache
with a unique random 12-hex nonce FIRST in the prompt, and check the
PolyStrata engine log for `0 reused` / cache reuse. Record server `usage`
prompt/completion tokens and early stops.

Minimum cells (single stream, one server at a time; canonical context tiers
from `AGENTS.md`: 32K/64K/128K/256K):

| # | Quant | Context / fill | Drafting | Why |
|---|---|---|---|---|
| P1 | `UD-IQ4_XS` | `32768` / ~30K | embedded MTP (default); DFlash2 if it fits | Canonical 32K tier; compare legacy Strata 32K 7,154 / 254.3 and llama.cpp 32K rows |
| P2 | `UD-IQ4_XS` | `65536` / ~60K (`--target-chars ~307,500`) | embedded MTP, then DFlash2 | Canonical 64K tier; legacy llama.cpp 64K 7,538 / 202.5 (different builder) |
| P3 | `UD-IQ4_XS` | `131072` / ~120K (`--target-chars 615000`) | embedded MTP (default) | Primary 128K cell vs T4 MTP 7,860.5 / 218.6 and legacy 7,242 / 250.9, retest 7,029 / 262.2 |
| P4 | `UD-IQ4_XS` | `131072` / ~120K | DFlash2 (`--drafter dflash2` / `--draft-model`) | Upstream's headline arm; compare vs T4 DFlash2 8,219.4 / 263.0 and vs MTP |
| P5 | `UD-IQ4_XS` | `131072` / ~120K | `--no-draft` | Isolate drafting gain |
| P6 | `UD-Q4_K_XL` | `131072` / ~120K | embedded MTP, then DFlash2 | Expert-spill cell vs T3 MTP 5,345.1 / 193.0 and legacy 7,117 / 216.4; T4 gap |
| P7 | `UD-IQ4_XS` | `262144` / ~233K (`--target-chars 1200000`) | embedded MTP, then DFlash2 | Compare T4 256K MTP 7,240.6 / 222.1 and DFlash2 7,234.4 / 238.4 (full-368 subset 7,517 / 232.0 vs 7,243 / 221.1), legacy 6,562 / 227.0 |
| P8 | `UD-Q4_K_XL` | `262144` / ~233K | embedded MTP, DFlash2 if it fits | Compare T3 MTP 5,294.2 / 169.8 and legacy 6,512 / 186.8, Dec 7 6,188 / 219.9 |

For every cell record: label, quant, configured context, actual prompt tokens,
drafting mode, prompt builder, completion tokens / early stop, `t_first_token_s`,
total seconds, prefill tok/s, decode tok/s, draft acceptance (`drafts accepted
a of b` or PolyStrata equivalent), peak/post-generate VRAM MiB, free VRAM MiB,
RAM peak (system total − available), config/flags, engine version, machine
state (display/RAM speed), and raw output JSON.

Rules:

- One variable at a time from the default; never combine `--basinkv`,
  `--kv-block-cache`, and other experimental switches in the baseline.
- Always stop the previous server and confirm VRAM returns to idle before the
  next cell/arm; one GPU server at a time.
- First-sample rule per `AGENTS.md`: differences below **5%** are noise; single
  368-token samples are not proof. Repeat cells (e.g. 2 passes × 3 runs like
  T4, or 3 runs per cell) when a decision depends on a close gap.
- If a cell OOMs or falls back, record the failure; do not tune around it
  invisibly. Check engine logs for the drafter path (MTP loaded vs DFlash2,
  no silent fallback), cache reuse, and acceptance per position.

#### Phase 1 result (2026-12-20) — COMPLETE, 22 arms × 3 runs = 66 runs, 0 failures

- Full report: `docs/engines/polystrata.md`; aggregate:
  `results/polystrata-2026-12/polystrata-phase1-summary-2026-12-20.json`;
  per-run combined JSONs (66): `results/polystrata-2026-12/phase1/`; local
  driver/configs/logs under `D:\polystrata\logs\phase1\`.
- 3-run means (prefill / decode tok/s): 32K IQ4_XS MTP 5,321.0 / 207.7,
  DFlash2 5,474.9 / 244.6; 64K IQ4_XS MTP 5,282.2 / 198.2, DFlash2
  5,430.7 / 207.2; 128K IQ4_XS MTP 4,810.4 / 181.3, DFlash2 5,116.4 / 195.8,
  `--no-draft` 5,171.8 / 145.9; 128K Q4_K_XL MTP 5,084.0 / 162.6, DFlash2
  5,491.6 / 190.2; 256K IQ4_XS MTP 4,819.5 / 169.7, DFlash2 5,033.1 / 170.0;
  256K Q4_K_XL MTP 5,347.5 / 147.8, DFlash2 5,670.0 / 166.8; custom
  `GSQ-RCO-Q4_K_S` (`--custom-gguf`; `--family qwen4-gsq` in this release lists
  only IQ2_S/Q2_K_XL/IQ3_XXS/IQ3_S) 32K MTP 5,569.8 / 199.2, DFlash2
  5,883.7 / 204.5; 64K MTP 5,643.0 / 182.7, DFlash2 5,997.3 / 190.5; 128K MTP
  5,443.0 / 175.6, DFlash2 5,617.0 / 184.4, `--no-draft` 5,465.4 / 137.4;
  256K MTP 5,035.2 / 151.5, DFlash2 5,359.1 / 170.7 (below T5 Strata 120K
  7,455 / 242.7 and 233K 6,872 / 222.2).
- All 66 runs completed 368 completion tokens with `0 reused` in engine logs;
  every DFlash2 arm log confirmed `DFlash2 drafter loaded (Q4_0, 5 layers,
  block=8, …, 230.7 MiB VRAM)`; every MTP arm log confirmed `MTP window 8`.
  Engine chose a ~17.5 GiB WDDM cliff cap leaving ~6 GiB free VRAM:
  IQ4_XS MTP loaded 8,849/10,496 experts in VRAM (14.1 GiB; pressure guard
  later 8,574), Q4_K_XL MTP 7,092/10,496 (13.7 GiB) with 4,051 outside in
  8.1 GiB pinned RAM, GSQ-Q4_K_S MTP 8,882/10,496 (13.7 GiB).
- Caveats: `bench-strata.py` sends no `reasoning_effort`, so PolyStrata's
  default thinking (`high`) applied (285–1,657 reasoning chars/run; 4 UD runs
  ended `answer_chars=0`, none GSQ); DFlash2 engine label was `Q4_0`;
  GSQ-RCO-Q4_K_S was a header-matched custom input (no pinned SHA check);
  prefill declined from run 1 to run 3 in every arm (cause not isolated); VRAM
  peaked/polled ~18.1–18.5 GiB. Comparison vs current Strata 0.1.83 T3–T5 rows
  and legacy matrix is in the report; PolyStrata is slower on the primary
  128K/256K cells and not promoted. Next: Phase 2 (quality/lossless) or stop.

### Phase 2 — Quality / lossless checks

- [ ] **Mandatory live eval** (`scripts/run_cross_engine_eval.py --engine
      polystrata --base-url http://127.0.0.1:18096 --model <served-model-id>`):
      identity/template sanity, `17×23 = 391`, strict JSON, `is_prime` 6/6,
      decode timing. Save raw JSON under `results/polystrata-2026-12/`.
- [ ] **Calibrated context sweep** (`scripts/run_context_sweep.py --engine
      polystrata --base-url http://127.0.0.1:18096 --model <id> --tiers 32768
      65536 131072 262144 --reasoning-effort off --out-dir
      results/polystrata-2026-12/context-sweep`): 3-depth multi-needle
      10%/50%/90%, calibrated fill 0.90–0.95 (uses `/tokenize` when available,
      otherwise `max_tokens=1` usage fallback), filled-context decode 256 tok,
      warm prefix + ~1K append, VRAM snapshots. If the API shape differs
      (effort fields/top-level), adjust `--effort-style` or record the mismatch
      before forcing anything.
- [ ] **Retrieval and ordering:** run the 4-fact document test
      (`scripts/t5-needle.py --url http://127.0.0.1:18096 --model <id> --chars
      615000 ...`) and the order-sensitive test (`scripts/real-test-order.py`
      hard-codes port 18099 and uses `/tokenize`; adapt URL/port and add a
      usage fallback or a small variant if PolyStrata lacks `/tokenize`).
      Expect 4/4 each with thinking enabled as appropriate; record actual
      answers and template/tokenizer behavior.
- [ ] **Greedy parity:** `scripts/t4-greedy.py --url http://127.0.0.1:18096
      --model <id> --case short|long --chars 615000 --out ...` at temperature
      0.0 for each drafter arm (embedded MTP, DFlash2, `--no-draft`); compare
      output tokens/text byte-for-byte. Treat PolyStrata's "100% lossless"
      statements as claims until checked; note greedy-only scope.
- [ ] **Six-problem reasoning A/B (optional, only if time):**
      `scripts/t6-six-problems.py --url http://127.0.0.1:18096 --model <id>
      --out ...` (reasoning off vs high; one six-problem suite is not a
      general quality benchmark).
- [ ] **Vision (optional):** `scripts/vision-test.py --url
      http://127.0.0.1:18096 --model <id> --image assets/vision-test.png
      --out ...`; confirm the mmproj path/mode in the PolyStrata log and record
      actual VRAM cost vs the +71 MiB Strata reference (PolyStrata docs note
      the GPU encoder uses 15.5 GB+ VRAM and CPU encoder below that). Expect
      4/4; one image check is not a vision benchmark.

### Phase 3 — Experimental switches (only after baseline passes)

- [ ] Try `--basinkv` long-context offload separately at 128K/256K, with
      retrieval/order/needle checks; label results as **approximate KV** and do
      not merge with baseline rows.
- [ ] Try `--kv-block-cache` separately; label as experimental exact KV cache
      (upstream docs measured it on RTX 4060 8 GB / RX 5700 XT, not this rig;
      refused with `--kv-resident` or `--basinkv`).
- [ ] Optional A/B: `STRATA_QSA_TILED=0` vs default if prefill is a target;
      record whether the env flag exists in this exact build before using it.
- [ ] Optional: `--ple-direct`, draft-vocab/draft-head options, or batched /
      concurrent (`--batch`, `--batch-mtp`) only if single-stream results are
      already understood; otherwise leave out of scope. Batching / draft-head
      claims are upstream-only and a different quant/card.

## 7. Deliverables (only after measurements exist)

1. **Raw evidence:** new files `results/polystrata-2026-12/polystrata-<date>-<cell>.json`
   (plus preflight JSON, configs, stdout/stderr summaries; logs under
   gitignored `logs/polystrata/`). Existing files under `results/` must not be
   modified or deleted.
2. **`docs/engines/polystrata.md`:** release/tag/commit/archive SHA-256,
   license, install folder, exact engine/build, GGUF snapshot revision + hash
   evidence + any caveat, flags, measured tables, VRAM/RAM, machine state,
   quality/lossless checks, failures, and a clear "measured here vs upstream
   claim" separation. If PolyStrata is not runnable on this rig, write a short
   blocked/failure note instead.
3. **`README.md`:** keep the existing headline/T1–T6 tables intact unless the
   user explicitly asks to change the headline. Add a concise PolyStrata
   row/section only for reproduced results, add `docs/engines/polystrata.md`
   to the Repo layout table (and the "Probes, update check and plans" summary),
   and keep a "Not proven / blocked" bullet for anything not tested.
4. **`docs/comparisons.md`:** add a PolyStrata results section after measured
   results; update backlog row 14 with actual status.
5. **`docs/engines/comparison-matrix.md`:** add PolyStrata rows/columns only
   after measured results, and replace its "not measured" note.
6. **`docs/full-audit.md`:** add a dated PolyStrata section and artifact-table
   entry only after raw results exist.
7. **`docs/profiles.md`:** if a working, verified launcher/profile is created,
   document the new config keys and dry-run command; do not add an unverified
   launcher.
8. **`docs/additional-testing.md` / backlog:** update the addendum/row when the
   bring-up status changes; do not rewrite historical T1–T12 measurements.

## 8. Acceptance gate & decision rules

Promote PolyStrata to a recommended engine in the repo **only if all hold**:

- [ ] Loads the audit's exact GGUF bytes (verified matching the pinned
      revision) on this Windows 11 RTX 4090 24 GB without OOM, crashes, or
      hidden CPU fallback; logs confirm CUDA device and intended drafter path.
- [ ] Reproducible prefill/decode advantage or a clear unique benefit (e.g.
      faster long-context decode or lower VRAM) on at least the primary 128K
      IQ4_XS cells, measured with the repo's prompt builder and reported with
      sampling and noise caveats (compare against T4 engine 0.1.83 263.0 tok/s
      decode at 128K and the legacy matrix, not only upstream claims).
- [ ] Passes 4/4 retrieval, 4/4 ordering, and calibrated 3-depth needle checks
      at canonical 32K/64K/128K/256K (at least 128K/256K); draft-on vs
      draft-off and MTP vs DFlash2 greedy parity checked.
- [ ] Peak VRAM and RAM recorded, stable across repeats (n ≥ 3 for primary
      cells where a decision depends on it), and within 24 GB with other
      servers stopped; idle VRAM returns to baseline after stopping.
- [ ] Results clearly distinguish PolyStrata's engine version, quant, and
      flags from official Strata 0.1.83 (T3–T5) / 0.1.84, llama.cpp
      b13029/b13400, and Basalt v0.3.12.

If any gate fails, record the failure honestly as "not recommended / blocked"
with evidence; do not promote upstream claims.

## 9. Guardrails for the next AI agent

- **No fabricated numbers:** every number in repo docs must come from a raw
  result file or an explicitly cited upstream document; mark upstream claims
  as such.
- **Do not touch existing `results/` files:** add new `polystrata-*` files
  only. Do not modify/delete the HF cache, `D:\StrataData`,
  `D:\basalt-rtx40`, or model caches.
- **Do not stop the Muse Glimmer server (`:18097`) without user approval.**
  Check `Get-CimInstance Win32_Process` and `nvidia-smi` first; the server
  belongs to the sibling audit.
- **No system-wide installs or admin changes.** Isolate PolyStrata in
  `D:\polystrata`; download only from the official PolyStrata release and
  verify SHA-256.
- **Do not update official Strata (`%LOCALAPPDATA%\Strata`) or the model
  caches** during the PolyStrata test; keep the baseline clean.
- **Do not run `--basinkv` / `--kv-block-cache` as baseline**; treat them as
  experimental and re-check quality.
- **Follow `AGENTS.md`:** English tracked content, one server at a time,
  368-token throughput cells with unique nonce + explicit sampling, 5% noise
  threshold, canonical context ladder and machine-state recording, raw
  evidence in `results/polystrata-2026-12/`. Git workflow per `AGENTS.md`
  (`main`, account `adeism` via the repo-local credential helper; no
  force-push). Do not resurrect the retired `C:\Users\MSI\qwen4-35b-a3b-rtx4090-audit`
  clone.
- Keep docs clean and structured; verify Markdown links, PowerShell AST for
  modified `.ps1`, `python -m py_compile` for modified Python, JSON validity of
  all results, `git diff --check`, and that existing `results/` are untouched.

## 10. Quick handoff checklist

- [x] Read `AGENTS.md`, this plan, `README.md`, `docs/additional-testing.md`,
      `docs/comparisons.md`, `docs/engines/strata-rebaseline.md`,
      `docs/engines/strata-dflash2.md`, `docs/engines/comparison-matrix.md`,
      `docs/engines/dspine.md`, `scripts/bench-strata.py`,
      `scripts/run_cross_engine_eval.py`, `scripts/run_context_sweep.py`.
- [x] Check live state: `git status -s`, `Get-NetTCPConnection` on 18096–18099,
      `nvidia-smi`; record current git HEAD.
- [x] Confirm explicit user approval to stop Muse Glimmer (`:18097`) / use the
      GPU; record idle VRAM after stop (approved for Phase 0; Muse stopped;
      PolyStrata stopped after smoke; Muse not yet restarted).
- [x] Complete Phase 0 pre-flight; record exact PolyStrata
      version/flags/hashes in
      `results/polystrata-2026-12/polystrata-preflight-2026-12-20.json` and
      smoke results in
      `results/polystrata-2026-12/polystrata-smoke-2026-12-20.json`.
- [x] Execute Phase 1 primary cells; stop server between cells; save raw JSON
      + logs. (Complete 2026-12-20: 22 arms × 3 runs = 66 runs incl. custom
      `--custom-gguf` GSQ-RCO-Q4_K_S, 0 failures; server stopped and GPU idle;
      Muse Glimmer not restarted.)
- [ ] Execute Phase 2 quality/lossless checks; only then Phase 3 experiments.
- [x] Update `docs/engines/polystrata.md` + relevant docs (`README.md`,
      `docs/comparisons.md`, `docs/engines/comparison-matrix.md`,
      `docs/full-audit.md`, `docs/additional-testing.md`, `docs/profiles.md`
      only if verified); run `AGENTS.md` pre-commit checks; commit/push per
      repo workflow and verify `git ls-remote`.

## Adaptation notes (2026-12-20)

This plan was ported from a draft found only in the stale
`C:\Users\MSI\qwen4-35b-a3b-rtx4090-audit` clone. Changes made for this repo:

- Paths and deliverables follow this repository's current layout
  (`docs/engines/`, `docs/full-audit.md`, `results/qwen4-2026-12/`,
  `scripts/config-resolve.ps1`, unified harnesses); sections reference the
  actual T1–T6 baselines and `AGENTS.md` protocol.
- Hash caveat updated with measured results: local `UD-IQ4_XS` / `UD-Q4_K_XL`
  shard 1 + shard 2 and `mmproj-BF16.gguf` hashes match PolyStrata's pinned
  Unsloth revision (`3260a77d…`), so no re-download is expected; confirm the
  folder option accepts them read-only.
- Machine-state notes corrected to `AGENTS.md` (display on RTX 4090, RAM
  4000 MT/s as of 2026-12-19), with a reminder to record state per run.
- Bench tooling notes updated: this repo's `scripts/bench-strata.py` already
  has `--engine-label` but temperature is hard-coded at 0.0; harness list now
  includes `run_cross_engine_eval.py`, `run_context_sweep.py`, `t4-greedy.py`,
  `t5-needle.py`, `t6-six-problems.py`, `vision-test.py`.
