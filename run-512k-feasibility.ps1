# ============================================================================
#  run-512k-feasibility.ps1 - 512K context, FEASIBILITY ONLY, anti-OOM.
#
#  This is a test profile, not a daily driver. The model natively advertises
#  1,048,576 tokens, so 512K is architecturally legal; the question is purely
#  whether it fits beside the weights on 24 GB.
#
#  Context on why this is feasibility only: Qwen recommends at most 262,144
#  reasoning tokens plus 131,072 answer tokens, i.e. a useful ceiling near
#  393K. 512K is beyond the model's intended operating envelope; treat any
#  result here as an experiment, not a profile to run code with.
#
#  Anti-OOM design:
#    * q8_0 KV  -> main KV 5.0 GB + indexer 2.5 GB = ~7.7 GB at 512K
#      (f16 would be 12.8 GB and leave only ~20% of the experts in VRAM)
#    * ubatch 1024 instead of 2048 -> smaller compute buffer, more room for
#      the expert cache
#    * --ctx-checkpoints 4 -> each checkpoint snapshot is ~63 MiB/slot
#    * --fit-target 1536 -> a deliberately larger safety margin
#    * --fit on WITHOUT --fit-ctx -> if 512K truly does not fit, the engine
#      will clamp the context rather than OOM the machine. The real value is
#      printed by /props; if it is below 524288, 512K did not fit.
#
#  Expected outcome from measured budgets: ~9.3 GB of MoE cache (~45% of
#  routed experts resident), i.e. decode well below the 128K profile.
#
#  Dry run by default. Append -Run to actually start the server.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 512k `
    -Quant q4kxl `
    -KV q8_0 `
    -Ubatch 1024 `
    -CtxCheckpoints 4 `
    -CacheRamMiB 32768 `
    -FitTargetMiB 1536 `
    -Port 18936 `
    @args
