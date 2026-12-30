<#
  t16-q4kxl-v35-ab.ps1 - T16 A/B: UD-Q4_K_XL old revision (3260a77d / 85a51187)
  vs Unsloth Dynamic v3.5 (e1bd2361) on Strata 0.2.47 (Qwen4 engine 0.1.99).

  Both variants are staged on D:\StrataModels\q4kxl-v35\<old|new>:
    trunk40.gguf       qwen4_split_gguf.py from shard 1
    pack\              iq_pack.py --compat-bf16 from trunk40.gguf (same tool 0.1.99)
  Shared: shard 2 (PLE table, identical oid 419b9385...), mmproj-BF16, expert profile,
  mtp-rt-blk40 (blk.40 tensor bytes are identical in old/new shard 1), dflash2 pack.

  Same prompt builder + prose question + 368-token cell as T14; unique 12-hex nonce
  per run; one server at a time; stops engine between arms and waits for idle VRAM.
#>
param(
    [string[]]$Variants = @('old', 'new'),
    [string[]]$Cells = @('128k', '256k'),
    [string[]]$Arms = @('dflash2', 'mtp'),
    [int]$Runs = 3,
    [string]$Tag = 't16',
    [int]$Port = 18099
)

$ErrorActionPreference = 'Stop'
$Root   = Split-Path -Parent $PSScriptRoot
$ResDir = Join-Path $Root 'results\qwen4-2026-12'
$LogDir = Join-Path $Root 'logs'
$CfgDir = Join-Path $LogDir 'configs'
New-Item -ItemType Directory -Force -Path $ResDir, $LogDir, $CfgDir | Out-Null

$Ctrl   = Join-Path $env:LOCALAPPDATA 'Strata\components\control\0.1.99'
$Eng    = Join-Path $env:LOCALAPPDATA 'Strata\components\shapes\q4_lite\engine\0.1.99-windows-x86_64-cuda-cuda13'
$Py     = Join-Path $Ctrl 'python\python.exe'
$Server = Join-Path $Ctrl 'serve\server.py'
$Vision = Join-Path $Eng 'strata-vision.exe'
$Stage  = 'D:\StrataModels\q4kxl-v35'
$Shard2 = 'C:\Users\MSI\polystrata-models\UD-Q4_K_XL\Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf'
$Common = 'C:\StrataModels\models\qwen4-35b-a3b'
$Question = 'Ignore the handbook. Write roughly 350 words of continuous prose about scheduling long prompts on a single GPU. Keep writing.'

foreach ($p in $Py, $Server, $Vision, $Shard2,
               (Join-Path $Common 'expert-profile-40x256.bin'),
               (Join-Path $Common 'mmproj-BF16.gguf'),
               (Join-Path $Common 'mtp-rt-blk40')) {
    if (-not (Test-Path $p)) { throw "Missing required file: $p" }
}

$CellDefs = @{
    '128k' = @{ Ctx = 131072; Chars = 615000 }
    '256k' = @{ Ctx = 262144; Chars = 1200000 }
}

$VariantDefs = @{
    'old' = @{
        Model = 'qwen4-35b-a3b-ud-q4_k_xl-old'
        Pack  = (Join-Path $Stage 'old\pack')
        Trunk = (Join-Path $Stage 'old\trunk40.gguf')
        Label = 'UD-Q4_K_XL-old rev 3260a77d'
    }
    'new' = @{
        Model = 'qwen4-35b-a3b-ud-q4_k_xl-v35'
        Pack  = (Join-Path $Stage 'new\pack')
        Trunk = (Join-Path $Stage 'new\trunk40.gguf')
        Label = 'UD-Q4_K_XL-v3.5 rev e1bd2361'
    }
}

foreach ($v in $Variants) {
    if (-not $VariantDefs.ContainsKey($v)) { throw "unknown variant $v" }
    $vd = $VariantDefs[$v]
    foreach ($p in (Join-Path $vd.Pack 'dense.bin'), $vd.Trunk, (Join-Path $vd.Pack 'tokenizer')) {
        if (-not (Test-Path $p)) { throw "Missing staged file: $p" }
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

$allRows = New-Object System.Collections.ArrayList
$summaryPath = Join-Path $ResDir "$Tag-summary.json"
$runLog = Join-Path $LogDir "$Tag-run.log"
"T16 Strata 0.2.47 engine 0.1.99 Q4_K_XL old vs v3.5 run $(Get-Date -Format o)" | Set-Content $runLog -Encoding utf8

foreach ($v in $Variants) {
    $vd = $VariantDefs[$v]
    foreach ($cell in $Cells) {
        if (-not $CellDefs.ContainsKey($cell)) { throw "unknown cell $cell" }
        $cd = $CellDefs[$cell]
        foreach ($arm in $Arms) {
            $name = "$Tag-$v-$arm-$cell"
            $msg = "===== $name ctx=$($cd.Ctx) chars=$($cd.Chars) drafting=$arm model=$($vd.Model) ====="
            Write-Host $msg -ForegroundColor Cyan
            Add-Content $runLog $msg -Encoding utf8
            Stop-Strata | Out-Null

            $argsList = @(
                '--pack', $vd.Pack,
                '--native', $vd.Trunk,
                '--native-dense-gguf', $vd.Trunk,
                '--ple-gguf', $Shard2,
                '--expert-profile', (Join-Path $Common 'expert-profile-40x256.bin'),
                '--expert-cache', 'auto',
                '--prefill', '4096',
                '--kv', 'int8',
                '--vision',
                '--spec', '2',
                '--max-context', "$($cd.Ctx)",
                '--kv-resident', '65536',
                '--vram-reserve-mib', '512'
            )
            $engineLog = Join-Path $LogDir "$name.engine.log"
            $cfg = [ordered]@{
                exe = 'component:strata-q4-lite'
                args = $argsList
                cwd = $Ctrl
                tokenizer = (Join-Path $vd.Pack 'tokenizer')
                model_name = $vd.Model
                arch = 'qwen4exp_q4_lite'
                log = $engineLog
                lib_dirs = @()
                port = $Port
                drafting = $(if ($arm -eq 'dflash2') { 'dflash2' } else { 'off' })
                effort = 'high'
                thinking = 'on'
                reasoning_budget_tokens = 8192
                vision = [ordered]@{
                    exe = $Vision
                    mmproj = (Join-Path $Common 'mmproj-BF16.gguf')
                    model = $vd.Trunk
                    gpu = $false
                    max_tokens = 300
                    threads = 16
                }
                gpu = 0
                gpus_asked = $true
                shape_title = 'Qwen Qwen4-35B-A3B'
                user_args = @('--vram-reserve-mib', '512', '--prefill', '4096')
                args_written = $argsList
                qwen4_mtp = (Join-Path $Common 'mtp-rt-blk40')
                qwen4_mtp_mode = 'on'
                qwen4_mtp_spec = 3
                strict_model = $true
            }
            if ($arm -eq 'dflash2') {
                # 0.1.99 resolves the pinned Qwen4 DFlash2 pack from its own data dir; name ours explicitly
                $cfg.draft_model = 'C:\StrataModels\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack'
                $cfg.draft_tap = 'block-input'
            }
            $cellCfg = Join-Path $CfgDir "$name.json"
            $cfg | ConvertTo-Json -Depth 20 | Set-Content $cellCfg -Encoding utf8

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
                $engOk  = ($engText -match 'session is up \(engine 0\.1\.99') -and ($engText -match 'free with everything loaded')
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
                if (Test-Path $engineLog) { Get-Content $engineLog -Tail 25 | ForEach-Object { "  eng| $_" } }
                $allRows.Add([pscustomobject]@{ variant = $v; cell = $cell; arm = $arm; ctx = $cd.Ctx; ok = $false; error = 'start failed' }) | Out-Null
                ConvertTo-Json -InputObject $allRows -Depth 6 | Set-Content $summaryPath -Encoding utf8
                if (-not $srvProc.HasExited) { Stop-Process -Id $srvProc.Id -Force -ErrorAction SilentlyContinue }
                Stop-Strata | Out-Null
                continue
            }
            Start-Sleep -Seconds 2
            $vramLoad = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
            $draftLine = (Select-String -Path $srvLog -Pattern 'drafting:' | Select-Object -First 3 | ForEach-Object { $_.Line.Trim() }) -join ' | '
            $engLine = (Select-String -Path $engineLog -Pattern 'engine started:|draft layer loaded|DFlash2 drafter on|selector codebooks|free with everything loaded|every expert is in|expert' | Select-Object -First 8 | ForEach-Object { $_.Line.Trim() }) -join ' | '
            Write-Host "  ready; vram_load=$vramLoad MiB" -ForegroundColor Green
            Add-Content $runLog "  ready vram_load=$vramLoad" -Encoding utf8
            Add-Content $runLog "  server: $draftLine" -Encoding utf8
            Add-Content $runLog "  engine: $engLine" -Encoding utf8

            for ($r = 1; $r -le $Runs; $r++) {
                $nonce = [guid]::NewGuid().ToString('N').Substring(0, 12)
                $out = Join-Path $ResDir "$name-run$r.json"
                $benchArgs = @(
                    (Join-Path $PSScriptRoot 'bench-strata.py'),
                    '--url', "http://127.0.0.1:$Port", '--model', $vd.Model, '--label', "$name-run$r",
                    '--target-chars', "$($cd.Chars)", '--max-tokens', '368',
                    '--nonce', $nonce, '--question', ('"' + $Question + '"'), '--out', $out,
                    '--engine-label', "strata 0.2.47 engine 0.1.99 $v $arm"
                )
                & $Py @benchArgs | Out-Null
                if ($LASTEXITCODE -ne 0 -or -not (Test-Path $out)) {
                    $line = "  run $r failed"
                    Write-Host $line -ForegroundColor Red
                    Add-Content $runLog $line -Encoding utf8
                    $allRows.Add([pscustomobject]@{ variant = $v; cell = $cell; arm = $arm; ctx = $cd.Ctx; run = $r; ok = $false; error = 'bench failed' }) | Out-Null
                    ConvertTo-Json -InputObject $allRows -Depth 6 | Set-Content $summaryPath -Encoding utf8
                    continue
                }
                $rb = Get-Content $out -Raw | ConvertFrom-Json
                $vram = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
                $engSummary = (Select-String -Path $engineLog -Pattern 'strata serve: prompt ' | Where-Object { $_.Line -match 'reused' } | Select-Object -Last 1 | ForEach-Object { $_.Line.Trim() })
                $accNum = $null; $accDen = $null; $reused = $null
                if ($engSummary -match 'drafts accepted (\d+) of (\d+)') { $accNum = [int]$Matches[1]; $accDen = [int]$Matches[2] }
                if ($engSummary -match '= (\d+) reused') { $reused = [int]$Matches[1] }
                $line = "  run $r : prompt=$($rb.prompt_tokens) ctok=$($rb.completion_tokens) prefill=$($rb.prefill_tok_s) decode=$($rb.decode_tok_s) vram=$vram accepted=$accNum/$accDen reused=$reused | $engSummary"
                Write-Host $line -ForegroundColor Green
                Add-Content $runLog $line -Encoding utf8
                $allRows.Add([pscustomobject]@{
                    variant = $v; cell = $cell; arm = $arm; ctx = $cd.Ctx; run = $r; ok = $true
                    prompt_tokens = $rb.prompt_tokens; completion_tokens = $rb.completion_tokens
                    prefill = $rb.prefill_tok_s; decode = $rb.decode_tok_s
                    vram_mib = $vram; vram_load_mib = $vramLoad
                    accepted = $accNum; offered = $accDen; reused = $reused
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
