<#
.SYNOPSIS
  Re-run the Strata configuration matrix against the current machine state.

.DESCRIPTION
  Unlike test-strata.ps1, this does NOT run `strata install` per cell: the packs
  are already installed, and installing again would overwrite the serving
  configs with the installer defaults (kv-resident 32768, reserve 1024).
  Instead it derives a temporary config from the tuned base config
  (D:\Github\qwen3.8\Strata\strata-qwen4-*.json), changing only the cell's
  variables (--max-context, --kv, MTP on/off), starts serve\server.py, runs
  bench-strata.py, records the result, and stops everything.

  Results go to results\<name>.json and results\retest-summary.json; each
  temp config is kept under logs\configs for inspection.

.EXAMPLE
  .\scripts\retest-strata.ps1
  .\scripts\retest-strata.ps1 -Only s128-iq4-int8-mtpon
#>
param(
    [int]$Port = 18099,
    [string[]]$Only = @(),
    [string]$Tag = 'retest'
)

$ErrorActionPreference = 'Stop'
$Root    = Split-Path -Parent $PSScriptRoot
$ResDir  = Join-Path $Root 'results'
$LogDir  = Join-Path $Root 'logs'
$CfgDir  = Join-Path $LogDir 'configs'
$Py      = 'C:\Users\MSI\AppData\Local\Strata\terminal\current\python\python.exe'
$Server  = 'C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\serve\server.py'
$SrvCwd  = 'C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83'
$BaseCfg = @{
    'UD-IQ4_XS'  = 'D:\Github\qwen3.8\Strata\strata-qwen4-35b-a3b-ud-iq4_xs.json'
    'UD-Q4_K_XL' = 'D:\Github\qwen3.8\Strata\strata-qwen4-35b-a3b-ud-q4_k_xl.json'
}
New-Item -ItemType Directory -Force -Path $ResDir, $LogDir, $CfgDir | Out-Null

$ModelIds = @{
    'UD-IQ4_XS'  = 'qwen4-35b-a3b-ud-iq4_xs'
    'UD-Q4_K_XL' = 'qwen4-35b-a3b-ud-q4_k_xl'
}

$Question = 'Ignore the handbook. Write roughly 350 words of continuous prose about scheduling long prompts on a single GPU. Keep writing.'

$Configs = @(
    @{ Name = 's128-iq4-int8-mtpoff';  Model = 'UD-IQ4_XS';  Ctx = 131072; Kv = 'int8';  Mtp = 'off'; Chars = 615000 },
    @{ Name = 's128-iq4-int8-mtpon';   Model = 'UD-IQ4_XS';  Ctx = 131072; Kv = 'int8';  Mtp = 'on';  Chars = 615000 },
    @{ Name = 's128-iq4-fp16-mtpon';   Model = 'UD-IQ4_XS';  Ctx = 131072; Kv = 'fp16';  Mtp = 'on';  Chars = 615000 },
    @{ Name = 's128-q4kxl-int8-mtpon'; Model = 'UD-Q4_K_XL'; Ctx = 131072; Kv = 'int8';  Mtp = 'on';  Chars = 615000 },
    @{ Name = 's256-iq4-int8-mtpoff';  Model = 'UD-IQ4_XS';  Ctx = 262144; Kv = 'int8';  Mtp = 'off'; Chars = 1200000 },
    @{ Name = 's256-iq4-int8-mtpon';   Model = 'UD-IQ4_XS';  Ctx = 262144; Kv = 'int8';  Mtp = 'on';  Chars = 1200000 },
    @{ Name = 's256-iq4-q4_0-mtpon';   Model = 'UD-IQ4_XS';  Ctx = 262144; Kv = 'q4_0';  Mtp = 'on';  Chars = 1200000 }
    @{ Name = 's256-q4kxl-int8-mtpon'; Model = 'UD-Q4_K_XL'; Ctx = 262144; Kv = 'int8';  Mtp = 'on';  Chars = 1200000 }
)
if ($Only.Count -gt 0) { $Configs = $Configs | Where-Object { $Only -contains $_.Name } }

function Stop-Strata {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -in 'strata.exe', 'strata-vision.exe' -and $_.CommandLine -match 'qwen4' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'serve\\server\.py' -and $_.CommandLine -match "18099|strata-qwen4" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    for ($i = 0; $i -lt 60; $i++) {
        $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        if ($used -lt 2000) { break }
        Start-Sleep -Milliseconds 500
    }
}

function Set-Arg {
    param($Seq, [string]$Key, [string]$Value, [switch]$AddIfMissing)
    for ($i = 0; $i -lt $Seq.Count - 1; $i++) {
        if ($Seq[$i] -eq $Key) { $Seq[$i + 1] = $Value; return }
    }
    if ($AddIfMissing) { $Seq.Add($Key) | Out-Null; $Seq.Add($Value) | Out-Null }
}

$summary = @()
foreach ($c in $Configs) {
    Write-Host "===== $($c.Name)  $($c.Model) ctx=$($c.Ctx) kv=$($c.Kv) mtp=$($c.Mtp) =====" -ForegroundColor Cyan
    Stop-Strata

    $cfg = Get-Content $BaseCfg[$c.Model] -Raw | ConvertFrom-Json
    Set-Arg $cfg.args '--max-context' "$($c.Ctx)"
    Set-Arg $cfg.args '--kv' $c.Kv
    if ($cfg.args_written) {
        Set-Arg $cfg.args_written '--max-context' "$($c.Ctx)"
        Set-Arg $cfg.args_written '--kv' $c.Kv
    }
    $cfg.cwd = $SrvCwd
    $cfg.qwen4_mtp_mode = $c.Mtp
    $cellCfg = Join-Path $CfgDir "$($c.Name).json"
    $cfg | ConvertTo-Json -Depth 20 | Set-Content $cellCfg -Encoding utf8

    $proc = Start-Process -FilePath $Py -ArgumentList @($Server, '--engine', 'strata', '--config', $cellCfg, '--port', "$Port") `
                          -WorkingDirectory $SrvCwd -PassThru -WindowStyle Hidden `
                          -RedirectStandardOutput (Join-Path $LogDir "$($c.Name)-server.log") `
                          -RedirectStandardError  (Join-Path $LogDir "$($c.Name)-server.err")

    $ready = $false
    for ($i = 0; $i -lt 150; $i++) {
        Start-Sleep -Seconds 2
        try { $null = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -TimeoutSec 3; $ready = $true; break } catch { }
        if ($proc.HasExited) { break }
    }
    if (-not $ready) {
        Write-Host "  did not start; see logs\$($c.Name)-server.err" -ForegroundColor Red
        $summary += [pscustomobject]@{ name = $c.Name; model = $c.Model; ctx = $c.Ctx; kv = $c.Kv; mtp = $c.Mtp; ok = $false }
        continue
    }

    $nonce = [guid]::NewGuid().ToString('N').Substring(0, 12)
    $out = Join-Path $ResDir "$Tag-$($c.Name).json"
    $benchArgs = @(
        (Join-Path $PSScriptRoot 'bench-strata.py'),
        '--url', "http://127.0.0.1:$Port", '--model', $ModelIds[$c.Model], '--label', $c.Name,
        '--target-chars', "$($c.Chars)", '--max-tokens', '368',
        '--nonce', $nonce, '--question', ('"' + $Question + '"'), '--out', $out,
        '--engine-label', $Tag
    )
    & $Py @benchArgs
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $out)) {
        Write-Host "  benchmark failed" -ForegroundColor Red
        $summary += [pscustomobject]@{ name = $c.Name; model = $c.Model; ctx = $c.Ctx; kv = $c.Kv; mtp = $c.Mtp; ok = $false }
        continue
    }

    $rb = Get-Content $out -Raw | ConvertFrom-Json
    $vram = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
    Write-Host ("  prompt={0} prefill={1} decode={2} vram={3}" -f $rb.prompt_tokens, $rb.prefill_tok_s, $rb.decode_tok_s, $vram) -ForegroundColor Green
    $summary += [pscustomobject]@{
        name = $c.Name; model = $c.Model; ctx = $c.Ctx; kv = $c.Kv; mtp = $c.Mtp
        prompt_tokens = $rb.prompt_tokens; prefill = $rb.prefill_tok_s
        decode = $rb.decode_tok_s; vram_mib = $vram; ok = $true
    }
}

Stop-Strata
$outSummary = Join-Path $ResDir "$Tag-summary.json"
$summary | ConvertTo-Json -Depth 4 | Set-Content $outSummary -Encoding utf8
Write-Host ''
$summary | Format-Table -AutoSize | Out-String | Write-Host
Write-Host "summary: $outSummary"
