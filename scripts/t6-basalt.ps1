<#
  T6 - Basalt-RTX40 v0.3.3 vs v0.3.12, RadixArk NVFP4 pack, 120K/233K prose.

  For each cell (ctx 131072 / chars 615000, ctx 262144 / chars 1200000):
    - stop any Strata/Basalt server, wait for VRAM to return to idle
    - start bin\basalt.exe serve with the vendor Ada flags
      (--resident-experts --ple-io ram, spec 8, KV int8, reasoning budget 8192)
    - wait for /v1/models, capture version/drafter lines + VRAM after load
    - run scripts\t6-bench-basalt.py N times (unique nonce, temp 0.7, top_p 0.9,
      reasoning_effort none, 368 output tokens), record VRAM after each run and
      the server's `s1 done` line (pp / tg / acc) + engine log drafter lines
    - stop the server and wait for VRAM to return to idle

  Example:
    .\scripts\t6-basalt.ps1 -Version 0.3.12 -Cells @('120k','233k') -Runs 2
    .\scripts\t6-basalt.ps1 -Version 0.3.3  -Cells @('120k','233k') -Runs 2
#>
param(
    [ValidateSet('0.3.3', '0.3.12')]
    [string]$Version = '0.3.12',
    [string[]]$Cells = @('120k', '233k'),
    [int]$Runs = 2,
    [string]$Tag = 't6',
    [string]$Pack = 'D:\basalt-rtx40\models\Qwen4-35B-A3B-RadixArk-NVFP4.basalt',
    [int]$Port = 18098,
    [int]$Spec = 8,
    [switch]$SixProblems
)

$ErrorActionPreference = 'Stop'
$Root     = Split-Path -Parent $PSScriptRoot
$ResDir   = Join-Path $Root 'results'
$LogDir   = Join-Path $Root 'logs'
$Dist     = "D:\basalt-rtx40\v$Version\basalt-rtx40-v$Version-windows-x64"
$Exe      = Join-Path $Dist 'bin\basalt.exe'
$PyEngine = 'D:\basalt-rtx40\venv\Scripts\python.exe'
$PyBench  = 'C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\python\python.exe'
$Bench    = Join-Path $PSScriptRoot 't6-bench-basalt.py'
$CudaEng  = 'C:\Users\MSI\AppData\Local\Strata\components\shapes\q4_lite\engine\0.1.74-windows-x86_64-cuda-cuda13'
$CudaTorch = 'C:\Users\MSI\.unsloth\studio\unsloth_studio\Lib\site-packages\torch\lib'
New-Item -ItemType Directory -Force -Path $ResDir, $LogDir | Out-Null

foreach ($p in $Exe, $PyEngine, $Bench, $Pack) { if (-not (Test-Path $p)) { throw "Missing: $p" } }

$CellDefs = @{
    '120k' = @{ Ctx = 131072; Chars = 615000 }
    '233k' = @{ Ctx = 262144; Chars = 1200000 }
}

function Stop-Basalt {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -eq 'basalt.exe' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -match 'basalt|serve\\server\.py' -and $_.CommandLine -match "18098|basalt" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    for ($i = 0; $i -lt 90; $i++) {
        $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        if ($used -lt 2000) { return }
        Start-Sleep -Milliseconds 500
    }
}

function Get-Vram {
    [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
}

$env:PATH = "$CudaEng;$CudaTorch;$env:PATH"
$allRows = @()
foreach ($cell in $Cells) {
    if (-not $CellDefs.ContainsKey($cell)) { throw "unknown cell $cell" }
    $cd = $CellDefs[$cell]
    $name = "$Tag-v$Version-$cell"
    Write-Host "===== $name  ctx=$($cd.Ctx) chars=$($cd.Chars) pack=RadixArk spec=$Spec =====" -ForegroundColor Cyan
    Stop-Basalt

    $srvLog = Join-Path $LogDir "$name-server.log"
    $srvErr = Join-Path $LogDir "$name-server.err"
    $bargs = @(
        'serve', $Pack,
        '--python', $PyEngine,
        '--port', "$Port",
        '--host', '127.0.0.1',
        '--max-context', "$($cd.Ctx)",
        '--kv', 'int8',
        '--ple-io', 'ram',
        '--vision', 'dynamic',
        '--max-running', '1',
        '--spec', "$Spec",
        '--reasoning-effort', 'high',
        '--reasoning-budget-tokens', '8192',
        '--resident-experts'
    )
    $card = & $Exe --version 2>&1 | Select-Object -First 1
    Write-Host "  binary: $($card.Trim())  ($Exe)"
    $proc = Start-Process -FilePath $Exe -ArgumentList $bargs -PassThru -WindowStyle Hidden `
                          -RedirectStandardOutput $srvLog -RedirectStandardError $srvErr

    $ready = $false
    for ($i = 0; $i -lt 240; $i++) {
        Start-Sleep -Seconds 2
        if ($proc.HasExited) { break }
        # /v1/models can answer before the weights finish loading; require the
        # server log to show the model loaded and VRAM to be committed.
        $loaded = $false
        if (Test-Path $srvLog) {
            $loaded = [bool](Select-String -Path $srvLog -Pattern 'weights\s+loaded|loaded\s+19\.\d+GiB' -Quiet -ErrorAction SilentlyContinue)
        }
        if ($loaded -and (Get-Vram) -ge 15000) {
            try { $m = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -TimeoutSec 3; $ready = $true; break } catch { }
        }
    }
    if (-not $ready) {
        Write-Host "  did not start; see $srvErr / $srvLog" -ForegroundColor Red
        if (Test-Path $srvLog) { Get-Content $srvLog -Tail 20 | ForEach-Object { "  srv| $_" } }
        if (Test-Path $srvErr) { Get-Content $srvErr -Tail 20 | ForEach-Object { "  err| $_" } }
        $allRows += [pscustomobject]@{ version = $Version; cell = $cell; ok = $false }
        Stop-Basalt
        continue
    }
    $model = $m.data[0].id
    Start-Sleep -Seconds 2
    $vramLoad = Get-Vram
    $headLines = @()
    if (Test-Path $srvLog) {
        $headLines = @(Select-String -Path $srvLog -Pattern 'Qwen4|ctx=|spec=|engine log:|loaded |kv |slots ' |
                       Select-Object -First 12 | ForEach-Object { $_.Line.Trim() })
    }
    $engineLog = ''
    if (Test-Path $srvLog) {
        $el = Select-String -Path $srvLog -Pattern '\[server\] engine log:\s*(.+)$' | Select-Object -Last 1
        if ($el) { $engineLog = $el.Matches[0].Groups[1].Value.Trim() }
    }
        $drafterLines = @()
    if ($engineLog -and (Test-Path $engineLog)) {
        $drafterLines = @(Select-String -Path $engineLog -Pattern 'mtp:|dflash|draft layer|draft head over|drafter' |
                          Select-Object -Last 6 | ForEach-Object { $_.Line.Trim() })
    }
    Write-Host "  model=$model  vram_load=$vramLoad MiB  engine_log=$engineLog"
    $headLines | ForEach-Object { Write-Host "  srv| $_" }
    $drafterLines | ForEach-Object { Write-Host "  eng| $_" }
    [int]$startLines = 0
    if (Test-Path $srvLog) {
        $startLines = @(Get-Content $srvLog -ErrorAction SilentlyContinue).Count
    }

    try {
        for ($r = 1; $r -le $Runs; $r++) {
            $nonce = "t6$Version$cell$r" + [guid]::NewGuid().ToString('N').Substring(0, 8)
            $out = Join-Path $ResDir "$name-run$r.json"
            $b = @(
                $Bench, '--url', "http://127.0.0.1:$Port", '--model', $model,
                '--label', "$name-run$r", '--target-chars', "$($cd.Chars)",
                '--max-tokens', '368', '--effort', 'none', '--nonce', $nonce,
                '--out', $out, '--engine-label', "basalt-rtx40 $Version"
            )
            & $PyBench @b | Out-Null
            if ($LASTEXITCODE -ne 0 -or -not (Test-Path $out)) {
                Write-Host "  run $r failed" -ForegroundColor Red
                $allRows += [pscustomobject]@{ version = $Version; cell = $cell; run = $r; ok = $false }
                continue
            }
            $rb = Get-Content $out -Raw | ConvertFrom-Json
            $vram = Get-Vram
            $newLines = @(Get-Content $srvLog -ErrorAction SilentlyContinue | Select-Object -Skip $startLines)
            $startLines += $newLines.Count
            $doneLine = ($newLines | Where-Object { $_ -match 's1 done' } | Select-Object -Last 1)
            if ($doneLine) { $doneLine = $doneLine.Trim() }
            $engFinish = ''
            if ($engineLog -and (Test-Path $engineLog)) {
                $engFinish = (Select-String -Path $engineLog -Pattern 'basalt serve: prompt ' | Select-Object -Last 1 | ForEach-Object { $_.Line.Trim() })
            }
            Write-Host ("  run {0}: prompt={1} ctok={2} prefill={3} decode={4} vram={5} | {6}" -f `
                $r, $rb.prompt_tokens, $rb.completion_tokens, $rb.prefill_tok_s, $rb.decode_tok_s, $vram, $doneLine) -ForegroundColor Green
            if ($engFinish) { Write-Host "    eng| $engFinish" }
            $allRows += [pscustomobject]@{
                version = $Version; cell = $cell; run = $r; ok = $true
                nonce = $nonce
                prompt_tokens = $rb.prompt_tokens; completion_tokens = $rb.completion_tokens
                prefill = $rb.prefill_tok_s; decode = $rb.decode_tok_s
                t_first_token_s = $rb.t_first_token_s; total_s = $rb.total_s
                vram_mib = $vram; vram_load_mib = $vramLoad
                server_done_line = $doneLine; engine_line = $engFinish
                drafter = ($drafterLines -join ' | ')
                engine_log = $engineLog; file = $out
            }
        }
        if ($SixProblems -and $cell -eq '120k') {
            $sixOut = Join-Path $ResDir "$Tag-v$Version-six-problems.json"
            $sixScript = Join-Path $PSScriptRoot 't6-six-problems.py'
            Write-Host "  six-problem smoke (effort none/high) -> $sixOut" -ForegroundColor Yellow
            & $PyBench $sixScript --url "http://127.0.0.1:$Port" --model $model --out $sixOut
        }
    } finally {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        Stop-Basalt
    }
}

$outSummary = Join-Path $ResDir "$Tag-v$Version-summary.json"
$allRows | ConvertTo-Json -Depth 5 | Set-Content $outSummary -Encoding utf8
Write-Host ''
$allRows | Format-Table -AutoSize | Out-String | Write-Host
Write-Host "summary: $outSummary"
