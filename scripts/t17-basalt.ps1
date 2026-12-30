<#
  T17 - Basalt-RTX40 v0.3.12 vs v0.3.20 on the RadixArk NVFP4 pack, 120K/233K.

  Same method as T6 (scripts\t6-basalt.ps1 + scripts\t6-bench-basalt.py):
  fresh server per version/cell, readiness via server log `loaded ...GiB` +
  VRAM >= 15,000 MiB + /v1/models, unique nonce before the handbook, prose
  question, temp 0.7 / top_p 0.9, reasoning_effort none, 368 output tokens.
  Adds: load seconds (process start -> ready), KV format switch for the
  optional sweep, extra engine args, needle / greedy / six-problem hooks,
  and parser of the engine `368 generated` line for acceptance + reused.

  Example:
    .\scripts\t17-basalt.ps1 -Versions 0.3.12,0.3.20 -Cells 120k,233k -Runs 3 -Tag t17 -SixProblems -Needle -Greedy
    .\scripts\t17-basalt.ps1 -Versions 0.3.20 -Cells 120k,233k -Runs 3 -Tag t17kv -Kv k8v4
#>
param(
    [string[]]$Versions = @('0.3.12', '0.3.20'),
    [string[]]$Cells = @('120k', '233k'),
    [int]$Runs = 3,
    [string]$Tag = 't17',
    [string]$Pack = 'D:\basalt-rtx40\models\Qwen4-35B-A3B-RadixArk-NVFP4.basalt',
    [int]$Port = 18098,
    [int]$Spec = 8,
    [string]$Kv = 'int8',
    [string[]]$ExtraArgs = @(),
    [switch]$SixProblems,
    [switch]$Needle,
    [switch]$Greedy
)

$ErrorActionPreference = 'Stop'
$Root     = Split-Path -Parent $PSScriptRoot
$ResDir   = Join-Path $Root 'results'
$LogDir   = Join-Path $Root 'logs'
$PyEngineBase = 'D:\basalt-rtx40\venv\Scripts\python.exe'
$PyBench  = 'C:\Users\MSI\AppData\Local\Strata\components\control\0.1.99\python\python.exe'
$Bench    = Join-Path $PSScriptRoot 't6-bench-basalt.py'
$RuntimeDirs = @(
    'C:\Users\MSI\.unsloth\studio\unsloth_studio\Lib\site-packages\torch\lib',
    'C:\Users\MSI\AppData\Local\Strata\components\shapes\q4_lite\engine\0.1.99-windows-x86_64-cuda-cuda13'
)
New-Item -ItemType Directory -Force -Path $ResDir, $LogDir | Out-Null

foreach ($p in $PyEngineBase, $PyBench, $Bench, $Pack) { if (-not (Test-Path $p)) { throw "Missing: $p" } }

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

$pathParts = @($RuntimeDirs | Where-Object { Test-Path $_ }) + @($env:PATH)
$env:PATH = ($pathParts -join ';')

$allRows = New-Object System.Collections.ArrayList
$runLog = Join-Path $LogDir "$Tag-run.log"
"T17 Basalt retest run $(Get-Date -Format o) versions=$($Versions -join ',') cells=$($Cells -join ',') kv=$Kv extra=$($ExtraArgs -join ' ')" | Set-Content $runLog -Encoding utf8

foreach ($cell in $Cells) {
    if (-not $CellDefs.ContainsKey($cell)) { throw "unknown cell $cell" }
    $cd = $CellDefs[$cell]
    foreach ($Version in $Versions) {
        $Dist = "D:\basalt-rtx40\v$Version\basalt-rtx40-v$Version-windows-x64"
        $Exe  = Join-Path $Dist 'bin\basalt.exe'
        if (-not (Test-Path $Exe)) { throw "Missing Basalt binary: $Exe" }
        # releases with their own pyproject/uv.lock use a private .venv (v0.3.20+); older ones use D:\basalt-rtx40\venv
        $OwnVenv = Join-Path $Dist '.venv\Scripts\python.exe'
        $PyEngine = if (Test-Path $OwnVenv) { $OwnVenv } else { $PyEngineBase }
        Write-Host "  python: $PyEngine"
        $name = "$Tag-v$Version-$cell"
        $msg = "===== $name ctx=$($cd.Ctx) chars=$($cd.Chars) pack=RadixArk kv=$Kv spec=$Spec extra=$($ExtraArgs -join ' ') ====="
        Write-Host $msg -ForegroundColor Cyan
        Add-Content $runLog $msg -Encoding utf8
        Stop-Basalt

        $srvLog = Join-Path $LogDir "$name-server.log"
        $srvErr = Join-Path $LogDir "$name-server.err"
        Remove-Item $srvLog, $srvErr -ErrorAction SilentlyContinue
        $bargs = @(
            'serve', $Pack,
            '--python', $PyEngine,
            '--port', "$Port",
            '--host', '127.0.0.1',
            '--max-context', "$($cd.Ctx)",
            '--kv', $Kv,
            '--ple-io', 'ram',
            '--vision', 'dynamic',
            '--max-running', '1',
            '--spec', "$Spec",
            '--reasoning-effort', 'high',
            '--reasoning-budget-tokens', '8192',
            '--resident-experts'
        ) + @($ExtraArgs)
        $card = & $Exe --version 2>&1 | Select-Object -First 1
        Write-Host "  binary: $($card.Trim())  ($Exe)"
        Add-Content $runLog "  binary: $($card.Trim())" -Encoding utf8

        $t0 = Get-Date
        $proc = Start-Process -FilePath $Exe -ArgumentList $bargs -PassThru -WindowStyle Hidden `
                              -RedirectStandardOutput $srvLog -RedirectStandardError $srvErr

        $ready = $false
        $model = $null
        $m = $null
        for ($i = 0; $i -lt 480; $i++) {
            Start-Sleep -Milliseconds 1000
            if ($proc.HasExited) { break }
            $loaded = $false
            if (Test-Path $srvLog) {
                $loaded = [bool](Select-String -Path $srvLog -Pattern 'weights\s+loaded|loaded\s+[\d.]+GiB|loaded\s+[\d.]+GiB' -Quiet -ErrorAction SilentlyContinue)
            }
            if ($loaded -and (Get-Vram) -ge 15000) {
                try { $m = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -TimeoutSec 3; $ready = $true; break } catch { }
            }
        }
        $loadS = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
        if (-not $ready) {
            $line = "  did not start after $loadS s; see $srvErr / $srvLog"
            Write-Host $line -ForegroundColor Red
            Add-Content $runLog $line -Encoding utf8
            if (Test-Path $srvLog) { Get-Content $srvLog -Tail 25 | ForEach-Object { "  srv| $_"; Add-Content $runLog "  srv| $_" } }
            if (Test-Path $srvErr) { Get-Content $srvErr -Tail 20 | ForEach-Object { "  err| $_"; Add-Content $runLog "  err| $_" } }
            $allRows.Add([pscustomobject]@{ version = $Version; cell = $cell; kv = $Kv; ok = $false; error = "start failed after $loadS s" }) | Out-Null
            ConvertTo-Json -InputObject $allRows -Depth 6 | Set-Content (Join-Path $ResDir "$Tag-$Version-summary.json") -Encoding utf8
            if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
            Stop-Basalt
            continue
        }
        $model = $m.data[0].id
        Start-Sleep -Seconds 2
        $vramLoad = Get-Vram
        $headLines = @(Select-String -Path $srvLog -Pattern 'Qwen4|ctx=|spec=|engine log:|loaded |kv |slots ' |
                       Select-Object -First 14 | ForEach-Object { $_.Line.Trim() })
        $engineLog = ''
        $el = Select-String -Path $srvLog -Pattern '\[server\] engine log:\s*(.+)$' | Select-Object -Last 1
        if ($el) { $engineLog = $el.Matches[0].Groups[1].Value.Trim() }
        $drafterLines = @()
        if ($engineLog -and (Test-Path $engineLog)) {
            $drafterLines = @(Select-String -Path $engineLog -Pattern 'mtp:|dflash|draft layer|draft head over|drafter|prompt chunk|session is up|kv ' |
                              Select-Object -Last 8 | ForEach-Object { $_.Line.Trim() })
        }
        Write-Host "  model=$model  vram_load=$vramLoad MiB  load_s=$loadS  engine_log=$engineLog"
        Add-Content $runLog "  ready model=$model vram_load=$vramLoad load_s=$loadS" -Encoding utf8
        $headLines | ForEach-Object { Add-Content $runLog "  srv| $_" }
        $drafterLines | ForEach-Object { Add-Content $runLog "  eng| $_" }

        $startLines = 0
        if (Test-Path $srvLog) { $startLines = @(Get-Content $srvLog -ErrorAction SilentlyContinue).Count }

        try {
            for ($r = 1; $r -le $Runs; $r++) {
                $nonce = "$Tag$Version$cell$r" + [guid]::NewGuid().ToString('N').Substring(0, 8)
                $out = Join-Path $ResDir "$name-run$r.json"
                $b = @(
                    $Bench, '--url', "http://127.0.0.1:$Port", '--model', $model,
                    '--label', "$name-run$r", '--target-chars', "$($cd.Chars)",
                    '--max-tokens', '368', '--effort', 'none', '--nonce', $nonce,
                    '--out', $out, '--engine-label', "basalt-rtx40 $Version kv=$Kv"
                )
                & $PyBench @b | Out-Null
                if ($LASTEXITCODE -ne 0 -or -not (Test-Path $out)) {
                    Write-Host "  run $r failed" -ForegroundColor Red
                    Add-Content $runLog "  run $r failed" -Encoding utf8
                    $allRows.Add([pscustomobject]@{ version = $Version; cell = $cell; kv = $Kv; run = $r; ok = $false; error = 'bench failed' }) | Out-Null
                    ConvertTo-Json -InputObject $allRows -Depth 6 | Set-Content (Join-Path $ResDir "$Tag-$Version-summary.json") -Encoding utf8
                    continue
                }
                $rb = Get-Content $out -Raw | ConvertFrom-Json
                $vram = Get-Vram
                $newLines = @(Get-Content $srvLog -ErrorAction SilentlyContinue | Select-Object -Skip $startLines)
                $startLines += $newLines.Count
                $doneLine = ($newLines | Where-Object { $_ -match 's1 done' } | Select-Object -Last 1)
                if ($doneLine) { $doneLine = $doneLine.Trim() }
                $engFinish = ''
                $accNum = $null; $accDen = $null; $reused = $null
                if ($engineLog -and (Test-Path $engineLog)) {
                    $engFinish = (Select-String -Path $engineLog -Pattern 'basalt serve: prompt ' | Where-Object { $_.Line -match '368 generated' } | Select-Object -Last 1 | ForEach-Object { $_.Line.Trim() })
                    if (-not $engFinish) {
                        $engFinish = (Select-String -Path $engineLog -Pattern 'basalt serve: prompt ' | Select-Object -Last 1 | ForEach-Object { $_.Line.Trim() })
                    }
                    if ($engFinish -match 'drafts accepted (\d+) of (\d+)') { $accNum = [int]$Matches[1]; $accDen = [int]$Matches[2] }
                    if ($engFinish -match '= (\d+) reused') { $reused = [int]$Matches[1] }
                }
                $line = ("  run {0}: prompt={1} ctok={2} prefill={3} decode={4} vram={5} accepted={6}/{7} reused={8} | {9}" -f `
                    $r, $rb.prompt_tokens, $rb.completion_tokens, $rb.prefill_tok_s, $rb.decode_tok_s, $vram, $accNum, $accDen, $reused, $doneLine)
                Write-Host $line -ForegroundColor Green
                Add-Content $runLog $line -Encoding utf8
                if ($engFinish) { Write-Host "    eng| $engFinish"; Add-Content $runLog "    eng| $engFinish" -Encoding utf8 }
                $allRows.Add([pscustomobject]@{
                    version = $Version; cell = $cell; kv = $Kv; run = $r; ok = $true
                    nonce = $nonce
                    prompt_tokens = $rb.prompt_tokens; completion_tokens = $rb.completion_tokens
                    prefill = $rb.prefill_tok_s; decode = $rb.decode_tok_s
                    t_first_token_s = $rb.t_first_token_s; total_s = $rb.total_s
                    vram_mib = $vram; vram_load_mib = $vramLoad; load_s = $loadS
                    accepted = $accNum; offered = $accDen; reused = $reused
                    server_done_line = $doneLine; engine_line = $engFinish
                    drafter = ($drafterLines -join ' | ')
                    engine_log = $engineLog; file = $out
                }) | Out-Null
                ConvertTo-Json -InputObject $allRows -Depth 6 | Set-Content (Join-Path $ResDir "$Tag-$Version-summary.json") -Encoding utf8
            }

            if ($Needle) {
                $needleOut = Join-Path $ResDir "$Tag-v$Version-$cell-needle.json"
                $needleScript = Join-Path $PSScriptRoot 't5-needle.py'
                Write-Host "  needle (chars=$($cd.Chars)) -> $needleOut" -ForegroundColor Yellow
                & $PyBench $needleScript --url "http://127.0.0.1:$Port" --model $model --chars "$($cd.Chars)" --effort none --max-tokens 1600 --out $needleOut 2>&1 | ForEach-Object { Write-Host "    $_"; Add-Content $runLog "    needle| $_" }
            }
            if ($SixProblems -and $cell -eq '120k') {
                $sixOut = Join-Path $ResDir "$Tag-v$Version-six-problems.json"
                $sixScript = Join-Path $PSScriptRoot 't6-six-problems.py'
                Write-Host "  six-problem smoke (effort none/high) -> $sixOut" -ForegroundColor Yellow
                & $PyBench $sixScript --url "http://127.0.0.1:$Port" --model $model --out $sixOut 2>&1 | ForEach-Object { Write-Host "    $_"; Add-Content $runLog "    six| $_" }
            }
            if ($Greedy -and $cell -eq '120k') {
                $greedyOut = Join-Path $ResDir "$Tag-v$Version-greedy-short.json"
                $greedyScript = Join-Path $PSScriptRoot 't17-greedy.py'
                Write-Host "  greedy short (temp 0) -> $greedyOut" -ForegroundColor Yellow
                & $PyBench $greedyScript --url "http://127.0.0.1:$Port" --model $model --out $greedyOut 2>&1 | ForEach-Object { Write-Host "    $_"; Add-Content $runLog "    greedy| $_" }
            }
        } finally {
            if ($Greedy -and $cell -eq '233k') {
                # long greedy runs after the speed cell, while the server is still up
                $greedyLongOut = Join-Path $ResDir "$Tag-v$Version-greedy-long.json"
                $greedyScript2 = Join-Path $PSScriptRoot 't17-greedy.py'
                Write-Host "  greedy long (temp 0, chars=$($cd.Chars)) -> $greedyLongOut" -ForegroundColor Yellow
                & $PyBench $greedyScript2 --url "http://127.0.0.1:$Port" --model $model --chars "$($cd.Chars)" --out $greedyLongOut 2>&1 | ForEach-Object { Write-Host "    $_"; Add-Content $runLog "    greedy| $_" }
            }
            if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
            Stop-Basalt
            if ($engineLog -and (Test-Path $engineLog)) {
                try { Copy-Item -LiteralPath $engineLog -Destination (Join-Path $LogDir "$name-engine.log") -Force } catch { Write-Host "  warn: could not copy engine log: $_" }
            }
        }
    }
}

Write-Host ''
Write-Host "log: $runLog"
foreach ($Version in $Versions) {
    $p = Join-Path $ResDir "$Tag-$Version-summary.json"
    if (Test-Path $p) { Write-Host "summary: $p" }
}
