<#
  T4 - Strata 0.2.33 (engine 0.1.83) DFlash2 vs MTP, same prompt (UD-IQ4_XS, int8 KV).

  For each cell (context arm x drafter arm):
    - derive a run config from the tuned base config (strata-qwen4-35b-a3b-ud-iq4_xs.json),
      changing only --max-context and "drafting" ("dflash2" or "off" = MTP sidecar on)
    - start serve\server.py, wait ready, check the server/engine log for the drafter
    - run scripts\bench-strata.py N times (unique nonce, prose question, 368 tokens)
    - record nvidia-smi VRAM after load and after each run, and the engine's own summary line
    - stop server + engine, wait for VRAM to return to idle

  Example:
    .\scripts\t4-dflash2.ps1 -Cells 128k,256k -Arms dflash2,mtp -Runs 3
#>
param(
    [int]$Port = 18099,
    [string[]]$Cells = @('128k', '256k'),
    [string[]]$Arms = @('dflash2', 'mtp'),
    [int]$Runs = 3,
    [string]$Tag = 't4'
)

$ErrorActionPreference = 'Stop'
$Root    = Split-Path -Parent $PSScriptRoot
$ResDir  = Join-Path $Root 'results'
$LogDir  = Join-Path $Root 'logs'
$CfgDir  = Join-Path $LogDir 'configs'
$Py      = 'C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\python\python.exe'
$Server  = 'C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\serve\server.py'
$SrvCwd  = 'C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83'
$BaseCfg = 'D:\Github\qwen3.8\Strata\strata-qwen4-35b-a3b-ud-iq4_xs.json'
$ModelId = 'qwen4-35b-a3b-ud-iq4_xs'
$Question = 'Ignore the handbook. Write roughly 350 words of continuous prose about scheduling long prompts on a single GPU. Keep writing.'
New-Item -ItemType Directory -Force -Path $ResDir, $LogDir, $CfgDir | Out-Null

$CellDefs = @{
    '128k' = @{ Ctx = 131072; Chars = 615000 }
    '256k' = @{ Ctx = 262144; Chars = 1200000 }
}

function Stop-Strata {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -in 'strata.exe', 'strata-vision.exe' -and $_.CommandLine -match 'qwen4' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'serve\\server\.py' -and $_.CommandLine -match "18099|strata-qwen4" } |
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

$allRows = @()
foreach ($cell in $Cells) {
    if (-not $CellDefs.ContainsKey($cell)) { throw "unknown cell $cell" }
    $cd = $CellDefs[$cell]
    foreach ($arm in $Arms) {
        $name = "$Tag-iq4xs-$arm-$cell"
        Write-Host "===== $name  ctx=$($cd.Ctx) chars=$($cd.Chars) drafting=$arm =====" -ForegroundColor Cyan
        Stop-Strata

        $cfg = Get-Content $BaseCfg -Raw | ConvertFrom-Json
        Set-Arg $cfg.args '--max-context' "$($cd.Ctx)"
        if ($cfg.args_written) { Set-Arg $cfg.args_written '--max-context' "$($cd.Ctx)" }
        $cfg.cwd = $SrvCwd
        $cfg.log = Join-Path $LogDir "$name.engine.log"
        if ($arm -eq 'dflash2') { $cfg.drafting = 'dflash2' } else { $cfg.drafting = 'off' }
        $cellCfg = Join-Path $CfgDir "$name.json"
        $cfg | ConvertTo-Json -Depth 20 | Set-Content $cellCfg -Encoding utf8

        $srvLog = Join-Path $LogDir "$name-server.log"
        $srvErr = Join-Path $LogDir "$name-server.err"
        $proc = Start-Process -FilePath $Py -ArgumentList @($Server, '--engine', 'strata', '--config', $cellCfg, '--port', "$Port") `
                              -WorkingDirectory $SrvCwd -PassThru -WindowStyle Hidden `
                              -RedirectStandardOutput $srvLog -RedirectStandardError $srvErr

        $ready = $false
        for ($i = 0; $i -lt 180; $i++) {
            Start-Sleep -Seconds 2
            try { $null = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -TimeoutSec 3; $ready = $true; break } catch { }
            if ($proc.HasExited) { break }
        }
        if (-not $ready) {
            Write-Host "  did not start; see $srvErr / $srvLog" -ForegroundColor Red
            if (Test-Path $srvLog) { Get-Content $srvLog -Tail 15 | ForEach-Object { "  srv| $_" } }
            if (Test-Path $srvErr) { Get-Content $srvErr -Tail 15 | ForEach-Object { "  err| $_" } }
            $allRows += [pscustomobject]@{ cell = $name; arm = $arm; ctx = $cd.Ctx; ok = $false }
            continue
        }
        Start-Sleep -Seconds 3
        $vramLoad = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        $draftLine = (Select-String -Path $srvLog -Pattern 'drafting:' | Select-Object -First 3 | ForEach-Object { $_.Line.Trim() }) -join ' | '
        $engHead = ''
        if (Test-Path $cfg.log) {
            $engHead = (Select-String -Path $cfg.log -Pattern 'draft|DFlash|free with everything loaded' | Select-Object -First 8 | ForEach-Object { $_.Line.Trim() }) -join ' | '
        }
        Write-Host "  ready; vram_load=$vramLoad MiB"
        Write-Host "  server: $draftLine"
        Write-Host "  engine: $engHead"

        for ($r = 1; $r -le $Runs; $r++) {
            $nonce = [guid]::NewGuid().ToString('N').Substring(0, 12)
            $out = Join-Path $ResDir "$name-run$r.json"
            $benchArgs = @(
                (Join-Path $PSScriptRoot 'bench-strata.py'),
                '--url', "http://127.0.0.1:$Port", '--model', $ModelId, '--label', "$name-run$r",
                '--target-chars', "$($cd.Chars)", '--max-tokens', '368',
                '--nonce', $nonce, '--question', ('"' + $Question + '"'), '--out', $out,
                '--engine-label', "strata 0.1.83 iq4xs $arm"
            )
            & $Py @benchArgs | Out-Null
            if ($LASTEXITCODE -ne 0 -or -not (Test-Path $out)) {
                Write-Host "  run $r failed" -ForegroundColor Red
                $allRows += [pscustomobject]@{ cell = $name; arm = $arm; ctx = $cd.Ctx; run = $r; ok = $false }
                continue
            }
            $rb = Get-Content $out -Raw | ConvertFrom-Json
            $vram = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
            $engLine = ''
            if (Test-Path $cfg.log) {
                $engLine = (Select-String -Path $cfg.log -Pattern 'strata serve: prompt ' | Select-Object -Last 1 | ForEach-Object { $_.Line.Trim() })
            }
            Write-Host ("  run {0}: prompt={1} ctok={2} prefill={3} decode={4} vram={5} | {6}" -f $r, $rb.prompt_tokens, $rb.completion_tokens, $rb.prefill_tok_s, $rb.decode_tok_s, $vram, $engLine) -ForegroundColor Green
            $allRows += [pscustomobject]@{
                cell = $name; arm = $arm; ctx = $cd.Ctx; run = $r; ok = $true
                prompt_tokens = $rb.prompt_tokens; completion_tokens = $rb.completion_tokens
                prefill = $rb.prefill_tok_s; decode = $rb.decode_tok_s
                vram_mib = $vram; vram_load_mib = $vramLoad
                draft_line = $draftLine; engine_prompt_line = $engLine; file = $out
            }
        }
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
}

Stop-Strata
$outSummary = Join-Path $ResDir "$Tag-summary.json"
$allRows | ConvertTo-Json -Depth 5 | Set-Content $outSummary -Encoding utf8
Write-Host ''
$allRows | Format-Table -AutoSize | Out-String | Write-Host
Write-Host "summary: $outSummary"
