# ============================================================================
#  run-quality.ps1 - MAXIMUM QUALITY profile that still fits (128K)
#
#  Two choices that raise quality, and their cost:
#
#  1. UD-Q4_K_XL quant, not IQ4_XS.
#     From Unsloth's table: mean KLD 0.0375 vs 0.0532
#                           top-1 agreement 93.20% vs 91.83%
#     Cost: weights do not fit in 24 GB, so ~20 GB of experts must cross PCIe.
#     Measured decode drops to 75-87 tok/s at 120K filled.
#
#  2. f16 KV cache, not q8_0.
#     f16 = bit-exact, no quantization on K/V. Costs 3.2 GB at 128K
#     (vs 1.9 GB for q8_0), which reduces the share of resident experts in VRAM.
#
#  MTP stays on: speculative decoding is lossless - every draft is verified
#  against the target model, so the output distribution does not change.
#
#  Measured (120K filled, f16 KV, MTP):
#      prefill ~1,879 tok/s | decode ~75.8 tok/s | VRAM ~23,388 MiB
#      resident experts ~74% of 20,928 MiB
#
#  If quality matters more than 128K context, lower the context and raise the
#  quant - but quants above Q4_K_XL (UD-Q5/Q6) are not on disk yet and
#  need a >1 GB download, so they are not used here.
#
#  Dry run by default. Add -Run to actually start the server.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 128k `
    -Quant q4kxl `
    -KV f16 `
    -Ubatch 2048 `
    -CtxCheckpoints 26 `
    -CacheRamMiB 16384 `
    -SpecType draft-mtp `
    -SpecDraftNMax 2 `
    -Port 18936 `
    @args
