# ============================================================================
#  strata-quality.ps1 - maximum quality
#
#  UD-Q4_K_XL, 131,072 context, KV int8, MTP on, effort xhigh.
#
#  Measured on Strata with this quant (24,451 / 91,282 tokens):
#      prefill 6,150 / 6,657 tok/s | decode 188.3 / 141.5 tok/s
#  llama.cpp on Q4_K_XL gets only 95.8 / 86.6 tok/s, so Strata still wins
#  even while using the heavier quant.
#
#  Quality choices, and their cost:
#    - UD-Q4_K_XL  : KLD 0.0375 vs 0.0532 (IQ4_XS), top-1 93.20% vs 91.83%
#    - --effort xhigh : the model thinks the longest. Slowest, most thorough.
#    - KV int8     : equivalent to q8_0. fp16 does NOT fit: KV at 128K becomes
#                    ~6.4 GB and the 22.7 GB model already occupies VRAM.
#    - --ple q4    : the engram already present. q8 (21.8 GB download) lowers
#                    KLD by ~6% on Q4_K_XL if you want to download it later.
#
#  Dry run by default. Add -Run to actually run it.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\strata-profile.ps1') -Preset quality -Port 18099 @args
