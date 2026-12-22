<#
  t14-swift-0.1.89.ps1 - start Swift IQ3_S + MTP on Strata 0.2.37 (engine 0.1.89)
  and run the unified correctness gate + calibrated 4K-256K context sweep.

  Derived config: logs\swift\t14-swift-mtp-262k.json (control 0.1.89 paths).
  Raw outputs: results\qwen4-2026-12\strata-0.1.89\strata-swift\
  Stops server and engine at the end and verifies idle VRAM.
#>
param(
    [int]$Port = 18099
)

$ErrorActionPreference = 'Stop'
$Root    = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$OutRoot = Join-Path $Root 'results\qwen4-2026-12\strata-0.1.89\strata-swift'
$SweepDir = Join-Path $OutRoot 'context-sweep'
$LogDir  = Join-Path $Root 'logs\swift'
$CfgDir  = Join-Path $Root 'logs\configs'
New-Item -ItemType Directory -Force -Path $OutRoot, $SweepDir, $LogDir, $CfgDir | Out-Null

$Ctrl   = Join-Path $env:LOCALAPPDATA 'Strata\components\control\0.1.89'
$Eng    = Join-Path $env:LOCALAPPDATA 'Strata\components\shapes\q4_lite\engine\0.1.89-windows-x86_64-cuda-cuda13'
$Py     = Join-Path $Ctrl 'python\python.exe'
$Server = Join-Path $Ctrl 'serve\server.py'
$Vision = Join-Path $Eng 'strata-vision.exe'
$ModelId = 'qwen4-35b-a3b-ukisai-gsq-rco-iq3_s'

foreach ($p in $Py, $Server, $Vision) {
    if (-not (Test-Path $p)) { throw "Missing required file: $p" }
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

Stop-Strata | Out-Null
$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) { throw "Port $Port already in use (pid $($busy[0].OwningProcess))" }

$seedCfg = Join-Path $LogDir 'swift-mtp-262k.json'
$cfg = Get-Content $seedCfg -Raw | ConvertFrom-Json
$cfg.cwd = $Ctrl
$cfg.vision.exe = $Vision
$cfg.port = $Port
$cfg.log = Join-Path $LogDir 't14-swift-mtp-262k-engine.log'
$cfg | Add-Member -NotePropertyName drafting -NotePropertyValue 'off' -Force
$cfg | Add-Member -NotePropertyName qwen4_mtp_mode -NotePropertyValue 'on' -Force
$cfg | Add-Member -NotePropertyName qwen4_mtp_spec -NotePropertyValue 3 -Force
$cfg | Add-Member -NotePropertyName effort -NotePropertyValue 'off' -Force
$cfg | Add-Member -NotePropertyName thinking -NotePropertyValue 'on' -Force
$cfg | Add-Member -NotePropertyName reasoning_budget_tokens -NotePropertyValue 8192 -Force
$cfg | Add-Member -NotePropertyName strict_model -NotePropertyValue $true -Force
$cfgPath = Join-Path $CfgDir 't14-swift-mtp-262k.json'
$cfg | ConvertTo-Json -Depth 20 | Set-Content $cfgPath -Encoding utf8

$engineLog = $cfg.log
$srvLog = Join-Path $LogDir 't14-swift-mtp-262k-server.log'
$srvErr = Join-Path $LogDir 't14-swift-mtp-262k-server.err'
Remove-Item $engineLog, $srvLog, $srvErr -ErrorAction SilentlyContinue

$srvProc = Start-Process -FilePath $Py -ArgumentList @($Server, '--engine', 'strata', '--config', $cfgPath, '--port', "$Port") `
                         -WorkingDirectory $Ctrl -PassThru -WindowStyle Hidden `
                         -RedirectStandardOutput $srvLog -RedirectStandardError $srvErr

$ready = $false
for ($i = 0; $i -lt 240; $i++) {
    Start-Sleep -Seconds 2
    if ($srvProc.HasExited) { break }
    $srvText = if (Test-Path $srvLog) { Get-Content $srvLog -Raw -ErrorAction SilentlyContinue } else { '' }
    $engText = if (Test-Path $engineLog) { Get-Content $engineLog -Raw -ErrorAction SilentlyContinue } else { '' }
    $lineOk = $srvText -match "ready: http://127\.0\.0\.1:$Port/v1"
    $engOk  = ($engText -match 'session is up \(engine 0\.1\.89\)') -and ($engText -match 'free with everything loaded')
    $draftOk = ($engText -match 'draft layer loaded') -and ($engText -notmatch 'DFlash2 drafter on')
    $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
    if ($lineOk -and $engOk -and $draftOk -and $used -ge 15000) { $ready = $true; break }
}
if (-not $ready) {
    if (Test-Path $srvLog) { Get-Content $srvLog -Tail 25 | ForEach-Object { "srv| $_" } }
    if (Test-Path $srvErr) { Get-Content $srvErr -Tail 25 | ForEach-Object { "err| $_" } }
    if (Test-Path $engineLog) { Get-Content $engineLog -Tail 25 | ForEach-Object { "eng| $_" } }
    Stop-Strata | Out-Null
    throw 'Swift server did not become ready'
}
Start-Sleep -Seconds 2
$vramLoad = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
Write-Host "READY swift 0.1.89 vram_load=$vramLoad MiB" -ForegroundColor Green

# Copy launch evidence before running benchmarks.
Copy-Item $cfgPath (Join-Path $OutRoot 'launch-t14-swift-mtp-262k.json') -Force
Copy-Item $srvLog (Join-Path $OutRoot 'server-t14-swift-mtp-262k.log') -Force
Copy-Item $engineLog (Join-Path $OutRoot 'engine-t14-swift-mtp-262k.log') -Force

$failed = $false
try {
    & $Py (Join-Path $Root 'scripts\run_cross_engine_eval.py') `
        --engine 'strata-swift-0.1.89' --base-url "http://127.0.0.1:$Port" --model $ModelId `
        --reasoning-effort off --effort-style top-level --temperature 0.7 --top-p 0.9 --top-k 0 `
        --out-dir $OutRoot 2>&1 | Tee-Object -FilePath (Join-Path $LogDir 't14-swift-eval-console.log')
    if ($LASTEXITCODE -ne 0) { $failed = $true }

    & $Py (Join-Path $Root 'scripts\run_context_sweep.py') `
        --engine 'strata-swift-0.1.89' --base-url "http://127.0.0.1:$Port" --model $ModelId `
        --reasoning-effort off --effort-style top-level --temperature 0.7 --top-p 0.9 --top-k 0 `
        --full-ladder --out-dir $SweepDir 2>&1 | Tee-Object -FilePath (Join-Path $LogDir 't14-swift-sweep-console.log')
    if ($LASTEXITCODE -ne 0) { $failed = $true }
} finally {
    Stop-Strata | Out-Null
    Copy-Item $srvLog (Join-Path $OutRoot 'server-t14-swift-mtp-262k.log') -Force -ErrorAction SilentlyContinue
    Copy-Item $engineLog (Join-Path $OutRoot 'engine-t14-swift-mtp-262k.log') -Force -ErrorAction SilentlyContinue
}
if ($failed) { throw 'One or more Swift T14 commands failed (see logs)' }
Write-Host 'Swift T14 done.' -ForegroundColor Green
