# ============================================================================
#  run-codebase.ps1 - profile for UNDERSTANDING A CODEBASE (64K - 262K)
#
#  Codebase workload differs from chat: one large prompt containing many files,
#  followed by a relatively short answer. This means PRE-FILL dominates.
#  Measured on this machine:
#      llama.cpp IQ4_XS : prefill 7,083 tok/s  (110K prompt -> ~16 seconds)
#      Strata    IQ4_XS : prefill 5,786 tok/s  (110K prompt -> ~20 seconds)
#  So for reading a repo, llama.cpp is ~20% faster on large prompts,
#  even though Strata is faster during long generation.
#
#  Automatic mapping (can be overridden with -Engine / -Prefer):
#    64K - 128K : llama.cpp, IQ4_XS q8_0. All weights in VRAM, fastest prefill.
#                 -Prefer quality -> Q4_K_XL + f16 KV (still fits).
#    192K       : llama.cpp, Q4_K_XL q8_0. Strata has no 192K preset, and
#                 IQ4_XS in llama.cpp is no longer comfortable (thin VRAM margin).
#    256K       : Strata IQ4_XS (VRAM overhead ~2.6 GB lower) for
#                 speed; -Prefer quality -> llama.cpp Q4_K_XL (experts
#                 cached in host, still fits at 256K).
#
#  --cache-ram 32768 + --cache-reuse 256 are specific to this profile: when
#  asking about the same repo repeatedly, the large prefix is reused so the
#  next prefill is nearly free.
#
#  Examples:
#      .\run-codebase.ps1 -Kb 128
#      .\run-codebase.ps1 -Kb 128 -Prefer quality -Run
#      .\run-codebase.ps1 -Kb 256 -Run
# ============================================================================
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('64', '96', '128', '192', '256')][string]$Kb,
    [ValidateSet('auto', 'llama', 'strata')][string]$Engine = 'auto',
    [ValidateSet('speed', 'quality')][string]$Prefer = 'speed',
    [int]$Port = 18936,
    [switch]$Run
)

$ErrorActionPreference = 'Stop'
$ctx = [int]$Kb * 1024

# --- engine + model decision ---------------------------------------------
$why = @()
if ($Engine -eq 'auto') {
    if ($ctx -ge 262144) {
        $Engine = if ($Prefer -eq 'quality') { 'llama' } else { 'strata' }
        $why += '256K: Strata IQ4_XS has ~2.6 GB lower VRAM overhead'
    } else {
        $Engine = 'llama'
        $why += 'llama.cpp prefill is faster, and that dominates when reading a repo'
    }
}

if ($Engine -eq 'strata' -and $ctx -ne 131072 -and $ctx -ne 262144) {
    Write-Host "Strata only has 128K and 256K presets; $Kb K is not available." -ForegroundColor Yellow
    Write-Host "Use -Kb 128 or -Kb 256, or -Engine llama for $Kb K." -ForegroundColor Yellow
    exit 1
}

if ($Engine -eq 'strata') {
    $quant = 'iq4xs'; $kv = 'q8_0'
} elseif ($Prefer -eq 'quality' -and $ctx -le 131072) {
    $quant = 'q4kxl'; $kv = 'f16'
    $why += 'Q4_K_XL + f16 KV because quality was requested and it still fits'
} elseif ($ctx -ge 196608) {
    $quant = 'q4kxl'; $kv = 'q8_0'
    $why += 'Q4_K_XL: experts cached in host, the only one that fits at >=192K'
} else {
    $quant = 'iq4xs'; $kv = 'q8_0'
}

$kvKiB = if ($kv -eq 'f16') { 25 } else { 15 }
$kvMiB = [int]($ctx * $kvKiB / 1024)

Write-Host ''
Write-Host "Codebase preset : $Kb K  ($('{0:N0}' -f $ctx) tokens)" -ForegroundColor Cyan
Write-Host "Engine          : $Engine"
Write-Host "Model           : $($quant.ToUpper())   KV: $kv  (~$('{0:N0}' -f $kvMiB) MiB)"
Write-Host "Port            : $Port"
Write-Host "Rationale       : $($why -join '; ')"
Write-Host ''

# --- dispatch -------------------------------------------------------------
if ($Engine -eq 'strata') {
    $p = @{
        Preset = $(if ($ctx -ge 262144) { 'balanced' } else { 'speed' })
        Port   = $Port
    }
    if ($Run) { $p.Run = $true }
    & (Join-Path $PSScriptRoot 'scripts\strata-profile.ps1') @p
} else {
    $p = @{
        Profile        = $(if ($ctx -ge 196608) { '256k' } else { '128k' })
        Quant          = $quant
        KV             = $kv
        # ubatch matters for VRAM here, measured:
        #   IQ4_XS  (all weights resident) : ubatch 2048 leaves ~300 MiB free at
        #           128K and prefill drops 7,083 -> 2,390 tok/s; 1024 keeps ~1.9 GB.
        #   Q4_K_XL (experts in host)      : ubatch 2048 is faster (1,879 vs 1,036),
        #           because the moe-cache absorbs the extra compute buffer.
        Ubatch         = $(if ($quant -eq 'iq4xs') { 1024 } else { 2048 })
        CtxCheckpoints = 8
        CacheRamMiB    = 32768
        CacheReuse     = 256
        SpecType       = 'draft-mtp'
        SpecDraftNMax  = 2
        Port           = $Port
    }
    if ($ctx -ne 131072 -and $ctx -ne 262144) { $p.Ctx = $ctx }
    # Q4_K_XL must keep its experts in host RAM; otherwise --fit packs the whole
    # model on the GPU and prefill collapses (measured 68.9 tok/s at 192K).
    # The cache size must ALSO be explicit: with --cpu-moe, 'auto' allocated
    # nothing and left 13.9 GB of VRAM idle (decode 54.7 tok/s).
    if ($quant -eq 'q4kxl') {
        $p.CpuMoe = $true
        $p.MoeCacheMiB = switch ($ctx) {
            131072 { 12600 }
            196608 { 12800 }
            default { 11600 }   # 262144
        }
    }
    if ($Run) { $p.Run = $true }
    & (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') @p
}
