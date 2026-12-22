<#
  t14-strata-0.1.89.ps1 - T14 rebaseline on Strata 0.2.37 (Qwen4 engine 0.1.89):
  DFlash2 vs MTP across UD-IQ4_XS, UD-Q4_K_XL and GSQ-RCO-Q4_K_S at 128K/256K.

  Uses the new Control 0.1.89 python/server, the installed Qwen4 engine 0.1.89,
  and the same prompt builder + prose question + 368 tokens as T3/T4/T5.
  Derived configs are written under logs\configs\t14-*.json; raw per-run JSON
  under results\qwen4-2026-12\; the engine log records the drafter path.
  One server at a time; stops the engine between arms and waits for idle VRAM.
#>
param(
    [string[]]$Quant = @('iq4xs', 'q4kxl', 'gsq4ks'),
    [string[]]$Cells = @('128k', '256k'),
    [string[]]$Arms = @('dflash2', 'mtp'),
    [int]$Runs = 3,
    [string]$Tag = 't14',
    [int]$Port = 18099
)

$ErrorActionPreference = 'Stop'
$Root    = Split-Path -Parent $PSScriptRoot
$ResDir  = Join-Path $Root 'results\qwen4-2026-12'
$LogDir  = Join-Path $Root 'logs'
$CfgDir  = Join-Path $LogDir 'configs'
New-Item -ItemType Directory -Force -Path $ResDir, $LogDir, $CfgDir | Out-Null

$Ctrl   = Join-Path $env:LOCALAPPDATA 'Strata\components\control\0.1.89'
$Eng    = Join-Path $env:LOCALAPPDATA 'Strata\components\shapes\q4_lite\engine\0.1.89-windows-x86_64-cuda-cuda13'
$Py     = Join-Path $Ctrl 'python\python.exe'
$Server = Join-Path $Ctrl 'serve\server.py'
$Vision = Join-Path $Eng 'strata-vision.exe'
$Question = 'Ignore the handbook. Write roughly 350 words of continuous prose about scheduling long prompts on a single GPU. Keep writing.'

foreach ($p in $Py, $Server, $Vision) {
    if (-not (Test-Path $p)) { throw "Missing required file: $p" }
}

$CellDefs = @{
    '128k' = @{ Ctx = 131072; Chars = 615000 }
    '256k' = @{ Ctx = 262144; Chars = 1200000 }
}

$QuantDefs = @{
    'iq4xs' = @{
        Model = 'qwen4-35b-a3b-ud-iq4_xs'
        '128k' = (Join-Path $CfgDir 't4r2-iq4xs-mtp-128k.json')
        '256k' = (Join-Path $CfgDir 't4r2-iq4xs-mtp-256k.json')
    }
    'q4kxl' = @{
        Model = 'qwen4-35b-a3b-ud-q4_k_xl'
        '128k' = (Join-Path $CfgDir 's128-q4kxl-int8-mtpon.json')
        '256k' = (Join-Path $CfgDir 's256-q4kxl-int8-mtpon.json')
    }
    'gsq4ks' = @{
        Model = 'qwen4-35b-a3b-gsq-rco-q4_k_s'
        '128k' = (Join-Path $CfgDir 't5-q4ks-128k.json')
        '256k' = (Join-Path $CfgDir 't5-q4ks-128k.json')
    }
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

function Set-Arg {
    param($Seq, [string]$Key, [string]$Value)
    for ($i = 0; $i -lt $Seq.Count - 1; $i++) {
        if ($Seq[$i] -eq $Key) { $Seq[$i + 1] = $Value; return }
    }
}

$allRows = New-Object System.Collections.ArrayList
$summaryPath = Join-Path $ResDir "$Tag-summary.json"
$runLog = Join-Path $LogDir "$Tag-run.log"
"T14 Strata engine 0.1.89 run $(Get-Date -Format o)" | Set-Content $runLog -Encoding utf8

foreach ($q in $Quant) {
    if (-not $QuantDefs.ContainsKey($q)) { throw "unknown quant $q" }
    $qd = $QuantDefs[$q]
    foreach ($cell in $Cells) {
        if (-not $CellDefs.ContainsKey($cell)) { throw "unknown cell $cell" }
        $cd = $CellDefs[$cell]
        $baseCfg = $qd[$cell]
        if (-not (Test-Path $baseCfg)) { throw "Missing base config: $baseCfg" }

        foreach ($arm in $Arms) {
            $name = "$Tag-$q-$arm-$cell"
            $msg = "===== $name ctx=$($cd.Ctx) chars=$($cd.Chars) drafting=$arm ====="
            Write-Host $msg -ForegroundColor Cyan
            Add-Content $runLog $msg -Encoding utf8
            Stop-Strata | Out-Null

            $cfg = Get-Content $baseCfg -Raw | ConvertFrom-Json
            Set-Arg $cfg.args '--max-context' "$($cd.Ctx)"
            if ($cfg.args_written) { Set-Arg $cfg.args_written '--max-context' "$($cd.Ctx)" }
            $cfg.cwd = $Ctrl
            $cfg.vision.exe = $Vision
            $cfg.port = $Port
            $cfg.log = Join-Path $LogDir "$name.engine.log"
            $cfg.drafting = $(if ($arm -eq 'dflash2') { 'dflash2' } else { 'off' })
            $cfg | Add-Member -NotePropertyName qwen4_mtp_mode -NotePropertyValue 'on' -Force
            $cfg | Add-Member -NotePropertyName qwen4_mtp_spec -NotePropertyValue 3 -Force
            $cfg | Add-Member -NotePropertyName strict_model -NotePropertyValue $true -Force
            $cellCfg = Join-Path $CfgDir "$name.json"
            $cfg | ConvertTo-Json -Depth 20 | Set-Content $cellCfg -Encoding utf8

            $engineLog = $cfg.log
            $srvLog = Join-Path $LogDir "$name-server.log"
            $srvErr = Join-Path $LogDir "$name-server.err"
            Remove-Item $engineLog, $srvLog, $srvErr -ErrorAction SilentlyContinue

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
                $engOk  = ($engText -match 'session is up \(engine 0\.1\.89\)') -and ($engText -match 'free with everything loaded')
                $draftOk = if ($arm -eq 'dflash2') {
                    ($engText -match 'DFlash2 drafter on') -and ($engText -match 'no MTP layer is loaded')
                } else {
                    ($engText -match 'draft layer loaded') -and ($engText -notmatch 'DFlash2 drafter on')
                }
                $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
                if ($lineOk -and $engOk -and $draftOk -and $used -ge 15000) { $ready = $true; break }
            }
            if (-not $ready) {
                $line = "  START FAILED cell=$name"
                Write-Host $line -ForegroundColor Red
                Add-Content $runLog $line -Encoding utf8
                if (Test-Path $srvLog) { Get-Content $srvLog -Tail 20 | ForEach-Object { "  srv| $_" } }
                if (Test-Path $srvErr) { Get-Content $srvErr -Tail 20 | ForEach-Object { "  err| $_" } }
                if (Test-Path $engineLog) { Get-Content $engineLog -Tail 20 | ForEach-Object { "  eng| $_" } }
                $allRows.Add([pscustomobject]@{ quant = $q; cell = $cell; arm = $arm; ctx = $cd.Ctx; ok = $false; error = 'start failed' }) | Out-Null
                ConvertTo-Json -InputObject $allRows -Depth 6 | Set-Content $summaryPath -Encoding utf8
                if (-not $srvProc.HasExited) { Stop-Process -Id $srvProc.Id -Force -ErrorAction SilentlyContinue }
                continue
            }
            Start-Sleep -Seconds 2
            $vramLoad = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
            $draftLine = (Select-String -Path $srvLog -Pattern 'drafting:' | Select-Object -First 3 | ForEach-Object { $_.Line.Trim() }) -join ' | '
            $engLine = (Select-String -Path $engineLog -Pattern 'engine started:|draft layer loaded|DFlash2 drafter on|selector codebooks|free with everything loaded' | Select-Object -First 6 | ForEach-Object { $_.Line.Trim() }) -join ' | '
            Write-Host "  ready; vram_load=$vramLoad MiB" -ForegroundColor Green
            Add-Content $runLog "  ready vram_load=$vramLoad" -Encoding utf8
            Add-Content $runLog "  server: $draftLine" -Encoding utf8
            Add-Content $runLog "  engine: $engLine" -Encoding utf8

            for ($r = 1; $r -le $Runs; $r++) {
                $nonce = [guid]::NewGuid().ToString('N').Substring(0, 12)
                $out = Join-Path $ResDir "$name-run$r.json"
                $benchArgs = @(
                    (Join-Path $PSScriptRoot 'bench-strata.py'),
                    '--url', "http://127.0.0.1:$Port", '--model', $qd.Model, '--label', "$name-run$r",
                    '--target-chars', "$($cd.Chars)", '--max-tokens', '368',
                    '--nonce', $nonce, '--question', ('"' + $Question + '"'), '--out', $out,
                    '--engine-label', "strata 0.2.37 engine 0.1.89 $q $arm"
                )
                & $Py @benchArgs | Out-Null
                if ($LASTEXITCODE -ne 0 -or -not (Test-Path $out)) {
                    $line = "  run $r failed"
                    Write-Host $line -ForegroundColor Red
                    Add-Content $runLog $line -Encoding utf8
                    $allRows.Add([pscustomobject]@{ quant = $q; cell = $cell; arm = $arm; ctx = $cd.Ctx; run = $r; ok = $false; error = 'bench failed' }) | Out-Null
                    ConvertTo-Json -InputObject $allRows -Depth 6 | Set-Content $summaryPath -Encoding utf8
                    continue
                }
                $rb = Get-Content $out -Raw | ConvertFrom-Json
                $vram = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
                $engSummary = (Select-String -Path $engineLog -Pattern 'strata serve: prompt ' | Select-Object -Last 1 | ForEach-Object { $_.Line.Trim() })
                $line = "  run $r : prompt=$($rb.prompt_tokens) ctok=$($rb.completion_tokens) prefill=$($rb.prefill_tok_s) decode=$($rb.decode_tok_s) vram=$vram | $engSummary"
                Write-Host $line -ForegroundColor Green
                Add-Content $runLog $line -Encoding utf8
                $allRows.Add([pscustomobject]@{
                    quant = $q; cell = $cell; arm = $arm; ctx = $cd.Ctx; run = $r; ok = $true
                    prompt_tokens = $rb.prompt_tokens; completion_tokens = $rb.completion_tokens
                    prefill = $rb.prefill_tok_s; decode = $rb.decode_tok_s
                    vram_mib = $vram; vram_load_mib = $vramLoad
                    draft_line = $draftLine; engine_summary = $engSummary; file = $out
                }) | Out-Null
                ConvertTo-Json -InputObject $allRows -Depth 6 | Set-Content $summaryPath -Encoding utf8
            }
            if (-not $srvProc.HasExited) { Stop-Process -Id $srvProc.Id -Force -ErrorAction SilentlyContinue }
            Stop-Strata | Out-Null
        }
    }
}

Stop-Strata | Out-Null
ConvertTo-Json -InputObject $allRows -Depth 6 | Set-Content $summaryPath -Encoding utf8
Write-Host "summary: $summaryPath"
Write-Host "log: $runLog"
