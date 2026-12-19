# ============================================================================
#  strata-balanced.ps1 - balanced point
#
#  UD-IQ4_XS, 262,144 context, KV int8, MTP on, effort high (model default).
#
#  Why 256K: Qwen recommends a maximum of 262,144 tokens for reasoning, so this
#  is the ceiling that still matches the model design.
#
#  Honest warning: 256K on 24 GB is still at the edge. In llama.cpp this
#  combination FAILS (prefill collapses to 277-320 tok/s because only ~456 MiB
#  VRAM remains). In Strata the budget is roomier (IQ4_XS only 21.2 GB at
#  128K, 2.9 GB spare), but 256K adds ~1.7 GB KV so the spare becomes ~1.2 GB.
#  Therefore --vram-reserve-mib is raised to 1024 and parallel 1.
#
#  If start fails or decode falls below 100 tok/s, lower the context:
#      .\strata-balanced.ps1 -Run   ->   add  --context 196608
#
#  Dry run by default. Add -Run to actually run it.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\strata-profile.ps1') -Preset balanced -Port 18099 @args
