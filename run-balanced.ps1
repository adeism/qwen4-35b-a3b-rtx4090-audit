# ============================================================================
#  run-balanced.ps1 - balanced point, 256K, llama.cpp engine
#
#  HISTORY: the first version of this profile used UD-IQ4_XS and FAILED. At
#  256K, IQ4_XS must be fully resident (19.2 GB) + KV 3.4 GB + compute, leaving
#  only ~456 MiB VRAM and prefill collapsed to 277-320 tok/s.
#
#  This version uses UD-Q4_K_XL with experts in host RAM:
#
#      --cpu-moe                 experts -> pinned host RAM (CUDA_Host)
#      --moe-cache-mib 11000     expert cache in VRAM (MUST be explicit!)
#
#  Why explicit: with --cpu-moe, '--moe-cache-mib auto' allocates ZERO cache.
#  Measured: only 7,096 MiB used, 13,902 MiB VRAM idle, decode 54.7 tok/s.
#  After making it explicit, cache becomes 11,995 MiB (57% experts resident)
#  and 128K decode rises 43.4 -> 89.1 tok/s.
#
#  Measured on this machine (248,041 tokens filled):
#      prefill 1,754 tok/s | decode 61.3 tok/s | VRAM 23,167 MiB
#
#  Note: Q4_K_XL prefill is only ~1,750 tok/s because experts go over PCIe.
#  If prefill matters more than Q4_K_XL quality, use Strata:
#      .\strata-balanced.ps1
#  which measured 6,250 tok/s prefill / 110.3 tok/s decode at 233,814 tokens.
#
#  Dry run by default. Add -Run to actually start the server.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 256k `
    -Quant q4kxl `
    -KV q8_0 `
    -Ubatch 2048 `
    -CtxCheckpoints 8 `
    -CacheRamMiB 24576 `
    -CpuMoe `
    -MoeCacheMiB 11000 `
    -SpecType draft-mtp `
    -SpecDraftNMax 2 `
    -Port 18936 `
    @args
