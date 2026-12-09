<#
.SYNOPSIS
  Apply the 2026-12-07 VRAM headroom to a Strata run config.

.DESCRIPTION
  The display now runs on the Intel iGPU, so the RTX 4090 no longer carries the
  desktop (~1 GB back) and the box has 4x32 GB RAM at 5200 MT/s. Measured on
  this machine with UD-IQ4_XS at 262144 ctx: 22.1 GB VRAM used, 2.0 GB free,
  6.9k tok/s prefill and ~239 tok/s decode at 120k context.

  `strata install` has no --kv-resident flag, so a generated config keeps the
  installer default (32768). This script patches an existing config JSON:
    --kv-resident      32768 -> 65536   (twice as much KV stays in VRAM)
    --vram-reserve-mib 1024  -> 512     (desktop no longer uses the RTX)

  A backup (<config>.bak-vram-tune) is written first; the patched file is
  re-parsed with ConvertFrom-Json before the backup is kept.

.EXAMPLE
  .\scripts\tune-serving-config.ps1 -Config D:\Github\qwen3.8\Strata\strata-qwen4-35b-a3b-ud-iq4_xs.json
  .\scripts\tune-serving-config.ps1            # newest strata-qwen4-*.json next to this repo
#>
param(
    [string]$Config,
    [int]$KvResident = 65536,
    [int]$VramReserveMiB = 512,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

if (-not $Config) {
    $candidates = @(
        Get-ChildItem -Path $PSScriptRoot, (Split-Path $PSScriptRoot -Parent) -Filter 'strata-qwen4-*.json' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending
    )
    if (-not $candidates) { throw "No strata-qwen4-*.json found; pass -Config <path>." }
    $Config = $candidates[0].FullName
}
if (-not (Test-Path $Config)) { throw "Config not found: $Config" }

$cfg = Get-Content $Config -Raw | ConvertFrom-Json
if (-not $cfg.args) { throw "$Config has no 'args' array; not a Strata run config." }

function Set-Arg {
    param($Seq, [string]$Key, [string]$Value)
    for ($i = 0; $i -lt $Seq.Count - 1; $i++) {
        if ($Seq[$i] -eq $Key) { $Seq[$i + 1] = $Value; return $true }
    }
    return $false
}

$beforeKv = $cfg.args[[array]::IndexOf($cfg.args, '--kv-resident') + 1]
$beforeRs = $cfg.args[[array]::IndexOf($cfg.args, '--vram-reserve-mib') + 1]

Write-Host "Config        : $Config"
Write-Host "Before        : kv-resident=$beforeKv  vram-reserve=$beforeRs"
Write-Host "Target        : kv-resident=$KvResident  vram-reserve=$VramReserveMiB"

if ($DryRun) { Write-Host "DRY RUN - nothing written." -ForegroundColor Yellow; return }

$backup = "$Config.bak-vram-tune"
Copy-Item $Config $backup -Force

$null = Set-Arg $cfg.args '--kv-resident' "$KvResident"
$null = Set-Arg $cfg.args '--vram-reserve-mib' "$VramReserveMiB"
if ($cfg.args_written) {
    $null = Set-Arg $cfg.args_written '--kv-resident' "$KvResident"
    $null = Set-Arg $cfg.args_written '--vram-reserve-mib' "$VramReserveMiB"
}
if ($cfg.user_args) {
    $null = Set-Arg $cfg.user_args '--vram-reserve-mib' "$VramReserveMiB"
}

# Write and re-parse to be sure the server can still read it.
$cfg | ConvertTo-Json -Depth 20 | Set-Content $Config -Encoding utf8
$check = Get-Content $Config -Raw | ConvertFrom-Json
$afterKv = $check.args[[array]::IndexOf($check.args, '--kv-resident') + 1]
$afterRs = $check.args[[array]::IndexOf($check.args, '--vram-reserve-mib') + 1]
if ($afterKv -ne "$KvResident" -or $afterRs -ne "$VramReserveMiB") {
    Copy-Item $backup $Config -Force
    throw "Patch did not verify (kv=$afterKv reserve=$afterRs); rolled back from $backup"
}

Write-Host "After         : kv-resident=$afterKv  vram-reserve=$afterRs" -ForegroundColor Green
Write-Host "Backup        : $backup"
