<#
  stop_deepseek_v41.ps1 - stop the llama-server started by
  start_deepseek_v41.ps1 for one label, then wait for the port to clear and
  VRAM to return to desktop idle.

  Verifies the PID file points at llama-server.exe with the DeepSeek model
  path before stopping it; never touches unrelated processes.
#>
param(
    [string]$Label = 'deepseek-v41-iq3xxs-32k',
    [int]$Port = 18097,
    [string]$OutDir = '',
    [int]$IdleMaxMiB = 2500,
    [int]$WaitSeconds = 60
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not $OutDir) { $OutDir = Join-Path $Root 'logs\deepseek' }
$OutDir = (Resolve-Path $OutDir).Path
$pidPath = Join-Path $OutDir "$Label.pid"
$launchPath = Join-Path $OutDir "$Label-launch.json"
if (-not (Test-Path $pidPath)) { throw "Missing PID file: $pidPath" }
$serverPid = [int](Get-Content $pidPath -Raw).Trim()
$proc = Get-CimInstance Win32_Process -Filter "ProcessId=$serverPid" -ErrorAction SilentlyContinue
if (-not $proc) {
    Write-Host "PID $serverPid is not running; nothing to stop." -ForegroundColor Yellow
    Remove-Item $pidPath -ErrorAction SilentlyContinue
    exit 0
}
if ($proc.Name -ne 'llama-server.exe') {
    throw "PID $serverPid is $($proc.Name), not llama-server.exe; refusing to stop."
}
if ($proc.CommandLine -notmatch 'DeepSeek-V4\.1-Flash-1214') {
    throw "PID $serverPid command line does not mention DeepSeek-V4.1-Flash-1214; refusing to stop."
}
Write-Host "Stopping llama-server pid=$serverPid ($($proc.Name))..." -ForegroundColor Cyan
Stop-Process -Id $serverPid -Force
$deadline = (Get-Date).AddSeconds($WaitSeconds)
$portBusy = $null
$vram = 99999
do {
    Start-Sleep -Seconds 2
    $portBusy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    $vram = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
} while ((Get-Date) -lt $deadline -and ($portBusy -or $vram -gt $IdleMaxMiB))
$alive = Get-Process -Id $serverPid -ErrorAction SilentlyContinue
if (-not $alive) { Remove-Item $pidPath -ErrorAction SilentlyContinue }
Write-Host ("stopped={0} port_busy={1} vram_used_mib={2}" -f (-not $alive), [bool]$portBusy, $vram) -ForegroundColor Green
