<#
  T4 greedy identity check - DFlash2 vs MTP, IQ4_XS, ctx 131072.

  Reuses the T4 cell configs logs\configs\t4-iq4xs-dflash2-128k.json and
  logs\configs\t4-iq4xs-mtp-128k.json. Starts each arm, runs
  scripts\t4-greedy.py for the short arithmetic prompt and the 615,000-char
  handbook question (temperature 0.0), saves JSONs under results\, stops the
  server, then compares answers byte-for-byte.
#>
param(
    [int]$Port = 18099,
    [int]$Chars = 615000,
    [int]$MaxTokens = 256,
    [string]$Tag = 't4greedy'
)

$ErrorActionPreference = 'Stop'
$Root   = Split-Path -Parent $PSScriptRoot
$ResDir = Join-Path $Root 'results'
$LogDir = Join-Path $Root 'logs'
$CfgDir = Join-Path $LogDir 'configs'
$Py     = 'C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\python\python.exe'
$Server = 'C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83\serve\server.py'
$SrvCwd = 'C:\Users\MSI\AppData\Local\Strata\terminal\0.1.83'
$ModelId = 'qwen4-35b-a3b-ud-iq4_xs'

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

foreach ($arm in @('dflash2', 'mtp')) {
    $armName = if ($arm -eq 'dflash2') { 'dflash2' } else { 'mtp' }
    $cfgPath = Join-Path $CfgDir "t4-iq4xs-$arm-128k.json"
    if (-not (Test-Path $cfgPath)) { throw "missing T4 config: $cfgPath" }
    $cfg = Get-Content $cfgPath -Raw | ConvertFrom-Json
    $cfg.log = Join-Path $LogDir "$Tag-$arm.engine.log"
    $cfgOut = Join-Path $CfgDir "$Tag-$arm.json"
    $cfg | ConvertTo-Json -Depth 20 | Set-Content $cfgOut -Encoding utf8
    Write-Host "===== greedy arm: $arm ($cfgOut) =====" -ForegroundColor Cyan
    Stop-Strata
    $srvLog = Join-Path $LogDir "$Tag-$arm-server.log"
    $srvErr = Join-Path $LogDir "$Tag-$arm-server.err"
    $proc = Start-Process -FilePath $Py -ArgumentList @($Server, '--engine', 'strata', '--config', $cfgOut, '--port', "$Port") `
                          -WorkingDirectory $SrvCwd -PassThru -WindowStyle Hidden `
                          -RedirectStandardOutput $srvLog -RedirectStandardError $srvErr
    $ready = $false
    for ($i = 0; $i -lt 180; $i++) {
        Start-Sleep -Seconds 2
        try { $null = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -TimeoutSec 3; $ready = $true; break } catch { }
        if ($proc.HasExited) { break }
    }
    if (-not $ready) {
        if (Test-Path $srvLog) { Get-Content $srvLog -Tail 15 | ForEach-Object { "  srv| $_" } }
        if (Test-Path $srvErr) { Get-Content $srvErr -Tail 15 | ForEach-Object { "  err| $_" } }
        throw "server did not become ready for $arm"
    }
    Start-Sleep -Seconds 2
    foreach ($case in @('short', 'long')) {
        $out = Join-Path $ResDir "$Tag-$arm-$case.json"
        $gargs = @(
            (Join-Path $PSScriptRoot 't4-greedy.py'),
            '--url', "http://127.0.0.1:$Port", '--model', $ModelId,
            '--case', $case, '--chars', "$Chars", '--max-tokens', "$MaxTokens", '--out', $out
        )
        & $Py @gargs
        if ($LASTEXITCODE -ne 0) { throw "greedy $case failed for $arm" }
    }
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    Stop-Strata
}

$cmp = & $Py -c @"
import json, os
root = r'$ResDir'
tag = r'$Tag'
out = {}
for case in ('short', 'long'):
    a = json.load(open(os.path.join(root, f'{tag}-dflash2-{case}.json'), encoding='utf-8'))
    b = json.load(open(os.path.join(root, f'{tag}-mtp-{case}.json'), encoding='utf-8'))
    out[case] = {
        'answer_identical': a['answer'] == b['answer'],
        'reasoning_identical': a['reasoning'] == b['reasoning'],
        'dflash2_answer_chars': a['answer_chars'], 'mtp_answer_chars': b['answer_chars'],
        'dflash2_completion_tokens': a['completion_tokens'], 'mtp_completion_tokens': b['completion_tokens'],
        'dflash2_prompt_tokens': a['prompt_tokens'], 'mtp_prompt_tokens': b['prompt_tokens'],
        'dflash2_reasoning_chars': a['reasoning_chars'], 'mtp_reasoning_chars': b['reasoning_chars'],
    }
json.dump(out, open(os.path.join(root, f'{tag}-compare.json'), 'w', encoding='utf-8'), indent=2)
print(json.dumps(out, indent=2))
"@
Write-Host $cmp
