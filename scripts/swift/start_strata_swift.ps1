<#
  start_strata_swift.ps1 - start Swift Qwen4-35B-A3B (UkisAI-GSQ-RCO-IQ3_S)
  on Strata 0.1.83 with its in-file MTP draft layer for the swift-2026-12 suite.

  The base config written by setup.py is not modified. A derived config is
  written under logs\swift\<Label>.json with:
    - args --max-context <MaxContext> (and args_written --max-context)
    - drafting = "off", qwen4_mtp_mode = "on", qwen4_mtp_spec = 3 (MTP draft)
    - thinking = "on", reasoning_budget_tokens = 8192, strict_model = true
    - log = logs\swift\<Label>-engine.log, port = <Port>

  Dry run by default. Add -Run to start. Readiness requires the server log
  "ready:" line, the engine log draft-layer line, VRAM >= 15000 MiB, then a 2 s
  pause. Refuses to start when the port is already listening.
#>
param(
    [int]$Port = 18099,
    [int]$MaxContext = 262144,
    [string]$Label = 'swift-mtp-262k',
    [string]$BaseConfig = '',
    [string]$OutDir = '',
    [switch]$Run
)

$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path -Parent $PSScriptRoot) 'config-resolve.ps1')
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not $OutDir) { $OutDir = Join-Path $Root 'logs\swift' }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path

$BaseConfig = Resolve-Qwen4ConfigString -HasCli ($PSBoundParameters.ContainsKey('BaseConfig')) -CliValue $BaseConfig `
    -EnvName 'QWEN4_STRATA_SWIFT_CONFIG' -ConfigKey 'strata_swift_config' -ParamName 'BaseConfig' -ExampleKey 'strata_swift_config'
$Py     = Resolve-Qwen4ConfigString -EnvName 'STRATA_PYTHON' -ConfigKey 'strata_python' -ExampleKey 'strata_python'
$Server = Resolve-Qwen4ConfigString -EnvName 'STRATA_SERVER' -ConfigKey 'strata_server' -ExampleKey 'strata_server'
$SrvCwd = Resolve-Qwen4ConfigString -EnvName 'STRATA_TERMINAL_DIR' -ConfigKey 'strata_terminal_dir' -ExampleKey 'strata_terminal_dir'
foreach ($p in $Py, $Server, $BaseConfig) {
    if (-not (Test-Path $p)) { throw "Missing required file: $p" }
}

$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    if ($Run) { throw "Port $Port is already in use (pid $($busy[0].OwningProcess)); refusing to start." }
    Write-Host "Port $Port is already in use (pid $($busy[0].OwningProcess))." -ForegroundColor Yellow
}

function Set-Arg {
    param($Seq, [string]$Key, [string]$Value)
    for ($i = 0; $i -lt $Seq.Count - 1; $i++) {
        if ($Seq[$i] -eq $Key) { $Seq[$i + 1] = $Value; return }
    }
}

$cfg = Get-Content $BaseConfig -Raw | ConvertFrom-Json
Set-Arg $cfg.args '--max-context' "$MaxContext"
if ($cfg.args_written) { Set-Arg $cfg.args_written '--max-context' "$MaxContext" }
$cfg.cwd = $SrvCwd
$cfg.port = $Port
$cfg.drafting = 'off'
$cfg | Add-Member -NotePropertyName qwen4_mtp_mode -NotePropertyValue 'on' -Force
$cfg | Add-Member -NotePropertyName qwen4_mtp_spec -NotePropertyValue 3 -Force
$cfg | Add-Member -NotePropertyName thinking -NotePropertyValue 'on' -Force
$cfg | Add-Member -NotePropertyName reasoning_budget_tokens -NotePropertyValue 8192 -Force
$cfg | Add-Member -NotePropertyName strict_model -NotePropertyValue $true -Force

$cfgPath = Join-Path $OutDir "$Label.json"
$engineLog = Join-Path $OutDir "$Label-engine.log"
$serverLog = Join-Path $OutDir "$Label-server.log"
$serverErr = Join-Path $OutDir "$Label-server.err"
$cfg.log = $engineLog

Remove-Item $engineLog, $serverLog, $serverErr -ErrorAction SilentlyContinue
$cfg | ConvertTo-Json -Depth 20 | Set-Content $cfgPath -Encoding utf8

$cmdArgs = @($Server, '--engine', 'strata', '--config', $cfgPath, '--port', "$Port")
Write-Host "Strata Swift MTP server" -ForegroundColor Cyan
Write-Host "  label        : $Label"
Write-Host "  port         : $Port"
Write-Host "  max-context  : $MaxContext"
Write-Host "  model_name   : $($cfg.model_name)"
Write-Host "  config       : $cfgPath"
Write-Host "  server log   : $serverLog"
Write-Host "  engine log   : $engineLog"
Write-Host "  command      : $Py $($cmdArgs -join ' ')"

if (-not $Run) {
    Write-Host 'DRY RUN: nothing started. Re-run with -Run.' -ForegroundColor Yellow
    exit 0
}

$proc = Start-Process -FilePath $Py -ArgumentList $cmdArgs -WorkingDirectory $SrvCwd -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput $serverLog -RedirectStandardError $serverErr
$proc.Id | Set-Content (Join-Path $OutDir "$Label.pid") -Encoding ascii

$ready = $false
for ($i = 0; $i -lt 240; $i++) {
    Start-Sleep -Seconds 2
    if ($proc.HasExited) { break }
    $srvText = if (Test-Path $serverLog) { Get-Content $serverLog -Raw -ErrorAction SilentlyContinue } else { '' }
    $engText = if (Test-Path $engineLog) { Get-Content $engineLog -Raw -ErrorAction SilentlyContinue } else { '' }
    $lineOk = $srvText -match "ready: http://127\.0\.0\.1:$Port/v1"
    $draftOk = ($engText -match 'draft layer loaded') -or ($engText -match 'mtp-rt-blk40') -or ($engText -match 'strata mtp:')
    $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
    if ($lineOk -and $draftOk -and $used -ge 15000) { $ready = $true; break }
}
if (-not $ready) {
    Write-Host "Server did not become ready (pid $($proc.Id))." -ForegroundColor Red
    if (Test-Path $serverLog) { Get-Content $serverLog -Tail 25 | ForEach-Object { "srv| $_" } }
    if (Test-Path $serverErr) { Get-Content $serverErr -Tail 25 | ForEach-Object { "err| $_" } }
    if (Test-Path $engineLog) { Get-Content $engineLog -Tail 25 | ForEach-Object { "eng| $_" } }
    exit 1
}
Start-Sleep -Seconds 2
$used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
$free = [int](& nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | Select-Object -First 1)
Write-Host "READY pid=$($proc.Id) vram_used=$used MiB vram_free=$free MiB" -ForegroundColor Green
exit 0
