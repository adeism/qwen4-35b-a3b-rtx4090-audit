<#
  start_deepseek_v41.ps1 - start DeepSeek-V4.1-Flash-1214 (unsloth GGUF) on
  llama.cpp b13400 with Engram on SSD (lazy mode) and a VRAM MoE cache.

  Dry run by default. Add -Run to start. Refuses to start when the port is
  already listening. Readiness requires server log "model loaded" and
  "listening on", HTTP /health 200, VRAM >= 5000 MiB, then a 2 s pause.
  Writes logs\deepseek\<Label>.pid, -server.log, -server.err, -launch.json.

  Defaults match the measured best config on RTX 4090 24 GB + 128 GB RAM:
  -LoadMode auto (Windows CUDA pins up to RAM/2-4GiB of host experts, +64%
  decode vs explicit mmap), -MoeCacheMiB 8192, -UbatchSize 512, single slot.
  Expect ~1.4 tok/s decode and ~10-17 tok/s prefill on this machine; this is
  a feasibility/quality test profile, not an interactive one.
  Verify the CUDA 13 torch lib dir is on PATH (done below) or llama.cpp
  fails with "MoE cache requires a GPU backend".

  Model: UD-IQ3_XXS (394.7 GB, 7 shards; 233.5 GB non-Engram weights +
  161.3 GB Q6_K Engram table in shard 7). Approx 92 GB RAM+VRAM recommended.
#>
param(
    [int]$Port = 18097,
    [string]$Label = 'deepseek-v41-iq3xxs-32k',
    [int]$Context = 32768,
    [int]$MoeCacheMiB = 8192,
    [double]$MoeCacheCpuShare = 0.0,
    [int]$Threads = 16,
    [int]$BatchSize = 2048,
    [int]$UbatchSize = 512,
    [string]$LoadMode = 'auto',
    [string]$ModelDir = 'D:\llm-models\DeepSeek-V4.1-Flash-1214-GGUF\UD-IQ3_XXS',
    [string]$ModelFile = 'DeepSeek-V4.1-Flash-1214-UD-IQ3_XXS-00001-of-00007.gguf',
    [string]$LlamaServer = 'C:\Users\MSI\qwen4-a3b-bench\llama-b13400\llama-server.exe',
    [string]$CudaRuntimeDir = 'C:\Users\MSI\.unsloth\studio\unsloth_studio\Lib\site-packages\torch\lib',
    [string]$Alias = 'deepseek-v4.1-flash-1214',
    [string]$OutDir = '',
    [string[]]$ExtraArgs = @(),
    [switch]$Run
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not $OutDir) { $OutDir = Join-Path $Root 'logs\deepseek' }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
$modelPath = Join-Path $ModelDir $ModelFile

foreach ($p in @($LlamaServer, $modelPath)) {
    if (-not (Test-Path $p)) { throw "Missing required file: $p" }
}

# CUDA 13 runtime DLLs live in the Unsloth torch package; without them the
# CUDA backend fails to load ("MoE cache requires a GPU backend").
if (Test-Path (Join-Path $CudaRuntimeDir 'cudart64_13.dll')) {
    $env:PATH = $CudaRuntimeDir + ';' + $env:PATH
} else {
    Write-Host "WARNING: cudart64_13.dll not found in $CudaRuntimeDir; CUDA backend may not load." -ForegroundColor Yellow
}

$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    if ($Run) { throw "Port $Port is already in use (pid $($busy[0].OwningProcess)); refusing to start." }
    Write-Host "Port $Port is already in use (pid $($busy[0].OwningProcess))." -ForegroundColor Yellow
}

$argList = @(
    '--model', $modelPath,
    '--alias', $Alias,
    '--host', '127.0.0.1',
    '--port', "$Port",
    '--ctx-size', "$Context",
    '--parallel', '1',
    '--threads', "$Threads",
    '--threads-batch', "$Threads",
    '--batch-size', "$BatchSize",
    '--ubatch-size', "$UbatchSize",
    '--load-mode', $LoadMode,
    '--lazy-mode', 'on',
    '--override-tensor', 'per_layer_token_embd.weight=CPU',
    '-cmoe',
    '--moe-cache-mib', "$MoeCacheMiB",
    '--moe-cache-cpu-share', "$MoeCacheCpuShare",
    '--jinja',
    '--reasoning-format', 'deepseek',
    '--cache-ram', '0',
    '--temp', '1.0',
    '--top-p', '1.0',
    '--top-k', '0',
    '--min-p', '0.0',
    '--seed', '42',
    '--metrics'
) + $ExtraArgs

$serverLog = Join-Path $OutDir "$Label-server.log"
$serverErr = Join-Path $OutDir "$Label-server.err"
$pidPath   = Join-Path $OutDir "$Label.pid"
$launchPath = Join-Path $OutDir "$Label-launch.json"

Write-Host 'DeepSeek-V4.1-Flash-1214 llama.cpp server' -ForegroundColor Cyan
Write-Host "  label        : $Label"
Write-Host "  port         : $Port"
Write-Host "  context      : $Context"
Write-Host "  moe-cache    : ${MoeCacheMiB} MiB (cpu-share $MoeCacheCpuShare)"
Write-Host "  threads      : $Threads (batch $Threads), batch $BatchSize, ubatch $UbatchSize"
Write-Host "  model        : $modelPath"
Write-Host "  server       : $LlamaServer"
Write-Host "  server log   : $serverLog"
Write-Host "  command      : `"$LlamaServer`" $($argList -join ' ')"

if (-not $Run) {
    Write-Host 'DRY RUN: nothing started. Re-run with -Run.' -ForegroundColor Yellow
    exit 0
}

Remove-Item $serverLog, $serverErr, $pidPath -ErrorAction SilentlyContinue
$quotedArgs = $argList | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }
$startedAt = (Get-Date).ToString('o')
$proc = Start-Process -FilePath $LlamaServer -ArgumentList $quotedArgs -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput $serverLog -RedirectStandardError $serverErr
$proc.Id | Set-Content $pidPath -Encoding ascii

$ready = $false
$health = $null
for ($i = 0; $i -lt 300; $i++) {
    Start-Sleep -Seconds 2
    if ($proc.HasExited) { break }
    $logText = ''
    if (Test-Path $serverLog) { $logText += (Get-Content $serverLog -Raw -ErrorAction SilentlyContinue) }
    if (Test-Path $serverErr) { $logText += "`n" + (Get-Content $serverErr -Raw -ErrorAction SilentlyContinue) }
    $loadedOk = $logText -match 'model loaded'
    $listenOk = $logText -match "listening on http://127\.0\.0\.1:$Port"
    if ($loadedOk -and $listenOk) {
        try {
            $health = Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 5
            if ($health.status -eq 'ok') {
                $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
                if ($used -ge 5000) { $ready = $true; break }
            }
        } catch { }
    }
}
if (-not $ready) {
    Write-Host "Server did not become ready (pid $($proc.Id), exited=$($proc.HasExited))." -ForegroundColor Red
    if (Test-Path $serverLog) { Get-Content $serverLog -Tail 40 | ForEach-Object { "srv| $_" } }
    if (Test-Path $serverErr) { Get-Content $serverErr -Tail 25 | ForEach-Object { "err| $_" } }
    exit 1
}
Start-Sleep -Seconds 2
$used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
$free = [int](& nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | Select-Object -First 1)
$os = Get-CimInstance Win32_OperatingSystem
$ramUsedGiB = [math]::Round(($os.TotalVisibleMemorySize - $os.FreePhysicalMemory) / 1MB, 2)
$ramAvailGiB = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
$sysInfo = [ordered]@{}
try {
    $lp = Get-CimInstance Win32_Process -Filter "ProcessId=$($proc.Id)"
    $sysInfo.launch_command = $lp.CommandLine
} catch { }
$launch = [ordered]@{
    label          = $Label
    started_at     = $startedAt
    pid            = $proc.Id
    port           = $Port
    alias          = $Alias
    model          = $modelPath
    llama_server   = $LlamaServer
    args           = $argList
    context        = $Context
    moe_cache_mib  = $MoeCacheMiB
    moe_cache_cpu_share = $MoeCacheCpuShare
    threads        = $Threads
    batch_size     = $BatchSize
    ubatch_size    = $UbatchSize
    server_log     = $serverLog
    server_err     = $serverErr
    ready_at       = (Get-Date).ToString('o')
    vram_used_mib  = $used
    vram_free_mib  = $free
    ram_used_gib   = $ramUsedGiB
    ram_avail_gib  = $ramAvailGiB
    health         = $health
}
$launch | ConvertTo-Json -Depth 8 | Set-Content $launchPath -Encoding utf8
Write-Host "READY pid=$($proc.Id) vram_used=$used MiB vram_free=$free MiB ram_used=$ramUsedGiB GiB ram_avail=$ramAvailGiB GiB" -ForegroundColor Green
