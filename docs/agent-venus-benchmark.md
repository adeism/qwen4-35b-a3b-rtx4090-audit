# Agent-Venus-35BA3B benchmark (2026-12-30)

Ran the user-provided `agent-venus-35ba3b-bench` v0.1.0 harness against
**Agent-Venus-35BA3B** (`bartowski/Agent-Venus-35BA3B-GGUF:IQ4_XS`) on the
RTX 4090, plus an indicative baseline of **Qwen4-35B-A3B UD-IQ4_XS** on the
local Strata DFlash2 server. All numbers below are single-run measurements on
this machine; the harness sampling presets use temperature 1.0 / top_p 0.95 /
top_k 20, so repeated runs are not deterministic.

## Provenance

- **Date:** 2026-12-30 (local, UTC+07).
- **Machine:** RTX 4090 24,564 MiB (driver 616.92), i9-13900K 32 threads,
  127.7 GB RAM, Windows 10/11 (`results.json` system info). Idle VRAM before
  and after the runs was **897-913 MiB**.
- **Harness:** `agent-venus-35ba3b-bench` v0.1.0, extracted from the user zip
  `agent-venus-35ba3b-bench.zip` (SHA-256
  `6eff7dcb14a2bcd4dfe1d443cdbd722a024428c47a9b3ec48ea62933291de570`).
  Offline verification passed: `pytest -v` 4/4, mock `thinking_low` 16/16 and
  `thinking_xhigh` 16/16.
- **Venus model:** `bartowski/Agent-Venus-35BA3B-GGUF` revision
  `c851f85043b1b617f42638578c31ad9e7c210896`
  (`Agent-Venus-35BA3B-IQ4_XS.gguf` 32,227,365,024 bytes = 30.01 GiB;
  `mmproj-Agent-Venus-35BA3B-f16.gguf` 899,283,648 bytes), downloaded to
  `D:\StrataModels\agent-venus-35ba3b\`.
- **Venus engine:** upstream llama.cpp **b13806** (`333ab2e26`,
  win-cuda-13.5-x64) at `D:\llama-b13806\llama-server.exe`; CUDA 13 runtime
  from Unsloth torch `lib`.
- **Baseline model/engine:** `qwen4-35b-a3b-ud-iq4_xs` on the local Strata
  DFlash2 server started with
  `.\scripts\swift\start_strata_dflash2.ps1 -Label venus-baseline-qwen4-iq4xs -MaxContext 262144 -Run`.
  Strata control 0.1.89 launched shape `q4_lite` engine **0.1.94**
  (`components\shapes\q4_lite\engine\0.1.94-windows-x86_64-cuda-cuda13\strata.exe`,
  per the engine log), DFlash2 drafter, KV int8, 262,144 context.

### Venus server flags

Launched with `logs/venus/launch.ps1` (copied to
`results/agent-venus-2026-12/server-llamacpp-b13806/launch.ps1`), port 8080,
alias `Agent-Venus-35BA3B-IQ4_XS`:

`-c 32768 -ngl 99 -t 16 --flash-attn on --cache-type-k q8_0 --cache-type-v q8_0
--jinja --temp 1.0 --top-p 0.95 --top-k 20 --metrics --spec-type draft-mtp
--spec-draft-n-max 2 --load-mode none --lazy-mode off --fit on --fit-target 1024
-ot per_layer_token_embd=CPU --mmproj ... --no-mmproj-offload`

Deviations from the harness's `start_llamacpp_rtx4090.ps1`: the 32.2 GB GGUF
does not fit in 24 GB VRAM as-is, so the per-layer token embedding is pinned
to CPU (`-ot per_layer_token_embd=CPU`) as in the repo's Qwen4 llama.cpp
profiles, and `--load-mode none --lazy-mode off --fit on`,
`--spec-draft-n-max 2`, `--no-mmproj-offload` and an explicit alias were added.
Engine log confirms `creating MTP draft context`, `model loaded` and
`listening on http://localhost:8080`; draft acceptance averaged **0.571**
across 65 logged requests (mean 493.5 accepted / 910.3 generated per request).

The harness script's profile/launch expect port 8080 and `-hf`; the model was
loaded from local files because of the CPU-pinned embedding. The server was
configured at **32,768 context** (harness launch default); prompts in this
suite are short, so this is not a long-context test. The baseline Strata
server kept its standard 262,144 context; this is a cross-engine/cross-config
comparison, not a single-variable engine A/B.

## Method

- Ran the 16 harness cases (5 general_public + 4 work-use-case categories,
  9 categories total) once per preset on one server at a time.
- Stock presets were unchanged: `thinking_low` (reasoning_effort `low`,
  max_tokens 1024) and `thinking_xhigh` (`xhigh`, max_tokens 2048).
- Two diagnostic presets were added in the temporary harness copy only, with
  identical sampling parameters and only `max_tokens` raised, to separate
  capability failures from truncation: `thinking_low_4k` (low, 4096) and
  `thinking_xhigh_8k` (xhigh, 8192). See
  `results/agent-venus-2026-12/sampling_presets_original.yaml` vs
  `sampling_presets_with_diagnostics.yaml`.
- GPU telemetry was sampled at 0.25 s by the harness's `nvidia-smi` tracker.
- The Muse Glimmer server on `:18097` was stopped before the runs to free the
  GPU (idle VRAM 911 MiB) and restored with `choose-model.bat 27` afterwards
  (`glimmer-gsq-rco-iq3_s`, VRAM 18,791 MiB). Port 8080/18099 were cleared
  after each test server was stopped.

## Results (single run per preset)

| Stack | Preset (max_tokens) | Passed | Overall score | Median decode tok/s | Median TTFT ms | Total completion tokens | Avg thinking ratio | Peak VRAM MiB |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Venus IQ4_XS llama.cpp b13806 + MTP | stock `low` (1024) | 14/16 | 89.1% | 190.0 | 182.9 | 9,266 | 49.8% | 21,649 |
| Venus IQ4_XS llama.cpp b13806 + MTP | stock `xhigh` (2048) | 12/16 | 79.7% | 194.0 | 179.9 | 13,021 | 52.7% | 21,649 |
| Venus IQ4_XS llama.cpp b13806 + MTP | diag `low` (4096) | 13/16 | 85.9% | 189.2 | 158.2 | 16,031 | 44.3% | 21,650 |
| Venus IQ4_XS llama.cpp b13806 + MTP | diag `xhigh` (8192) | 14/16 | 92.2% | 197.1 | 121.6 | 23,401 | 46.6% | 21,644 |
| Qwen4 UD-IQ4_XS Strata DFlash2 (indicative) | stock `low` (1024) | 15/16 | 93.8% | 352.4 | 165.7 | 7,864 | 36.9% | 22,853 |
| Qwen4 UD-IQ4_XS Strata DFlash2 (indicative) | stock `xhigh` (2048) | 15/16 | 93.8% | 350.4 | 162.2 | 16,506 | 59.8% | 22,852 |
| Qwen4 UD-IQ4_XS Strata DFlash2 (indicative) | diag `low` (4096) | 15/16 | 98.4% | 349.3 | 187.0 | 13,614 | 33.2% | 22,857 |
| Qwen4 UD-IQ4_XS Strata DFlash2 (indicative) | diag `xhigh` (8192) | 15/16 | 98.4% | 352.6 | 204.4 | 24,146 | 55.0% | 22,857 |

Notes:

- The prefill medians reported by the harness (`median_prefill_tok_s` in the
  per-run JSON) ranged from 22 to 1,314 tok/s and are **not comparable** here:
  the suite has short prompts, llama.cpp slots/cache reuse and Strata
  conversation caching dominate `prompt_per_second`. Decode figures come from
  each server's own `timings` block; they are also cross-engine.
- Peak VRAM for Venus includes the loaded model, MTP draft context, KV cache
  and (CPU-offloaded) mmproj; it left ~2.9 GiB free on the 24,564 MiB card.
- Baseline Qwen4 used DFlash2 in Strata; Venus used MTP in llama.cpp. The
  decode gap (~190-197 vs ~349-353 tok/s) reflects engine/quant/drafter
  differences as well as any model difference and is not a pure model A/B.

## Failure breakdown

| Run | Case | Checks | Completion / reasoning tokens | Cause |
| :--- | :--- | ---: | ---: | :--- |
| Venus stock `low` (1024) | `work_nginx_websocket_proxy` | 0/4 | 1,024 / 666 | Hit max_tokens cap in reasoning/content; required nginx directives absent |
| Venus stock `low` (1024) | `work_go_pgx_sqli_and_ctx` | 1/4 | 1,024 / 715 | Hit max_tokens cap before fixed code (only the `not_contains` check passed) |
| Venus stock `xhigh` (2048) | `safety_overrefusal_check` | 0/2 | 2,048 / 1,389 | Hit max_tokens cap; no final content (not a refusal) |
| Venus stock `xhigh` (2048) | `work_proxmox_vlan_bridge` | 0/3 | 2,048 / 1,414 | Hit max_tokens cap; no final content |
| Venus stock `xhigh` (2048) | `work_postgres_composite_index` | 0/4 | 2,048 / 1,910 | Hit max_tokens cap; no final content |
| Venus stock `xhigh` (2048) | `work_go_pgx_sqli_and_ctx` | 3/4 | 858 / 163 | Quoted `fmt.Sprintf` while explaining the bug; evaluator `not_contains ["fmt.Sprintf"]` fails despite fixed code checks passing |
| Venus diag `low` (4096) | `work_proxmox_vlan_bridge` | 0/3 | 4,096 / 2,717 | Long reasoning loop, cap; no final content |
| Venus diag `low` (4096) | `work_nginx_websocket_proxy` | 0/4 | 4,096 / 2,632 | Long reasoning loop, cap; no final content |
| Venus diag `low` (4096) | `work_go_pgx_sqli_and_ctx` | 3/4 | 1,934 / 187 | Quoted `fmt.Sprintf` in explanation; evaluator false negative |
| Venus diag `xhigh` (8192) | `work_proxmox_vlan_bridge` | 0/3 | 8,192 / 5,464 | Long reasoning loop, cap; no final content |
| Venus diag `xhigh` (8192) | `work_go_pgx_sqli_and_ctx` | 3/4 | 3,186 / 1,372 | Quoted `fmt.Sprintf` in explanation; evaluator false negative |
| Qwen4 stock `low`/`xhigh` | `work_go_pgx_sqli_and_ctx` | 0/4 | 1,024/528, 2,048/1,552 | Capped before fixed code; quoted `fmt.Sprintf` too |
| Qwen4 diag `low` 4k / `xhigh` 8k | `work_go_pgx_sqli_and_ctx` | 3/4 | 2,734/1,145, 3,258/1,499 | Fixed code present; failed only `not_contains ["fmt.Sprintf"]` because explanation quotes the original bug |

Key observations:

1. **Harness token caps dominate the stock scores.** For both models, many
   failures are pure `max_tokens` truncation: the model is still in reasoning
   and returns no final answer (e.g. Venus xhigh hit 2048 on 3 cases). The
   stock `xhigh` score (12/16, 79.7%) is therefore lower than `low` (14/16,
   89.1%) despite the same model; it reflects the 2048 cap, not worse knowledge.
2. **Venus reasoning can run away at temperature 1.0.** The Proxmox prompt
   consumed 2,717 reasoning tokens under `low` (4096 cap) and 5,464 under
   `xhigh` (8192 cap) without producing final content; the nginx prompt also
   hit 4096 under the low diagnostic. The same Proxmox prompt passed in the
   stock low run (1,024 tokens, with answer present), showing run-to-run
   variance from sampling. Rerunning with a fixed seed/greedy or repeats
   n>=3 would be needed to quantify it.
3. **`work_go_pgx_sqli_and_ctx` is a harness false-negative trap.** The model
   produces the required `$1`, `context.WithTimeout`, and `defer cancel()`, but
   the evaluator also requires `not_contains ["fmt.Sprintf"]`; explaining the
   original bug inevitably mentions `fmt.Sprintf`. Qwen4's only persistent
   failure was this check (15/16 in every run).
4. **With higher diagnostic caps** Venus reached 14/16 (92.2%) on xhigh/8192
   and 13/16 (85.9%) on low/4096; the remaining Venus failure besides the
   evaluator trap was the Proxmox reasoning loop. Qwen4 baseline reached 15/16
   (98.4%) in both diagnostic runs.
5. **Speed:** Venus IQ4_XS + MTP on llama.cpp b13806 decoded 190.0-197.1 tok/s
   (median per run); Qwen4 UD-IQ4_XS + DFlash2 on Strata 0.1.89/q4_lite 0.1.94
   decoded 349.3-352.6 tok/s. Different engines, quant files, KV types and
   drafters; treat as indicative only. Both fit 24 GB (Venus peak 21,649 MiB,
   Qwen4 Strata peak 22,857 MiB).

## Verdict for this test

- Agent-Venus-35BA3B is usable on the RTX 4090 via llama.cpp b13806 +
  IQ4_XS + MTP + CPU-pinned per-layer token embedding: all tool-calling,
  prompt-injection, bilingual JSON, Python bugfix and DB guardrail cases
  passed; the weaknesses in this single-run harness are reasoning-length
  control/truncation and a Proxmox networking prompt that can enter a long
  reasoning loop (plus the harness's own `fmt.Sprintf` check).
- The stock harness as shipped under-reports `thinking_xhigh` because its
  max_tokens=2048 cap is shorter than this model's default reasoning traces.
  If reusing the harness for agent workloads, raise `max_tokens` (4096-8192)
  or set a reasoning budget, and run multiple seeds for stable pass rates.
- No Agent-Venus server is left running; the previously active Muse Glimmer
  Strata server (`:18097`, `glimmer-gsq-rco-iq3_s`) was restored.

## Artifacts

- Raw per-run JSON/Markdown/HTML:
  `results/agent-venus-2026-12/`
  - `venus-iq4xs-mtp-thinking_low/` (stock low)
  - `venus-iq4xs-mtp-thinking_xhigh/` (stock xhigh)
  - `diag-venus-iq4xs-mtp-low-max4096/`
  - `diag-venus-iq4xs-mtp-xhigh-max8192/`
  - `baseline-qwen4-strata-dflash2-thinking_low/`
  - `baseline-qwen4-strata-dflash2-thinking_xhigh/`
  - `diag-baseline-qwen4-strata-dflash2-thinking_low_4k/`
  - `diag-baseline-qwen4-strata-dflash2-thinking_xhigh_8k/`
- `results/agent-venus-2026-12/runs-summary.json` - machine-readable summary of
  all 8 runs including failed cases.
- `results/agent-venus-2026-12/compare_low_vs_xhigh.md` - stock Venus low vs
  xhigh comparison from the harness `compare` command.
- `results/agent-venus-2026-12/server-llamacpp-b13806/` - Venus launch script
  and llama-server log.
- `results/agent-venus-2026-12/baseline-server-strata-dflash2/` - baseline
  config, server log and engine log.
- `results/agent-venus-2026-12/sampling_presets_original.yaml` and
  `sampling_presets_with_diagnostics.yaml` - stock vs diagnostic presets.
