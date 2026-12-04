<#
  bench.ps1 - run one long-context benchmark point against a running llama-server.

  Sequences: starts a resource sampler, runs a single request, stops the
  sampler, then merges the throughput and resource peaks into one JSON file.

  Never starts a server. Point -Url at an already-running llama-server.

  Example:
    .\scripts\bench.ps1 -Label q4kxl-128k -TargetTokens 120000 `
        -Url http://127.0.0.1:18936 -KeyFile .\api-key.txt -LlamaPid 12345
#>
param(
    [Parameter(Mandatory = $true)][string]$Label,
    [Parameter(Mandatory = $true)][int]$TargetTokens,
    [Parameter(Mandatory = $true)][int]$LlamaPid,
    [string]$Url = 'http://127.0.0.1:18936',
    [string]$KeyFile = '',
    [int]$NPredict = 128,
    [int]$Seed = 1234,
    [string]$Python = '',
    [int]$IntervalMs = 1000
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$resultsDir = Join-Path $root 'results'
$logsDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $resultsDir, $logsDir | Out-Null

# --- resolve python -------------------------------------------------------
if (-not $Python) {
    $candidates = @(
        'C:\Users\MSI\.gemini\antigravity-ide\scratch\hermes-agent-project\hermes-agent\venv\Scripts\python.exe',
        (Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source),
        (Get-Command py -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source)
    ) | Where-Object { $_ -and (Test-Path $_) }
    if (-not $candidates) { throw 'No python interpreter found. Pass -Python.' }
    $Python = $candidates[0]
}

# --- resolve api key ------------------------------------------------------
$key = ''
if ($KeyFile -and (Test-Path $KeyFile)) { $key = (Get-Content $KeyFile -Raw).Trim() }

$outJson = Join-Path $resultsDir "$Label.json"
$csv     = Join-Path $logsDir "$Label-resources.csv"
$summary = Join-Path $logsDir "$Label-summary.json"
$stop    = Join-Path $logsDir "$Label.stop"

Remove-Item $stop, $summary, $csv -ErrorAction SilentlyContinue

Write-Host "== $Label ==" -ForegroundColor Cyan
Write-Host "target=$TargetTokens tokens  n_predict=$NPredict  url=$Url  pid=$LlamaPid"

# --- start sampler --------------------------------------------------------
$samplerArgs = @(
    '-NoProfile', '-ExecutionPolicy', 'Bypass',
    '-File', (Join-Path $PSScriptRoot 'sample-resources.ps1'),
    '-LlamaPid', $LlamaPid,
    '-Out', $csv,
    '-Summary', $summary,
    '-StopFile', $stop,
    '-IntervalMs', $IntervalMs
)
$sampler = Start-Process -FilePath 'powershell.exe' -ArgumentList $samplerArgs -PassThru -WindowStyle Hidden

Start-Sleep -Milliseconds 800

# --- run the single benchmark request ------------------------------------
$benchArgs = @(
    (Join-Path $PSScriptRoot 'bench.py'),
    '--url', $Url,
    '--target-tokens', $TargetTokens,
    '--n-predict', $NPredict,
    '--label', $Label,
    '--out', $outJson,
    '--seed', $Seed
)
if ($key) { $benchArgs += @('--key', $key) }

& $Python @benchArgs
$benchExit = $LASTEXITCODE

# --- stop sampler ---------------------------------------------------------
New-Item -ItemType File -Force -Path $stop | Out-Null
$sampler | Wait-Process -Timeout 30 -ErrorAction SilentlyContinue
if (-not $sampler.HasExited) { $sampler | Stop-Process -Force -ErrorAction SilentlyContinue }
Remove-Item $stop -ErrorAction SilentlyContinue

if ($benchExit -ne 0) { throw "bench.py failed with exit code $benchExit" }

# --- merge ---------------------------------------------------------------
if (Test-Path $summary) {
    $res = Get-Content $outJson -Raw | ConvertFrom-Json
    $peak = Get-Content $summary -Raw | ConvertFrom-Json
    $res | Add-Member -NotePropertyName peak_gpu_used_mib  -NotePropertyValue $peak.peak_gpu_used_mib  -Force
    $res | Add-Member -NotePropertyName peak_llama_vram_mib -NotePropertyValue $peak.peak_llama_vram_mib -Force
    $res | Add-Member -NotePropertyName peak_proc_ws_mib   -NotePropertyValue $peak.peak_proc_ws_mib   -Force
    $res | Add-Member -NotePropertyName ram_total_mib      -NotePropertyValue $peak.ram_total_mib      -Force
    $res | Add-Member -NotePropertyName ram_used_peak_mib  -NotePropertyValue $peak.ram_used_peak_mib  -Force
    $res | ConvertTo-Json -Depth 6 | Set-Content -Path $outJson -Encoding utf8 -NoNewline

    Write-Host ''
    Write-Host ("prompt={0} tok  prefill={1:N1} tok/s  decode={2:N1} tok/s" -f `
        $res.prompt_tokens, $res.prefill_tok_s, $res.decode_tok_s) -ForegroundColor Green
    Write-Host ("peak VRAM={0:N0} MiB (llama {1:N0} MiB)  peak RAM used={2:N0} MiB" -f `
        $peak.peak_gpu_used_mib, $peak.peak_llama_vram_mib, $peak.ram_used_peak_mib) -ForegroundColor Green
} else {
    Write-Warning "sampler summary missing; throughput recorded without resource peaks."
}

Write-Host "result: $outJson"
