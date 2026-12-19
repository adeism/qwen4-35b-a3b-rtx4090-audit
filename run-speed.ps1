# ============================================================================
#  run-speed.ps1 - MAXIMUM SPEED profile (128K, single stream)
#
#  The basis: on an RTX 4090, a quant whose weights FIT in VRAM is far faster
#  than one whose experts must cross PCIe.
#      UD-Q4_K_XL  : 2,324 MiB on GPU + 20,673 MiB experts on host  -> 77 tok/s
#      UD-IQ4_XS   : 19,222 MiB ALL on GPU                         -> 119 tok/s
#  So the fastest profile uses IQ4_XS, not the largest quant.
#
#  Measured on this machine via the real chat API (110,056 tokens, MTP draft-mtp):
#      prefill 7,083 tok/s | decode 145.0 tok/s | 79 output tokens
#      MTP acceptance 0.800 (pos-0 1.000, pos-1 0.600)
#      document content test: 4/4 facts correct, including order of appearance
#
#  What makes it fast:
#    - IQ4_XS  : all weights resident in VRAM, zero expert streaming
#    - ubatch 1024 : compute buffer only 850 MiB. ubatch 2048 raises it to
#                ~1,590 MiB and leaves <400 MiB VRAM -> prefill can collapse
#    - -ot per_layer_token_embd=CPU : explicit engram on CPU, no VRAM contention
#    - q8_0 KV : 128K only 1.7 GB, half of f16
#    - MTP n-max 3 : 128K measured 251.6 tok/s (n2: 212.0; n4: 260.2), same VRAM
#                as n-max 2
#    - load-mode none : expert/host buffers become pinned CUDA_Host instead of
#                pageable CPU_Mapped (measured 61.3 -> 75.8 tok/s)
#
#  At 128K, --fit places everything correctly by itself (19,222 MiB on GPU,
#  333 MiB on host), so -ngl is deliberately NOT forced to keep --fit's
#  protection alive if the numbers ever change.
#
#  Trade-off: IQ4_XS is slightly below Q4_K_XL on KLD/top-1, but long-context
#  RULER 32K/64K/128K still reads 1.000 (on par with Q8_K_XL).
#
#  Dry run by default. Add -Run to actually start the server.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 128k `
    -Quant iq4xs `
    -KV q8_0 `
    -Ubatch 1024 `
    -CtxCheckpoints 8 `
    -CacheRamMiB 16384 `
    -SpecType draft-mtp `
    -SpecDraftNMax 3 `
    -Port 18936 `
    @args
