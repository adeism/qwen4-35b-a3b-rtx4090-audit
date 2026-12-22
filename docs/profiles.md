# Qwen4-35B-A3B configuration — RTX 4090 24 GB

Three presets for **two engines**: Strata (faster at generating) and
llama.cpp (faster at reading prompts). Every script is **dry-run by default** -
it prints the command and exits. Add `-Run` to actually start it.

## Portable config setup

Copy the example once and fill local paths (gitignored):

```powershell
Copy-Item .\scripts\config.example.json .\scripts\config.local.json
```

PowerShell launchers resolve each path as **explicit CLI parameter >
environment variable > `scripts/config.local.json` > actionable error**:
`LLAMA_SERVER_BIN` / `llama_server_bin`, `QWEN4_HF_SNAPSHOT` /
`hf_snapshot_dir`, `QWEN4_CUDA_RUNTIME_DIR` / `cuda_runtime_dir`,
`STRATA_CMD` / `strata_cmd`, plus `strata_python`, `strata_server`,
`strata_terminal_dir`, `strata_swift_config`, `strata_dflash2_base_config`.
The Swift launchers accept `-BaseConfig` explicitly as before; root
`run-*.ps1` / `strata-*.ps1` flags are unchanged. Without a config value the
launcher stops with an instruction to copy `scripts/config.example.json` to
`scripts/config.local.json`.

---

## Decision summary

| Need | Engine + preset |
|---|---|
| Chat / long generation, context ≤128K | **Strata `speed`** |
| 256K context | **Strata `balanced`** (careful, still at the edge) |
| Highest answer quality | **Strata `quality`** (Q4_K_XL + effort xhigh) |
| Read large documents, short answer | **llama.cpp `run-speed.ps1`** (prefill 7,083 tok/s) |
| Full control / no third-party app | llama.cpp |

---

## Strata presets

| Preset | Script | Model | Ctx | KV | Effort | MTP | parallel |
|---|---|---|---|---|---|---|---|
| **speed** | `strata-speed.ps1` | UD-IQ4_XS | 131,072 | int8 | off | on | 2 |
| **balanced** | `strata-balanced.ps1` | UD-IQ4_XS | 262,144 | int8 | high | on | 1 |
| **quality** | `strata-quality.ps1` | UD-Q4_K_XL | 131,072 | int8 | xhigh | on | 1 |

### Measured results (Strata q4-lite 0.1.74)

**Version note (2026-12-20):** the preset rows below were measured on
Terminal 0.2.27 / `q4-lite` 0.1.74. Local install is now Terminal 0.2.33 /
Control 0.1.83 with main engine `0.1.83` in use (`0.1.74` still installed);
T3–T5 in `docs/engines/` measured engine 0.1.83 separately. Upstream latest
v0.2.35 offers `q4-lite` 0.1.84 for Windows CUDA 13 and Control 0.1.85 (no
rows re-run on those; see
[`../results/qwen4-2026-12/strata-update-check-2026-12-20.json`](../results/qwen4-2026-12/strata-update-check-2026-12-20.json)).

Method cross-validated against the engine log (`answering: ... tok/s`).

Re-measured 2026-12-07: display on the iGPU, DDR5-5200 RAM, `--vram-reserve-mib 512`,
`--kv-resident 65536`, and **vision on in every row**.

| Build | Ctx | KV | MTP | Prompt | Prefill | Decode | VRAM |
|---|---|---|---|---|---|---|---|
| UD-IQ4_XS | 131,072 | int8 | off | 119,928 | 7,236 | 197.8 | 20,988 |
| **UD-IQ4_XS** | **131,072** | **int8** | **on** | 119,926 | 7,242 | **250.9** | 21,934 |
| UD-IQ4_XS | 131,072 | fp16 | on | 119,927 | 5,552 | 243.9 | 22,588 |
| UD-Q4_K_XL | 131,072 | int8 | on | 119,930 | 7,117 | 216.4 | 22,856 |
| UD-IQ4_XS | 262,144 | int8 | off | 233,816 | 6,565 | 176.5 | 21,186 |
| UD-IQ4_XS | 262,144 | int8 | on | 233,816 | 6,562 | 227.0 | 22,132 |
| **UD-IQ4_XS** | **262,144** | **q4_0** | **on** | 233,816 | 6,368 | **231.7** | 21,822 |
| UD-Q4_K_XL | 262,144 | int8 | on | 233,817 | 6,512 | 186.8 | 22,854 |

What changed and what did not:

- **Freed VRAM does not add speed by itself.** IQ4_XS is already fully resident;
  at 128K the numbers move ~1% (noise). Q4_K_XL is what improved: prefill
  6,597 -> 7,117, decode 209.4 -> 216.4 at 128K; and at 256K from
  4,736-5,248 / 153-161 to **6,512 / 186.8** thanks to `--kv-resident 65536`.
- **fp16 KV is still slower than int8** (prefill 5,552 vs 7,242).
- **q4_0 at 256K is no longer a clear win**: 231.7 vs 227.0 int8 (+2%, within
  noise), not +14% as before `--kv-resident 65536`.
- **MTP-off decode dropped to 176-198 tok/s** in this run, while MTP-on held at
  227-251. Without MTP, speed depends on prompt-lookup draft acceptance, which
  varies with the text; decode here is a single 368-token sample. Treat the
  MTP-off rows as one sample, not a stable baseline.
- **2026-12-09 MTP retest (new MTP head, `252c8a4e`):** UD-IQ4_XS 128K int8,
  vision on, prompt 119,930: MTP off 7,032 / 188.4 tok/s, MTP on 7,029 /
  **262.2** tok/s (VRAM 21,018 / 21,964). MTP-on rose from 250.9; MTP-off rows
  remain a single noisy sample. On llama.cpp at 128K: n-max 2/3/4 =
  212.0 / 251.6 / 260.2 tok/s with identical peak VRAM (23,390 MiB), so the
  speed preset now uses n-max 3.


---

### Reasoning A/B test (2026-12-07)

Six problems with machine-checkable answers, one prompt, temperature 0.7 /
top_p 0.9 / seed 42, two runs per arm, IQ4_XS 262144, vision on.

| Arm | Correct | Reasoning tokens | Wall | Engine decode |
|---|---|---|---|---|
| `off` | **4/6** (C and E wrong) | 0 | 1.3-1.7 s | 341-342 tok/s |
| `high` | **6/6** | 1,783 | 4.9-5.4 s | 365 tok/s |
| `xhigh`, budget 20,000 | **6/6** | 6,046-11,760 | 16.4-32.2 s | 367-369 tok/s |
| `xhigh` + "think >= 10,000 tokens" | **6/6** | 8,937-9,951 | 25.2-26.8 s | 367-372 tok/s |

Conclusion: thinking fixes the arithmetic slips (C 820 vs 269, E 136 vs 115).
**`high` is the sweet spot**: 6/6 with 1,783 tokens and 4.9-5.4 s — as correct
as `xhigh` but 3-6x faster. `xhigh` (without a special budget) uses
6,046-11,760 tokens and 16-32 s for the same result. The "minimum 10,000
tokens" instruction did not force 10,000 tokens (8.9k and 9.9k), and the
`xhigh` arm without the instruction was already 6/6. `reasoning_budget_tokens`
is a **cap, not a floor** — there is no "minimum thinking" setting in the
model.

---

### Basalt-RTX40 v0.3.3 (2026-12-07)

The community Ada fork of Basalt (`FahadAlAlawi/basalt-RTX40`, MIT) runs
Qwen4-35B-A3B from its own **42.3 GiB NVFP4 `.basalt` pack**, not GGUF. Same
prompt, prose question and 368 output tokens; thinking off.

| Context | Strata IQ4_XS | Strata Q4_K_XL | Basalt NVFP4 |
|---|---|---|---|
| 32K | 7,154 / 254.3 | - | 8,555 / 200.0 |
| 120K | 7,242 / 250.9 | 7,117 / 216.4 | 10,481 / 183.9 |
| 233K | 6,562 / 227.0 | 6,512 / 186.8 | 10,392 / 155.9 |

Format: prefill / decode (tok/s).

- **Basalt prefill is 47-59% higher; Strata decode is 15-45% higher.** At 233K
  Basalt reads the prompt in 22.3 s (Strata ~35 s), but Strata generates
  227 tok/s vs 156 tok/s.
- At 233K Basalt reported `hit=100.0% pcie=0.3%`, VRAM 21.0 GB (3.1 GB free),
  RAM ~68 GB.
- Six-problem test: same outcome on both engines — 4/6 with thinking off
  (C and E wrong), 6/6 with thinking on.
- Not a pure engine comparison: Basalt pack is NVFP4, the Strata rows are
  IQ4_XS / Q4_K_XL GGUF.
- No CUDA 13 install was needed: the runtime already present for
  torch/Strata was enough. The release binary is unsigned and runs as a
  normal user process.

---

## llama.cpp presets

| Preset | Script | Model | Ctx | KV | ubatch | `-ngl` | MTP |
|---|---|---|---|---|---|---|---|
| **speed** | `run-speed.ps1` | UD-IQ4_XS | 131,072 | q8_0 | 1024 | auto | n-max 3 |
| **balanced** | `run-balanced.ps1` | UD-IQ4_XS | 262,144 | q8_0 | 512 | 99 | n-max 2 |
| **quality** | `run-quality.ps1` | UD-Q4_K_XL | 131,072 | f16 | 2048 | auto | n-max 2 |

### Measured results (llama.cpp b12966)

| Model | Prompt | Prefill tok/s | Decode tok/s |
|---|---|---|---|
| UD-IQ4_XS + MTP | 110,056 | **7,083** | 145.0 |
| UD-IQ4_XS + MTP | 85,717 | 7,597 | 165.2 |
| UD-Q4_K_XL f16 | 120,042 | 1,879 | 75.8 |
| UD-Q4_K_XL (Studio 4 slots) | 120,036 | 2,235 | 86.6 |

---

## Direct comparison: IQ4_XS, ~24K context

| Engine | Prefill | Decode |
|---|---|---|
| llama.cpp + MTP | ~7,100 | ~150 |
| Strata (MTP off) | 5,786 | **228.4** |

**No single winner.** llama.cpp leads ~1.2x on prefill; Strata leads ~1.5x on
decode. For a 110K prompt + 500-token answer both finish in ~18-22 seconds.
For generating 5,000 tokens, Strata is clearly faster.

---

## Codebase profiles (64K – 262K)

Script: **`run-codebase.ps1 -Kb <64|96|128|192|256>`**

A "understand this codebase" workload differs from chat: one large prompt with
many files, then a short answer. **Prefill dominates**, not decode. Measured:

| Engine | Prefill | For a 110K prompt |
|---|---|---|
| llama.cpp IQ4_XS | **7,083 tok/s** | ~16 seconds |
| Strata IQ4_XS | 5,786 tok/s | ~20 seconds |

So the codebase default is **llama.cpp**, except at 256K.

| `-Kb` | Engine | Model | KV | Filled prompt | Prefill | Decode |
|---|---|---|---|---|---|---|
| 64 | llama.cpp | IQ4_XS | q8_0 | 56,164 | **7,538** | **202.5** |
| 96 | llama.cpp | IQ4_XS | q8_0 | 88,231 | 7,387 | 136.6 |
| 128 | llama.cpp | IQ4_XS | q8_0 | 120,042 | 7,101 | 126.1 |
| 192 | llama.cpp | **Q4_K_XL** | q8_0 | 183,611 | 1,803 | 52.5 |
| 256 | **Strata** | IQ4_XS | int8 | 233,814 | **6,250** | **110.3** |

Quality variant (`-Prefer quality`, llama.cpp Q4_K_XL):

| `-Kb` | KV | Filled prompt | Prefill | Decode |
|---|---|---|---|---|
| 128 | f16 | 120,042 | 1,853 | 89.1 |
| 256 | q8_0 | 248,041 | 1,754 | 61.3 |

Note: 192K decode at 52.5 tok/s is below the 60-80 target. That is context
length (183K), not the cache — the MoE cache is already active at
11,995 MiB (57% resident).

Two settings only used by the codebase profile:

* `--cache-ram 32768` — holds a large prompt cache, so asking repeatedly about
  the same repo does not repeat prefill.
* `--cache-reuse 256` — KV shifting for partially changed prefixes
  (e.g., when adding one file to the context).

Example:

```powershell
.\run-codebase.ps1 -Kb 128                 # print the command
.\run-codebase.ps1 -Kb 128 -Run            # run it
.\run-codebase.ps1 -Kb 128 -Prefer quality -Run
.\run-codebase.ps1 -Kb 256 -Run
```

**256K status on Strata: tested and working.** 233,814 tokens filled, prefill
6,250 tok/s, decode 110.3 tok/s, VRAM 21,099 MiB (3,040 free), and retrieval
over 233,810 tokens answered correctly. `strata-balanced.ps1` is worth using.

---

## Flags that must not be changed

### Strata
| Flag | Value | Reason |
|---|---|---|
| `--gguf-dir` | the existing GGUF folder | uses local files; SHA-256 verified at install |
| `--kv int8` | mandatory at 128K+ | `fp16` does not fit (128K KV becomes ~6.4 GB) |
| `--ple q4` | default | `q8` = 21.8 GB download; only if you want KLD −6% |
| `--vision no` | for benchmarks | `mmproj-BF16` is 861 MB and unused in text tests |
| `--vram-reserve-mib` | **512 (all presets)** since 2026-12-07 | display on the iGPU; the RTX no longer carries the desktop |

### llama.cpp
| Flag | Value | Reason |
|---|---|---|
| `--load-mode none` | mandatory | default `auto` = mmap → experts become `CPU_Mapped`; measured 61.3 → 75.8 tok/s |
| `-ot per_layer_token_embd=CPU` | mandatory | the 11 GB engram must not compete for VRAM |
| `-ngl 99` | mandatory for IQ4_XS ≥128K | without it `--fit` trims per-layer (2,054 MiB on GPU, 17,501 to host) |
| `--spec-type draft-mtp --spec-draft-n-max 3` | mandatory | new MTP head: 32K 243 → 277 → 287 and 128K 212 → 252 → 260 (n2/n3/n4); `ngram-mod` instead made it 119 → 101 tok/s |
| `--parallel 1` | mandatory | single stream, the whole KV pool for one request |

---

## Usage

```powershell
# just print the command (default)
.\strata-speed.ps1

# run it
.\strata-speed.ps1 -Run
```

Default port **18099**. `strata-speed.ps1` and friends **refuse** to start if
the port is already in use.

## OpenCode

All local OpenCode providers point at the **auto-switch router** at
`http://127.0.0.1:18095/v1` (`scripts/local_model_router.py`, backed up before
the change as `opencode.jsonc.bak-before-router-20261222`). Select any local
model in OpenCode and the router stops the running local server and starts the
matching backend via `choose-model.bat` before forwarding the request. No model
server is left running; the first request after a switch waits for that model
to load (about 15-75 s depending on the model). The router runs hidden
(`pythonw`, Startup shortcut `Local Model Router.lnk`; manual helper
`scripts/start-local-model-router.ps1`, log `logs/local-model-router.log`).
`logs/model-switch.log` records every switch from both sources (`bat` and
`router`): timestamp, option, description, OpenCode model ref, BEGIN/END,
exit code/status, duration, `serving_before` and `serving_after`; a single
`logs/model-perf-1s-YYYYMMDD.csv` gets one row per second from the always-on
`scripts/perf_logger.py` (GPU util/memory util, VRAM used/free MiB, power W,
temperature C, graphics/memory clocks, active profile/port/model). Both are
started automatically by the router and by `choose-model.bat`; `choose-model.bat
18` prints the last few lines of each. All switches are serialized by a
cross-process lock (`logs/.model-switch.lock`) shared by the router and
`choose-model.bat` (a manual bat start is no longer killed by a concurrent
OpenCode request), and `logs/active-model.json` records the active profile so
entries that share a backend model ID but differ in context/MTP (Swift
262K/524K, Muse 32K/262K, NemoChonk 128K/256K/MTP) are distinguished.
The provider config was first updated 2026-12-22 after T14 (Strata 0.2.37 /
engine 0.1.89, backup `opencode.jsonc.bak-before-t14-20261222`) and keeps the
global default model unchanged (`opencode-go/deepseek-v4.1-flash`).

### OpenCode picks per use case (updated 2026-12-22)

| Use case | OpenCode model | modelID / variant | Notes |
|---|---|---|---|
| Daily multi-agent, coding, chat/prose <=262K | `strata-qwen4/qwen4-swift-iq3s-262k` | config modelID `qwen4-swift-iq3s-262k` (backend `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`); default `#high`, quick `#off`, deepest `#xhigh` | Preferred daily driver: stable prefix/cache, tool calling and reasoning. T14 0.1.89: prefill 8,579 tok/s @128K, warm TTFT 1.67 s, 7/7 sweep tiers + needles PASS; decode is lower than 0.1.83 (gate 296.9 vs 328.5) |
| Structured JSON / JSON Schema / code bursts | `strata-qwen4/qwen4-iq4xs-262k` | `qwen4-35b-a3b-ud-iq4_xs`; use `#off` for speed | Base IQ4_XS + DFlash2: T14 0.1.89 128K 8,795.5 / 257.0 vs MTP 8,635.6 / 232.1 (+10.7% decode); 256K 7,900 / 230.0 (+4.7%, noise); less VRAM than MTP |
| **Fastest Qwen4, 64K ctx** | `strata-qwen4/qwen4-fast-64k` | config modelID `qwen4-fast-64k` (router option 21; backend `qwen4-35b-a3b-ud-iq4_xs`); default `#off` | UD-IQ4_XS + DFlash2 with `--max-context 65536` (all KV cells within `--kv-resident 65536`); fastest short-context chat/code setting; 64K decode not separately benchmarked |
| **Fastest Qwen4, 128K ctx** | `strata-qwen4/qwen4-fast-128k` | config modelID `qwen4-fast-128k` (router option 22; backend `qwen4-35b-a3b-ud-iq4_xs`); default `#off` | UD-IQ4_XS + DFlash2 with `--max-context 131072`; T14 128K measured 8,795.5 prefill / 257.0 decode (fastest matrix decode), VRAM load ~23.0 GiB |
| Quality-first / long-context <=262K | `strata-qwen4/qwen4-gsq4ks-262k` | `qwen4-35b-a3b-gsq-rco-q4_k_s`; default `#high`, `#off` for throughput | All 10,240 experts resident; T5 six-problem high/xhigh 6/6, needle 4/4; T14 0.1.89 DFlash2 128K 8,284.7 / 240.8, 256K 7,312.4 / 222.4; VRAM 22.5-22.7 GiB post-run |
| Prefill-heavy legacy / Q4_K_XL | `strata-qwen4/qwen4-q4kxl-262k` | `qwen4-35b-a3b-ud-q4_k_xl`; `#high`/`#off` | On 0.1.89 DFlash2 beats MTP by +22.8% decode @128K (6,529.7 / 208.3) but GSQ-RCO-Q4_K_S is faster and uses less VRAM; keep only when Q4_K_XL is required |
| Hard reasoning (thinking ON) | `strata-qwen4/qwen4-swift-iq3s-262k` | default `#high`, `#xhigh` for hardest | Swift measured 6/6, 1,399 reasoning tokens vs 1,732 base in the Swift benchmark; one six-problem suite is not general quality proof |
| 384K-512K long context / retrieval | `strata-qwen4/qwen4-swift-iq3s-524k` | config modelID `qwen4-swift-iq3s-524k` (backend `qwen4-35b-a3b-ukisai-gsq-rco-iq3_s`, router option 2: `-MaxContext 524288` server) | Feasibility only, outside documented reasoning envelope; engine warns past trained 262,144 without rope scaling |
| Vision / screenshot QA | `strata-qwen4/qwen4-swift-iq3s-262k` with image attachment | same as daily | T14 eval/sweep ran with vision on; visual QA not repeated on 0.1.89; VRAM peak 20.3 GiB in the 256K sweep |
| Multi-agent concurrency | one active request (sequential) on Swift | same as daily | Concurrency has not been benchmarked on 0.1.89; do not assume parallel subagents scale until T11 is run |
| Basalt prefill fallback (optional, :18098) | `basalt-qwen4/qwen4-basalt-coding` / `qwen4-basalt-fast` | `Qwen4-35B-A3B` (RadixArk NVFP4 pack) | Separate engine, whole GPU; v0.3.12 measured in T6 (v0.3.16 not yet tested) |

Manual server launch is no longer required for OpenCode: the router starts the
matching backend on demand (one model at a time on the single GPU; switching
stops the old server first). The manual launchers remain available through
`choose-model.bat` (options 1-22, including **21 fastest 64K** and **22 fastest
128K**) and the `scripts/swift/` helpers: Swift 262K/524K, IQ4_XS+DFlash2,
GSQ-RCO-Q4_K_S+DFlash2, Q4_K_XL+DFlash2, Basalt v0.3.12, Muse presets,
NemoChonk profiles and Loyal 6GB. Config keys in `scripts/config.local.json`
point at Control 0.1.89 and engine 0.1.89; older 0.1.83 base configs remain for
rollback. For GSQ-RCO-Q4_K_S the local derived config
`logs/configs/base-gsq4ks-0.1.89.json` now points `--ple-gguf` at
`D:\StrataData\models\qwen4-35b-a3b\Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf`
(the old `C:\StrataModels\models\qwen4-35b-a3b\...` copy was missing, which
made option 4 fail with `cannot open ...UD-Q6_K_XL...`). Fastest 64K/128K
configs are `logs/configs/base-fast-64k-0.1.89.json` and
`base-fast-128k-0.1.89.json` (UD-IQ4_XS + DFlash2, `--max-context` 65536 /
131072, `--kv-resident 65536`).

### Model entries in `opencode.jsonc`

Each local provider still lists the same model keys, now with `baseURL`
`http://127.0.0.1:18095/v1` and unique `modelID` values per server profile
(duplicate IDs were split so the router can distinguish e.g. Muse 32K vs 262K,
NemoChonk 128K/256K/MTP, Swift 262K vs 524K; the router rewrites to the real
backend model ID/alias):

```jsonc
"strata-qwen4": {
  "name": "Strata | Qwen4 + Swift (fixed :18099)",
  "package": "@opencode/ai/providers/openai-compatible",
  "settings": { "baseURL": "http://127.0.0.1:18095/v1", "apiKey": "local" },
  "models": {
    "qwen4-iq4xs-262k":        { "modelID": "qwen4-35b-a3b-ud-iq4_xs", ... },
    "qwen4-q4kxl-262k":        { "modelID": "qwen4-35b-a3b-ud-q4_k_xl", ... },
    "qwen4-gsq4ks-262k":       { "modelID": "qwen4-35b-a3b-gsq-rco-q4_k_s", ... },
    "qwen4-fast-64k":          { "modelID": "qwen4-fast-64k", ... },
    "qwen4-fast-128k":         { "modelID": "qwen4-fast-128k", ... },
    "qwen4-swift-iq3s-262k":   { "modelID": "qwen4-swift-iq3s-262k", ... },
    "qwen4-swift-iq3s-524k":   { "modelID": "qwen4-swift-iq3s-524k", ... }
  }
}
```

Other local providers use the same router URL: `strata-muse` (`muse-q4kxl-32k`,
`muse-q4kxl-262k`, `muse-q5kxl-32k`, `muse-q5kxl-131k`), `basalt-qwen4`
(`qwen4-basalt-coding`, `qwen4-basalt-fast`), `strata-nemochonk`
(`nemochonk-compact-128k`, `nemochonk-compact-256k`,
`nemochonk-compact-256k-mtp`), `llamacpp-nemochonk`
(`nemochonk-nano-95b-a7b-ud-q8_k_xl`) and `llamacpp-loyal` (`loyal-6gb`).
Non-local providers (OpenRouter, larprouter, opencode-go, etc.) are untouched.

Validation on 2026-12-22: `opencode debug config` exit 0, `opencode models`
lists all 18 local entries including `qwen4-fast-64k` and `qwen4-fast-128k`
(measured fastest IQ4_XS+DFlash2 at 64K/128K), `opencode reload` prints
`Configuration reloaded`;
live `opencode run` via the router auto-switched between Swift 262K -> GSQ
`#off` -> Basalt -> Muse 32K -> Swift 524K -> NemoChonk 256K-MTP `#greedy` ->
Loyal and returned `OK` each time (no manual server start). Direct smoke
without router also returned `OK` for Swift `#off`, IQ4_XS `#off` and GSQ
`#off` on engine 0.1.89.

### Basalt-RTX40 (optional, port 18098)

Besides Strata, Basalt is available as a second provider:

- **OpenCode**: `basalt-qwen4/qwen4-basalt-coding` (effort high, DFlash 2) and
  `basalt-qwen4/qwen4-basalt-fast` (thinking off).
- **DSH desktop**: provider `basalt-qwen4`, model `Qwen4-35B-A3B`.

OpenCode now reaches Basalt through the auto-switch router (`:18095`), so
selecting a Basalt model stops Strata/Muse/NemoChonk/Loyal and starts Basalt
automatically. Manual engine switching remains available as a fallback:

```powershell
D:\basalt-rtx40\switch-basalt.ps1                  # Strata stops, Basalt v0.3.3 starts (legacy)
D:\Github\qwen3.8\Strata\switch-strata.ps1 q4kxl   # and the reverse
```

Basalt uses its own 46.2 GB NVFP4 `.basalt` pack (not GGUF); it suits large
prefill and structured coding output. For long prose chat, Strata stays faster.

### DSpine2 (upstream SGLang path - no launcher here)

DSpine2 for Qwen4 is supported only through SGLang 1.0.0 + `sglang-dspine`; it
has no launcher or profile in this repo. Only the read-only probe
([`../scripts/probe-dspine.ps1`](../scripts/probe-dspine.ps1)) and benchmark
client ([`../scripts/bench-dspine.py`](../scripts/bench-dspine.py)) are
included. Status, upstream numbers and the 24 GB blocker:
[`engines/dspine.md`](engines/dspine.md). PolyStrata is measured in Phase 1
but not promoted and has no launcher/profile here
([`engines/polystrata.md`](engines/polystrata.md); plan:
[`polystrata-plan.md`](polystrata-plan.md)).

### Controlling thinking from OpenCode

Yes — through `variants`, each sending `reasoning_effort` in the body:

```
strata-qwen4/qwen4-swift-iq3s-262k#off     -> thinking off (quick replies)
strata-qwen4/qwen4-swift-iq3s-262k#high    -> default
strata-qwen4/qwen4-swift-iq3s-262k#xhigh   -> deepest reasoning
```

Pick it in a session with `/models`, or per run:

```powershell
opencode run --standalone --auto -m strata-qwen4/qwen4-swift-iq3s-262k#xhigh "explain this repo's architecture"
```

A variant that does not exist is rejected: `Variant unavailable for ...: nope`.

Note from the OpenCode docs: the root `model` field does **not** store a
variant, so a variant has to be chosen per session, per agent or per command —
not in the global `"model"`.

`reasoning_effort` is the correct field name for Strata (tested: `off` lowers
the output from 98 to 8 tokens). For llama.cpp the field is different
(`chat_template_kwargs.enable_thinking`), but that path is no longer used.

## Important notes

1. **Thinking can burn the whole quota.** Strata warns with
   `the reply reached max tokens while still thinking`. Set
   `reasoning_budget_tokens` in the request or in `strata-<model>.json`, or
   use `--effort off` (the `speed` preset).
2. **256K is still at the edge** on 24 GB. If the `balanced` preset fails to
   start or decodes below 100 tok/s, drop to `--context 196608`.
3. **512K is outside the model's design.** Qwen limits reasoning to 262K +
   131K answer.
4. **Unused artifact:** `strata-mtp\mtp-Qwen4-35B-A3B-Q8_0.gguf` (1.9 GB)
   is not used by 0.2.27 — safe to delete.

---

## 2026-12-07 update — display on the iGPU, more VRAM free

System change: the display moved to the **Intel UHD 770 (iGPU)** and the RAM
(4x32 GB) now runs at **5200 MT/s**. The RTX 4090 sits idle with **24,138 MiB
free** (only ~426 MiB used by the driver), so the desktop no longer eats VRAM.

Applied to every Strata preset:

| Parameter | Before | Now |
|---|---|---|
| `--vram-reserve-mib` | 1024 | **512** |
| `--kv-resident` | 32768 | **65536** |

`strata install` has no `--kv-resident` flag, so the installed config is
patched with:

```powershell
.\scripts\tune-serving-config.ps1 -Config <path-to-strata-qwen4-*.json>
```

That script writes a `.bak-vram-tune` backup, patches `args` + `args_written`,
then re-parses to make sure the server can still read it.

Measured result (UD-IQ4_XS, 262144 ctx, kv int8, MTP on):

| Metric | Value |
|---|---|
| VRAM used / free | 22.1 GB / 2.0 GB |
| Prefill @120,872 tokens | 6,939 tok/s |
| Decode @120,872 tokens (579 output tokens) | 239.6 tok/s |
| KV streaming | 95.97% block read hit in VRAM (561 MiB from RAM) |
| Retrieval in the middle of 120K | correct |

Note: DDR5-5200 mostly helps **Q4_K_XL** (experts in RAM), but the path is
still PCIe — the engine probe recorded **20.2 GB/s** host->device, far below
RAM bandwidth. For IQ4_XS the effect is small because the weights are already
fully resident in VRAM.

### About RAM speed in the old report

Reports before 2026-12-07 only recorded "128 GB RAM", **not** its clock. If
old runs were at 4000 MT/s, that is undocumented.

| | DDR5-4000 | DDR5-5200 |
|---|---|---|
| Theoretical peak (dual-channel) | 64 GB/s | 83.2 GB/s |
| Difference | — | **+30%** |

Current configuration: 4x32 GB Corsair CMK64GX5M2B5200C40, 2 DIMMs per channel,
measured **46.3 GB/s** (numpy triad, single-thread).

What is actually affected: Q4_K_XL prefill/decode when experts are read from
RAM, and KV streaming when the context exceeds `--kv-resident`. For IQ4_XS
(weights fully in VRAM) the effect is small.

Important: the 2026-12-07 retest changed **four variables at once** (RAM 5200,
display to iGPU, reserve 512, kv-resident 65536) plus vision on. So the number
differences in this report **must not** be attributed to RAM alone. Isolating
them would need the same cell run again after dropping RAM to 4000 in the BIOS
(not possible from the OS).
