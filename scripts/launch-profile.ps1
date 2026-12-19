<#
  launch-profile.ps1 - build (and optionally run) a llama-server command for
  Qwen4-35B-A3B on the RTX 4090.

  Dry-run by default: it prints the exact command it *would* run and exits.
  Add -Run to actually start the server. It never stops or restarts another
  server, and it refuses to start if the target port is already in use.

  Every flag used here was verified against `llama-server.exe --help`
  (build b12966, see ..\llama-server-help.txt).
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('128k', '256k', '512k')][string]$Profile,

    [ValidateSet('q4kxl', 'iq4xs')][string]$Quant = 'q4kxl',
    [ValidateSet('f16', 'q8_0')][string]$KV = 'f16',
    [int]$Ctx = 0,
    [int]$Ubatch = 2048,
    [int]$Parallel = 1,
    [int]$Port = 18936,
    [int]$MoeCacheMiB = 0,          # 0 = let --fit choose ('auto')
    [int]$CacheRamMiB = 16384,
    [int]$CtxCheckpoints = 26,
    [int]$CacheReuse = 0,           # >0 -> --cache-reuse N (KV shifting on partial matches)
    [int]$Threads = 16,             # 8 P-cores x 2 threads
    [int]$FitTargetMiB = 1024,
    [string]$SpecType = 'none',     # e.g. 'draft-mtp' or 'draft-mtp,ngram-mod'
    [int]$SpecDraftNMax = 2,
    [string]$MtpFile = '',          # standalone MTP draft head (-md); empty = built-in
    [string]$Ngl = '',              # e.g. '99' to pin all layers on GPU
    [switch]$CpuMoe,                # keep routed experts in host RAM (--cpu-moe)
    [switch]$NoVision,              # skip --mmproj entirely
    [switch]$Detach,                # with -Run: start in background, write pid file
    [switch]$Run,
    [string]$ServerExe = '',        # override llama-server.exe (e.g. a newer build)
    [string]$SnapshotDir = '',      # HF snapshot directory (or config/env)
    [string]$CudaRuntimeDir = '',   # CUDA 13 runtime DLL directory (or config/env)
    [ValidateSet('auto','none','mmap','dio')][string]$LoadMode = 'none'
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'config-resolve.ps1')

$ProjectRoot = Split-Path -Parent $PSScriptRoot

# --- verified paths (portable config resolution) ---------------------------
$ServerExe = Resolve-Qwen4ConfigString -HasCli ($PSBoundParameters.ContainsKey('ServerExe')) -CliValue $ServerExe `
    -EnvName 'LLAMA_SERVER_BIN' -ConfigKey 'llama_server_bin' -ParamName 'ServerExe' -ExampleKey 'llama_server_bin'
$Snap = Resolve-Qwen4ConfigString -HasCli ($PSBoundParameters.ContainsKey('SnapshotDir')) -CliValue $SnapshotDir `
    -EnvName 'QWEN4_HF_SNAPSHOT' -ConfigKey 'hf_snapshot_dir' -ParamName 'SnapshotDir' -ExampleKey 'hf_snapshot_dir'
$Models = @{
    q4kxl = Join-Path $Snap 'UD-Q4_K_XL\Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf'
    iq4xs = Join-Path $Snap 'UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf'
}
$Mmproj  = Join-Path $Snap 'mmproj-F16.gguf'
$KeyFile = Join-Path $ProjectRoot 'api-key.txt'
$SlotDir = Join-Path $ProjectRoot 'slots'
$LogDir  = Join-Path $ProjectRoot 'logs'

# --- CUDA runtime resolution (critical) -----------------------------------
# ggml-cuda.dll in this build links against CUDA 13. The only CUDA 13 runtime
# on this machine ships inside Unsloth Studio's torch package; the toolkit in
# "Program Files\...\CUDA\v12.9" is the wrong major version. Without this
# directory on PATH, llama-server SILENTLY falls back to CPU-only and still
# starts normally, which looks like a working server but runs ~40x slower.
$CudaRuntimeDir = Resolve-Qwen4ConfigString -HasCli ($PSBoundParameters.ContainsKey('CudaRuntimeDir')) -CliValue $CudaRuntimeDir `
    -EnvName 'QWEN4_CUDA_RUNTIME_DIR' -ConfigKey 'cuda_runtime_dir' -ParamName 'CudaRuntimeDir' -ExampleKey 'cuda_runtime_dir'
if (Test-Path (Join-Path $CudaRuntimeDir 'cudart64_13.dll')) {
    $env:PATH = $CudaRuntimeDir + ';' + $env:PATH
} else {
    Write-Warning "CUDA 13 runtime not found at $CudaRuntimeDir - the server may fall back to CPU."
}

# --- profile defaults -----------------------------------------------------
if ($Ctx -eq 0) {
    $Ctx = switch ($Profile) { '128k' { 131072 } '256k' { 262144 } '512k' { 524288 } }
}

# Long-context profiles default to q8_0 KV unless the caller overrode it.
if (-not $PSBoundParameters.ContainsKey('KV') -and $Profile -ne '128k') { $KV = 'q8_0' }

# The 512K profile buys safety margin with a smaller compute buffer and fewer
# checkpoint snapshots; it must never be the reason the box OOMs.
if ($Profile -eq '512k') {
    if (-not $PSBoundParameters.ContainsKey('Ubatch')) { $Ubatch = 1024 }
    if (-not $PSBoundParameters.ContainsKey('CtxCheckpoints')) { $CtxCheckpoints = 4 }
    if (-not $PSBoundParameters.ContainsKey('FitTargetMiB')) { $FitTargetMiB = 1536 }
}

$ModelPath = $Models[$Quant]
foreach ($p in @($ServerExe, $ModelPath)) {
    if (-not (Test-Path $p)) { throw "Missing required file: $p" }
}
if (-not (Test-Path $KeyFile)) {
    throw "API key file missing: $KeyFile (run scripts\new-api-key.ps1 first)"
}
New-Item -ItemType Directory -Force -Path $SlotDir, $LogDir | Out-Null

# --- build the argument list (verified flag names only) -------------------
$args = @(
    '-m', $ModelPath,
    '--host', '127.0.0.1',
    '--port', "$Port",
    '--alias', 'qwen4-35b-a3b',
    '--parallel', "$Parallel",
    '--kv-unified',
    '-c', "$Ctx",
    '--flash-attn', 'on',
    '--no-context-shift',
    '--batch-size', '2048',
    '--ubatch-size', "$Ubatch",
    '-t', "$Threads",
    '-tb', "$Threads",
    '--cache-type-k', $KV,
    '--cache-type-v', $KV,
    '--cache-ram', "$CacheRamMiB",
    '--ctx-checkpoints', "$CtxCheckpoints",
    '--checkpoint-min-step', '8192',
    '--fit', 'on',
    '--fit-target', "$FitTargetMiB",
    # --load-mode none is REQUIRED for speed on this box. With the default
    # 'auto' (= mmap) the routed experts land in a pageable CPU_Mapped buffer;
    # the server still starts and works, but expert streaming over PCIe is far
    # slower. 'none' makes them CUDA_Host (pinned) instead.
    # Measured at 120K filled, identical config otherwise:
    #   load-mode auto : prefill 1,149 tok/s, decode 61.3 tok/s
    #   load-mode none : prefill ~2,23x tok/s, decode ~86    tok/s
    '--load-mode', $LoadMode,
    # Keep the 10.7 GB PLE lookup table resident rather than reading it from
    # disk on demand ('auto' would lazify anything over 4 GiB).
    '--lazy-mode', 'off',
    '--metrics',
    '--jinja',
    '--reasoning', 'on',
    '--spec-type', $SpecType,
    '--slot-save-path', $SlotDir,
    '--api-key-file', $KeyFile,
    '-lv', '4'
)

if ($MoeCacheMiB -gt 0) { $args += @('--moe-cache-mib', "$MoeCacheMiB") }
else { $args += @('--moe-cache-mib', 'auto') }

if ($Ngl) { $args += @('-ngl', $Ngl) }

# --cpu-moe forces the routed experts into pinned host RAM so they can be served
# from the GPU expert cache. Without it, --fit on a single slot packs the whole
# Q4_K_XL onto the GPU: measured at 192K it put 23,290 MiB on device and left
# 88 MiB free, collapsing prefill to 68.9 tok/s.
if ($CpuMoe) { $args += '--cpu-moe' }

if ($CacheReuse -gt 0) { $args += @('--cache-reuse', "$CacheReuse") }

# Pin the engram (per-layer token embedding, ~11 GB) to CPU explicitly.
# Unsloth's own Qwen4 guide uses: -ot per_layer_token_embd=CPU
$args += @('-ot', 'per_layer_token_embd=CPU')

# Sampling defaults from Unsloth's Qwen4 guide, thinking mode.
# (non-thinking: --temp 0.7 --top-p 0.80 --presence-penalty 1.5)
$args += @('--temp', '1.0', '--top-p', '0.95', '--top-k', '20', '--min-p', '0.0')

# MTP / n-gram drafting needs a draft context; give it an explicit depth so the
# VRAM cost is predictable (~0.8 GB of draft KV at 128K, 1 slot, n_max 2).
if ($SpecType -ne 'none') { $args += @('--spec-draft-n-max', "$SpecDraftNMax") }

# Standalone MTP draft head (e.g. MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf). When omitted,
# llama.cpp uses the MTP layer built into the main model file.
if ($MtpFile) {
    if (-not (Test-Path $MtpFile)) { throw "Missing MTP draft file: $MtpFile" }
    $args += @('-md', $MtpFile)
}

if (-not $NoVision) {
    if (-not (Test-Path $Mmproj)) { throw "Missing mmproj: $Mmproj" }
    # Vision projector stays on the CPU: it does not fit beside the model.
    $args += @('--mmproj', $Mmproj, '--no-mmproj-offload')
}

# --- preflight ------------------------------------------------------------
$devices = & $ServerExe --list-devices 2>&1 | Out-String
if ($devices -notmatch 'CUDA0') {
    Write-Host 'CUDA device not detected - refusing to start a CPU-only server.' -ForegroundColor Red
    Write-Host $devices
    exit 1
}

$portInUse = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
$freeMiB = [int](& nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | Select-Object -First 1)

Write-Host ''
Write-Host "Profile      : $Profile" -ForegroundColor Cyan
Write-Host ("Model        : {0}  ({1})" -f (Split-Path $ModelPath -Leaf), $Quant)
Write-Host ("Context      : {0:N0} tokens, parallel {1}, KV {2}" -f $Ctx, $Parallel, $KV)
Write-Host ("ubatch/batch : {0} / 2048      threads: {1}" -f $Ubatch, $Threads)
Write-Host ("MoE cache    : {0}" -f ($(if ($MoeCacheMiB -gt 0) { "$MoeCacheMiB MiB (fixed)" } else { 'auto (from --fit)' })))
Write-Host ("Free VRAM now: {0:N0} MiB" -f $freeMiB)

if ($portInUse) {
    if ($Run) {
        Write-Host "Port $Port is ALREADY IN USE (pid $($portInUse[0].OwningProcess)). Refusing to start." -ForegroundColor Red
        exit 1
    }
    Write-Host "Port $Port is in use (pid $($portInUse[0].OwningProcess)) - fine for a dry run." -ForegroundColor Yellow
}
if ($freeMiB -lt 8000) {
    Write-Host "Only $freeMiB MiB VRAM free - another server is probably running." -ForegroundColor Yellow
    Write-Host "Stop it first (this script will not do that for you)." -ForegroundColor Yellow
}

Write-Host ''
Write-Host '--- command that will be executed ---' -ForegroundColor Yellow
Write-Host ("`"{0}`" {1}" -f $ServerExe, ($args -join ' '))
Write-Host ''

if (-not $Run) {
    Write-Host 'DRY RUN: nothing started. Re-run with -Run to launch.' -ForegroundColor Yellow
    exit 0
}

$logFile = Join-Path $LogDir ("server-{0}-{1}.log" -f $Profile, (Get-Date -Format 'yyyyMMdd-HHmmss'))

if ($Detach) {
    $errFile = "$logFile.err"
    $p = Start-Process -FilePath $ServerExe -ArgumentList $args -PassThru `
                       -RedirectStandardOutput $logFile -RedirectStandardError $errFile `
                       -WindowStyle Hidden
    $p.Id | Set-Content (Join-Path $LogDir 'bench-server.pid')
    Write-Host "Started detached: pid $($p.Id)" -ForegroundColor Green
    Write-Host "  stdout: $logFile"
    Write-Host "  stderr: $errFile"
    exit 0
}

Write-Host "Starting; log -> $logFile" -ForegroundColor Green
& $ServerExe @args 2>&1 | Tee-Object -FilePath $logFile
