<#
  strata-profile.ps1 - build (and optionally run) a Strata profile for
  Qwen4-35B-A3B on this machine.

  Dry-run by default: prints the exact command and exits. Add -Run to apply and
  start. Refuses to start if the port is already listening.

  Only flags that exist in `strata install --help` (terminal 0.2.27) are used:
    --family qwen4-35b-a3b  --model  --gguf-dir  --context  --kv  --ple
    --effort  --thinking  --mtp  --port  --vram-reserve-mib  --parallel
    --vision  --yes  --no-start

  Note: --expert-skip is Ling-only and is deliberately NOT used here.
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('speed', 'balanced', 'quality')][string]$Preset,
    [int]$Port = 18099,
    [switch]$NoStart,
    [switch]$NoVision,
    [string]$StrataCmd = '',
    [string]$SnapshotDir = '',
    [switch]$Run
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'config-resolve.ps1')

$Strata = Resolve-Qwen4ConfigString -HasCli ($PSBoundParameters.ContainsKey('StrataCmd')) -CliValue $StrataCmd `
    -EnvName 'STRATA_CMD' -ConfigKey 'strata_cmd' -ParamName 'StrataCmd' -ExampleKey 'strata_cmd'
$Snap = Resolve-Qwen4ConfigString -HasCli ($PSBoundParameters.ContainsKey('SnapshotDir')) -CliValue $SnapshotDir `
    -EnvName 'QWEN4_HF_SNAPSHOT' -ConfigKey 'hf_snapshot_dir' -ParamName 'SnapshotDir' -ExampleKey 'hf_snapshot_dir'
$GgufDirs = @{
    'UD-Q4_K_XL' = Join-Path $Snap 'UD-Q4_K_XL'
    'UD-IQ4_XS'  = Join-Path $Snap 'UD-IQ4_XS'
}

# Measured on this box (Strata 0.2.27 / q4-lite 0.1.74, cold prefix,
# decode from two-point differencing, MTP off):
#   UD-Q4_K_XL : 24,451 tok -> 6,150 prefill / 188.3 decode ; 91,282 -> 6,657 / 141.5
#   UD-IQ4_XS  : 24,446 tok -> 5,786 prefill / 228.4 decode
# 2026-12-07: display moved to the Intel iGPU and RAM runs at 5200 MT/s, so the
# RTX no longer carries the desktop. All presets now reserve 512 MiB, and the
# serving config should carry --kv-resident 65536 (see scripts/tune-serving-config.ps1:
# `strata install` has no flag for it). Measured UD-IQ4_XS 262144 ctx: 22.1 GB VRAM
# used, 2.0 GB free, 6.9k tok/s prefill + ~239 tok/s decode at 120k context.
$Profiles = @{
    speed = @{
        Model   = 'UD-IQ4_XS';  Context = 131072; KV = 'int8'
        Ple     = 'q4';         Effort  = 'off';  Mtp = 'on'
        Reserve = 512;          Parallel = 2
        Why     = 'smallest fully VRAM-resident quant + thinking off + MTP'
    }
    balanced = @{
        Model   = 'UD-IQ4_XS';  Context = 262144; KV = 'int8'
        Ple     = 'q4';         Effort  = 'high'; Mtp = 'on'
        Reserve = 512;          Parallel = 1
        Why     = '256K within Qwen reasoning budget + default thinking'
    }
    quality = @{
        Model   = 'UD-Q4_K_XL'; Context = 262144; KV = 'int8'
        Ple     = 'q4';         Effort  = 'xhigh'; Mtp = 'on'
        Reserve = 512;          Parallel = 1
        Why     = '256K proven to fit (233,809 tokens): 4.7k prefill / 153 tok/s'
    }
}

$p = $Profiles[$Preset]
$args = @(
    'install',
    '--family', 'qwen4-35b-a3b',
    '--model', $p.Model,
    '--gguf-dir', $GgufDirs[$p.Model],
    '--context', "$($p.Context)",
    '--kv', $p.KV,
    '--ple', $p.Ple,
    '--effort', $p.Effort,
    '--mtp', $p.Mtp,
    '--parallel', "$($p.Parallel)",
    '--vram-reserve-mib', "$($p.Reserve)",
    # Vision is ON by default: measured at +71 MiB VRAM and ~1-3% (inside noise)
    # for text, and 4/4 correct on a test image. Use -NoVision to save the memory.
    '--vision', $(if ($NoVision) { 'no' } else { 'yes' }),
    '--port', "$Port",
    '--yes'
)
if ($NoStart) { $args += '--no-start' }

$freeMiB = [int](& nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | Select-Object -First 1)
$inUse = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue

Write-Host ''
Write-Host "Strata preset : $Preset" -ForegroundColor Cyan
Write-Host "Model         : $($p.Model)"
Write-Host "Context       : $('{0:N0}' -f $p.Context) tokens   KV: $($p.KV)   PLE: $($p.Ple)"
Write-Host "Effort        : $($p.Effort)   MTP: $($p.Mtp)   parallel: $($p.Parallel)"
Write-Host "Port          : $Port"
Write-Host "Free VRAM now : $('{0:N0}' -f $freeMiB) MiB"
Write-Host "Rationale     : $($p.Why)"
Write-Host ''

if ($inUse) {
    if ($Run) {
        Write-Host "Port $Port already in use (pid $($inUse[0].OwningProcess)). Refusing." -ForegroundColor Red
        exit 1
    }
    Write-Host "Port $Port in use (pid $($inUse[0].OwningProcess)) - fine for a dry run." -ForegroundColor Yellow
}
if ($freeMiB -lt 8000) { Write-Host "Only $freeMiB MiB free - stop the other server first." -ForegroundColor Yellow }

Write-Host '--- command ---' -ForegroundColor Yellow
Write-Host ("`"{0}`" {1}" -f $Strata, ($args -join ' '))
Write-Host ''

if (-not $Run) {
    Write-Host 'DRY RUN: nothing started. Re-run with -Run.' -ForegroundColor Yellow
    exit 0
}

& $Strata @args
