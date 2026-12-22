<#
  start-local-model-router.ps1 - start, stop or inspect the local model router
  (127.0.0.1:18095). OpenCode local providers point at this router so a model
  switch in OpenCode stops the old local server and starts the matching one.

  Usage:
    .\scripts\start-local-model-router.ps1            start hidden if needed
    .\scripts\start-local-model-router.ps1 -Status    show process/health
    .\scripts\start-local-model-router.ps1 -Stop      stop the router
#>
param(
    [switch]$Stop,
    [switch]$Status
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Router   = Join-Path $PSScriptRoot 'local_model_router.py'
$PythonW  = Join-Path $env:LOCALAPPDATA 'Strata\components\control\0.1.89\python\pythonw.exe'
$LogDir   = Join-Path $RepoRoot 'logs'
$PidFile  = Join-Path $LogDir 'local-model-router.pid'
$Port     = 18095
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Get-RouterProcesses {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -eq 'pythonw.exe' -and $_.CommandLine -match 'local_model_router\.py' }
}

function Test-RouterHealth {
    try {
        $h = Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 2
        return ($h.status -eq 'ok')
    } catch { return $false }
}

if ($Stop) {
    $procs = @(Get-RouterProcesses)
    foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
    Remove-Item $PidFile -ErrorAction SilentlyContinue
    Write-Host ("Router stopped ({0} process(es))." -f $procs.Count)
    exit 0
}

if ($Status) {
    $procs = @(Get-RouterProcesses)
    $busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    Write-Host ("Router processes: {0}; listening on :{1}: {2}; health: {3}" -f $procs.Count, $Port, [bool]$busy, (Test-RouterHealth))
    if ($procs.Count) { Write-Host ("PIDs: " + (($procs | ForEach-Object { $_.ProcessId }) -join ', ')) }
    exit 0
}

if (Test-RouterHealth) {
    Write-Host "Local model router already running on http://127.0.0.1:$Port/v1"
    exit 0
}
if (-not (Test-Path $PythonW)) { throw "Missing pythonw: $PythonW" }
if (-not (Test-Path $Router)) { throw "Missing router: $Router" }
$p = Start-Process -FilePath $PythonW -ArgumentList @($Router) -WorkingDirectory $RepoRoot -PassThru -WindowStyle Hidden
$p.Id | Set-Content $PidFile -Encoding ascii
$ok = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 500
    if (Test-RouterHealth) { $ok = $true; break }
}
if (-not $ok) { throw "Local model router did not become healthy on :$Port (see logs\local-model-router.log)" }
Write-Host "Local model router READY pid=$($p.Id) on http://127.0.0.1:$Port/v1"
exit 0
