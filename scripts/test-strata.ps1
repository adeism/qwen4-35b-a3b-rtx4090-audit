<#
  test-strata.ps1 - run a matrix of Strata configurations, one at a time.

  Each config: stop whatever listens on the port, start Strata with that
  configuration, wait for /v1/models, run TWO requests (48 and 368 tokens) with
  a nonce in FRONT of the document, then compute decode from the difference.
  Differencing avoids the buffering artefact that made a naive stream split
  report 693 tok/s.

  Writes results\<name>-a.json, results\<name>-b.json and results\strata-summary.json.
#>
param(
    [int]$Port = 18099,
    [string[]]$Only = @()
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Strata = 'C:\Users\MSI\AppData\Local\Strata\terminal\current\bin\strata.cmd'
$Snap = 'C:\Users\MSI\.cache\huggingface\hub\models--unsloth--Qwen4-35B-A3B-GGUF\snapshots\85a51187d937d87d799be9a10fa30732ee31432c'
$Gguf = @{
    'UD-IQ4_XS' = Join-Path $Snap 'UD-IQ4_XS'
    'UD-Q4_K_XL' = Join-Path $Snap 'UD-Q4_K_XL'
}
$Py = 'C:\Users\MSI\.gemini\antigravity-ide\scratch\hermes-agent-project\hermes-agent\venv\Scripts\python.exe'
$ResDir = Join-Path $Root 'results'
$LogDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $ResDir, $LogDir | Out-Null

$Question = 'Ignore the handbook. Write roughly 350 words of continuous prose about scheduling long prompts on a single GPU. Keep writing.'

# name, model, ctx, kv, mtp, chars
$Configs = @(
    @{ Name = 's128-iq4-int8-mtpoff'; Model = 'UD-IQ4_XS';  Ctx = 131072; Kv = 'int8';  Mtp = 'off'; Chars = 615000 },
    @{ Name = 's128-iq4-int8-mtpon';  Model = 'UD-IQ4_XS';  Ctx = 131072; Kv = 'int8';  Mtp = 'on';  Chars = 615000 },
    @{ Name = 's128-iq4-fp16-mtpon';  Model = 'UD-IQ4_XS';  Ctx = 131072; Kv = 'fp16';  Mtp = 'on';  Chars = 615000 },
    @{ Name = 's128-q4kxl-int8-mtpon'; Model = 'UD-Q4_K_XL'; Ctx = 131072; Kv = 'int8'; Mtp = 'on';  Chars = 615000 },
    @{ Name = 's256-iq4-int8-mtpoff'; Model = 'UD-IQ4_XS';  Ctx = 262144; Kv = 'int8';  Mtp = 'off'; Chars = 1200000 },
    @{ Name = 's256-iq4-int8-mtpon';  Model = 'UD-IQ4_XS';  Ctx = 262144; Kv = 'int8';  Mtp = 'on';  Chars = 1200000 },
    @{ Name = 's256-iq4-q4_0-mtpon';  Model = 'UD-IQ4_XS';  Ctx = 262144; Kv = 'q4_0';  Mtp = 'on';  Chars = 1200000 }
)
if ($Only.Count -gt 0) { $Configs = $Configs | Where-Object { $Only -contains $_.Name } }

function Stop-All {
    $c = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    foreach ($x in $c) { Stop-Process -Id $x.OwningProcess -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -Filter "Name='strata.exe'" -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match 'bench-strata\.py' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        $freed = [int](& nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | Select-Object -First 1)
        if ($freed -gt 18000) { break }
    }
}

$summary = @()
foreach ($c in $Configs) {
    Write-Host "===== $($c.Name)  $($c.Model) ctx=$($c.Ctx) kv=$($c.Kv) mtp=$($c.Mtp) ====="
    Stop-All

    $a = @(
        'install', '--family', 'qwen4-35b-a3b',
        '--model', $c.Model, '--gguf-dir', $Gguf[$c.Model],
        '--context', "$($c.Ctx)", '--kv', $c.Kv, '--ple', 'q4',
        '--effort', 'high', '--mtp', $c.Mtp, '--parallel', '1',
        '--vram-reserve-mib', '512', '--vision', 'yes',
        '--port', "$Port", '--yes'
    )
    $outLog = Join-Path $LogDir "$($c.Name)-server.log"
    $errLog = Join-Path $LogDir "$($c.Name)-server.err"
    $proc = Start-Process -FilePath $Strata -ArgumentList $a -PassThru `
                          -RedirectStandardOutput $outLog -RedirectStandardError $errLog `
                          -WindowStyle Hidden

    $ready = $false
    for ($i = 0; $i -lt 120; $i++) {
        Start-Sleep -Seconds 3
        try { $null = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -TimeoutSec 3; $ready = $true; break } catch { }
        if ($proc.HasExited) { break }
    }
    if (-not $ready) {
        Write-Host "  did not start; see $errLog" -ForegroundColor Red
        $tail = Get-Content $errLog -ErrorAction SilentlyContinue | Select-Object -Last 3
        $tail | ForEach-Object { "    $_" }
        $summary += [pscustomobject]@{ name = $c.Name; model = $c.Model; ctx = $c.Ctx; kv = $c.Kv; mtp = $c.Mtp; ok = $false }
        continue
    }

    $n1 = [guid]::NewGuid().ToString('N').Substring(0, 12)
    $ja = Join-Path $ResDir "$($c.Name).json"
    $ba = @(
        (Join-Path $PSScriptRoot 'bench-strata.py'),
        '--url', "http://127.0.0.1:$Port", '--label', $c.Name,
        '--target-chars', "$($c.Chars)", '--max-tokens', '368',
        '--nonce', $n1, '--question', ('"' + $Question + '"'), '--out', $ja
    )
    $berr = Join-Path $LogDir "$($c.Name)-bench.err"
    Start-Process -FilePath $Py -ArgumentList $ba -Wait -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $LogDir "$($c.Name)-bench.log") `
        -RedirectStandardError $berr | Out-Null

    if (Test-Path $ja) {
        $rb = Get-Content $ja -Raw -Encoding utf8 | ConvertFrom-Json
        $vram = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        Write-Host ("  prompt={0} prefill={1} decode={2} vram={3}" -f $rb.prompt_tokens, $rb.prefill_tok_s, $rb.decode_tok_s, $vram)
        $summary += [pscustomobject]@{
            name = $c.Name; model = $c.Model; ctx = $c.Ctx; kv = $c.Kv; mtp = $c.Mtp
            prompt_tokens = $rb.prompt_tokens; prefill = $rb.prefill_tok_s
            decode = $rb.decode_tok_s; vram = $vram; ok = $true
        }
    } else {
        Write-Host "  benchmark produced no JSON" -ForegroundColor Red
        Get-Content $berr -ErrorAction SilentlyContinue | Select-Object -Last 4 | ForEach-Object { "    $_" }
        $summary += [pscustomobject]@{ name = $c.Name; model = $c.Model; ctx = $c.Ctx; kv = $c.Kv; mtp = $c.Mtp; ok = $false }
    }
}

Stop-All
$summary | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $ResDir 'strata-summary.json') -Encoding utf8
Write-Host ''
$summary | Format-Table -AutoSize | Out-String | Write-Host
