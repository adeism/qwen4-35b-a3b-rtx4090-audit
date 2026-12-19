# ============================================================================
#  strata-speed.ps1 - maximum speed (Qwen4-35B-A3B on Strata)
#
#  Measured on this machine, Strata q4-lite 0.1.74, UD-IQ4_XS, 131,072 context,
#  KV int8, MTP OFF, cold prefix:
#      prefill 5,786 tok/s | decode 228.4 tok/s
#
#  Compare with llama.cpp on IQ4_XS + MTP: 145-175 tok/s.
#  With MTP enabled on Strata, this figure will rise further.
#
#  What was chosen and why:
#    - UD-IQ4_XS : all weights fit in VRAM (21.2 GB used, 2.9 GB spare)
#    - --effort off : the model does not "think" first, answers directly
#    - --mtp on : draft layer; one-time download ~0.9 GB on first activation
#    - --context 131072 : mandatory 128K target
#
#  Note: --ple q8 (Q8_0 engram, slightly better quality) is NOT used here
#  because it downloads 21.8 GB. Default q4 uses the engram already present.
#
#  Dry run by default. Add -Run to actually run it.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\strata-profile.ps1') -Preset speed -Port 18099 @args
