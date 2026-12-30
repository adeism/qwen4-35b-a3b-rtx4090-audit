<#
  T16 quality checks: UD-Q4_K_XL old revision vs Unsloth Dynamic v3.5 on
  Strata 0.2.47 / engine 0.1.99 (256K context config, DFlash2 arm, port 18099).

  Per variant: six-problem off/high/xhigh (2 reps each, budget 20000 for
  high/xhigh), JSON-schema 20-object check (2 reps), needle 4-fact at
  120K and 233K, greedy short and 233K long (temp 0, effort off).
#>
param(
    [string[]]$Variants = @('old', 'new'),
    [int]$Port = 18099
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$ResDir = Join-Path $Root 'results\qwen4-2026-12'
$LogDir = Join-Path $Root 'logs'
$CfgDir = Join-Path $LogDir 'configs'
$Ctrl = Join-Path $env:LOCALAPPDATA 'Strata\components\control\0.1.99'
$Py = Join-Path $Ctrl 'python\python.exe'
$Server = Join-Path $Ctrl 'serve\server.py'
$Tc = Join-Path $Ctrl 'tools'

$Models = @{
    old = 'qwen4-35b-a3b-ud-q4_k_xl-old'
    new = 'qwen4-35b-a3b-ud-q4_k_xl-v35'
}

function Stop-Strata {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            ($_.Name -in @('strata.exe', 'strata-vision.exe') -and $_.CommandLine -match 'qwen4') -or
            ($_.Name -eq 'python.exe' -and $_.CommandLine -match 'serve\\server\.py' -and $_.CommandLine -match "18099")
        } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    for ($i = 0; $i -lt 80; $i++) {
        $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        if ($used -lt 2000) { break }
        Start-Sleep -Milliseconds 500
    }
}

foreach ($v in $Variants) {
    $model = $Models[$v]
    $name = "t16q-$v"
    $baseCfg = Join-Path $CfgDir "t16-$v-dflash2-256k.json"
    if (-not (Test-Path $baseCfg)) { throw "Missing config template: $baseCfg" }
    Stop-Strata
    $cfg = Get-Content $baseCfg -Raw | ConvertFrom-Json
    $engineLog = Join-Path $LogDir "$name.engine.log"
    $cfg.log = $engineLog
    $cfg.port = $Port
    $cfg | Add-Member -NotePropertyName strict_model -NotePropertyValue $true -Force
    $cellCfg = Join-Path $CfgDir "$name.json"
    $cfg | ConvertTo-Json -Depth 20 | Set-Content $cellCfg -Encoding utf8
    $srvLog = Join-Path $LogDir "$name-server.log"
    $srvErr = Join-Path $LogDir "$name-server.err"
    Remove-Item $engineLog, $srvLog, $srvErr -ErrorAction SilentlyContinue
    Write-Host "===== $name ($model) =====" -ForegroundColor Cyan
    $srvProc = Start-Process -FilePath $Py -ArgumentList @($Server, '--engine', 'strata', '--config', $cellCfg, '--port', "$Port") `
                             -WorkingDirectory $Ctrl -PassThru -WindowStyle Hidden `
                             -RedirectStandardOutput $srvLog -RedirectStandardError $srvErr
    $ready = $false
    for ($i = 0; $i -lt 240; $i++) {
        Start-Sleep -Seconds 2
        if ($srvProc.HasExited) { break }
        $srvText = if (Test-Path $srvLog) { Get-Content $srvLog -Raw -ErrorAction SilentlyContinue } else { '' }
        $engText = if (Test-Path $engineLog) { Get-Content $engineLog -Raw -ErrorAction SilentlyContinue } else { '' }
        $lineOk = $srvText -match "ready: http://127\.0\.0\.1:$Port/v1"
        $engOk = ($engText -match 'session is up \(engine 0\.1\.99') -and ($engText -match 'free with everything loaded')
        $draftOk = ($engText -match 'DFlash2 drafter on') -and ($engText -match 'no MTP layer is loaded')
        $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        if ($lineOk -and $engOk -and $draftOk -and $used -ge 15000) { $ready = $true; break }
    }
    if (-not $ready) {
        Write-Host "  START FAILED" -ForegroundColor Red
        if (Test-Path $srvLog) { Get-Content $srvLog -Tail 20 }
        if (Test-Path $srvErr) { Get-Content $srvErr -Tail 20 }
        if (Test-Path $engineLog) { Get-Content $engineLog -Tail 25 }
        if (-not $srvProc.HasExited) { Stop-Process -Id $srvProc.Id -Force -ErrorAction SilentlyContinue }
        Stop-Strata
        continue
    }
    Start-Sleep -Seconds 2
    Write-Host "  ready; vram=$([int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)) MiB" -ForegroundColor Green
    try {
        Write-Host "  -- six-problem (off/high/xhigh x2)" -ForegroundColor Yellow
        & $Py (Join-Path $PSScriptRoot 't16-quality.py') --url "http://127.0.0.1:$Port" --model $model --mode six --reps 2 --max-tokens 32768 --budget 20000 --out (Join-Path $ResDir "$name-six.json")
        Write-Host "  -- json schema (x2)" -ForegroundColor Yellow
        & $Py (Join-Path $PSScriptRoot 't16-quality.py') --url "http://127.0.0.1:$Port" --model $model --mode json --reps 2 --max-tokens 16384 --out (Join-Path $ResDir "$name-json.json")
        Write-Host "  -- needle 120K / 233K" -ForegroundColor Yellow
        & $Py (Join-Path $PSScriptRoot 't5-needle.py') --url "http://127.0.0.1:$Port" --model $model --chars 615000 --effort off --max-tokens 1600 --out (Join-Path $ResDir "$name-needle-120k.json")
        & $Py (Join-Path $PSScriptRoot 't5-needle.py') --url "http://127.0.0.1:$Port" --model $model --chars 1200000 --effort off --max-tokens 1600 --out (Join-Path $ResDir "$name-needle-233k.json")
        Write-Host "  -- greedy short / long 233K (temp 0, effort off)" -ForegroundColor Yellow
        & $Py (Join-Path $PSScriptRoot 't17-greedy.py') --url "http://127.0.0.1:$Port" --model $model --effort off --out (Join-Path $ResDir "$name-greedy-short.json")
        & $Py (Join-Path $PSScriptRoot 't17-greedy.py') --url "http://127.0.0.1:$Port" --model $model --effort off --chars 1200000 --out (Join-Path $ResDir "$name-greedy-long.json")
    } finally {
        if (-not $srvProc.HasExited) { Stop-Process -Id $srvProc.Id -Force -ErrorAction SilentlyContinue }
        Stop-Strata
    }
}
Stop-Strata
Write-Host "done"
