<#
  T17 follow-up: repeat the six-problem check (effort none/high) N times per
  version on one running 120K Basalt server, to tell sampling noise from a
  real v0.3.20 regression (the first T17 sample gave none 5/6 vs 2/6).
#>
param(
    [string[]]$Versions = @('0.3.12', '0.3.20'),
    [int]$Repeats = 5,
    [string]$Tag = 't17',
    [int]$Port = 18098
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$ResDir = Join-Path $Root 'results'
$LogDir = Join-Path $Root 'logs'
$PyBench = 'C:\Users\MSI\AppData\Local\Strata\components\control\0.1.99\python\python.exe'
$PyEngineBase = 'D:\basalt-rtx40\venv\Scripts\python.exe'
$Pack = 'D:\basalt-rtx40\models\Qwen4-35B-A3B-RadixArk-NVFP4.basalt'
$env:PATH = "C:\Users\MSI\.unsloth\studio\unsloth_studio\Lib\site-packages\torch\lib;C:\Users\MSI\AppData\Local\Strata\components\shapes\q4_lite\engine\0.1.99-windows-x86_64-cuda-cuda13;$env:PATH"

function Stop-Basalt {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -eq 'basalt.exe' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    for ($i = 0; $i -lt 90; $i++) {
        $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        if ($used -lt 2000) { return }
        Start-Sleep -Milliseconds 500
    }
}

$runLog = Join-Path $LogDir "$Tag-six-repeat.log"
"T17 six-problem repeats $(Get-Date -Format o) repeats=$Repeats" | Set-Content $runLog -Encoding utf8
foreach ($Version in $Versions) {
    $Dist = "D:\basalt-rtx40\v$Version\basalt-rtx40-v$Version-windows-x64"
    $Exe = Join-Path $Dist 'bin\basalt.exe'
    $OwnVenv = Join-Path $Dist '.venv\Scripts\python.exe'
    $PyEngine = if (Test-Path $OwnVenv) { $OwnVenv } else { $PyEngineBase }
    Stop-Basalt
    $srvLog = Join-Path $LogDir "$Tag-v$Version-repeat-server.log"
    $srvErr = Join-Path $LogDir "$Tag-v$Version-repeat-server.err"
    Remove-Item $srvLog, $srvErr -ErrorAction SilentlyContinue
    $bargs = @('serve', $Pack, '--python', $PyEngine, '--port', "$Port", '--host', '127.0.0.1',
               '--max-context', '131072', '--kv', 'int8', '--ple-io', 'ram', '--vision', 'dynamic',
               '--max-running', '1', '--spec', '8', '--reasoning-effort', 'high',
               '--reasoning-budget-tokens', '8192', '--resident-experts')
    $proc = Start-Process -FilePath $Exe -ArgumentList $bargs -PassThru -WindowStyle Hidden `
                          -RedirectStandardOutput $srvLog -RedirectStandardError $srvErr
    $ready = $false; $model = $null
    for ($i = 0; $i -lt 480; $i++) {
        Start-Sleep -Milliseconds 1000
        if ($proc.HasExited) { break }
        $loaded = $false
        if (Test-Path $srvLog) { $loaded = [bool](Select-String -Path $srvLog -Pattern 'loaded\s+[\d.]+GiB' -Quiet -ErrorAction SilentlyContinue) }
        if ($loaded -and ([int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)) -ge 15000) {
            try { $m = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -TimeoutSec 3; $model = $m.data[0].id; $ready = $true; break } catch { }
        }
    }
    if (-not $ready) { Write-Host "v$Version did not start"; Get-Content $srvErr -Tail 10; Stop-Basalt; continue }
    Start-Sleep -Seconds 2
    Write-Host "v$Version ready model=$model" -ForegroundColor Cyan
    for ($k = 1; $k -le $Repeats; $k++) {
        $out = Join-Path $ResDir "$Tag-v$Version-six-repeat$k.json"
        $res = & $PyBench (Join-Path $PSScriptRoot 't6-six-problems.py') --url "http://127.0.0.1:$Port" --model $model --out $out 2>&1
        $res | ForEach-Object { Write-Host "  v$Version rep$k| $_"; Add-Content $runLog "v$Version rep$k| $_" -Encoding utf8 }
    }
    if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
    Stop-Basalt
}
Stop-Basalt
