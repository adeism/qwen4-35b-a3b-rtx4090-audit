# ============================================================================
#  run-256k.ps1 - 256K context, single stream.
#
#  Why q8_0 KV here:
#    At 256K an f16 KV cache costs 6.4 GB, which pushes the routed-expert
#    residency in VRAM down to ~52% and costs decode speed. q8_0 halves the
#    main KV cache to 3.2 GB and holds residency near ~64%, i.e. roughly the
#    same expert-residency as the proven 128K f16 profile.
#    (The sparse indexer cache stays f16 - it is not affected by -ctk/-ctv.)
#
#  Budget from measured b12966 buffers (see scripts/estimate.py):
#    dense weights 2,324 MiB + KV 3,840 MiB + compute 2,682 MiB
#    + RS 63 MiB + fit margin 1,024 MiB  ->  ~13.1 GB left for MoE cache.
#
#  Starts with --fit on, so if anything does not fit the engine trims the MoE
#  cache / context instead of driving the box into an OOM. Check the real
#  context afterwards with:  curl /props (look at default_generation_settings.n_ctx)
#
#  Dry run by default. Append -Run to actually start the server.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 256k `
    -Quant q4kxl `
    -KV q8_0 `
    -Ubatch 2048 `
    -CtxCheckpoints 8 `
    -CacheRamMiB 24576 `
    -Port 18936 `
    @args
