# ============================================================================
#  run-128k.ps1 - daily-driver profile, 128K context, single stream.
#
#  Measured on this machine with this exact shape:
#    120,036-token prefill: 2,235 tok/s, full prompt processed (no cache reuse)
#    decode at 120K filled : 86.6 tok/s
#    peak VRAM             : 23,834 MiB of 24,563 MiB
#    peak RAM used         : ~99.2 GB of 128 GB
#    OOM / eviction        : none, truncated = 0
#
#  Why Q4_K_XL and f16 KV:
#    * Q4_K_XL is the quality reference quant and is already on disk.
#    * At 128K the f16 KV cache costs 3.2 GB and still leaves ~67% of the
#      routed experts cached in VRAM, so f16 is affordable here.
#    * q8_0 KV would buy ~1.3 GB more expert residency (+~7 points). Add
#      -KV q8_0 if you prefer slightly faster decode over bit-exact KV.
#
#  Dry run by default. Append -Run to actually start the server.
#  Stop the server that is already running first - this script will not do it.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 128k `
    -Quant q4kxl `
    -KV f16 `
    -Ubatch 2048 `
    -CtxCheckpoints 26 `
    -Port 18936 `
    @args
