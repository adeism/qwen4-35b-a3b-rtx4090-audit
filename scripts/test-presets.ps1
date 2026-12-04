<#
  test-presets.ps1 - run every codebase preset once, sequentially, and record
  throughput + peak VRAM for each.

  Rules it follows:
    * one server at a time: the previous server is stopped and waited for
    * the CUDA 13 runtime is added to PATH, otherwise ggml-cuda silently does
      not load and the server runs on CPU
    * every benchmark uses a unique nonce and cache_prompt=false, so prefill is
      never served from the prompt cache

  Writes results\<name>.json and results\codebase-summary.json.
#>
param(
    [int]$Port = 18936,
    [int]$NPredict = 128,
    [string[]]$Only = @()   # names to run; empty = all
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Exe  = 'C:\Users\MSI\.unsloth\llama.cpp\build\bin\Release\llama-server.exe'
$Snap = 'C:\Users\MSI\.cache\huggingface\hub\models--unsloth--Qwen4-35B-A3B-GGUF\snapshots\85a51187d937d87d799be9a10fa30732ee31432c'
$Models = @{
    iq4xs = Join-Path $Snap 'UD-IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf'
    q4kxl = Join-Path $Snap 'UD-Q4_K_XL\Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf'
}
$Mmproj = Join-Path $Snap 'mmproj-F16.gguf'
$KeyFile = Join-Path $Root 'api-key.txt'
$Slots = Join-Path $Root 'slots'
$LogDir = Join-Path $Root 'logs'
$ResDir = Join-Path $Root 'results'
$Key = (Get-Content $KeyFile -Raw).Trim()
$Py = 'C:\Users\MSI\.gemini\antigravity-ide\scratch\hermes-agent-project\hermes-agent\venv\Scripts\python.exe'

# CUDA 13 runtime (see REPORT.md: without it llama-server falls back to CPU)
$cuda = 'C:\Users\MSI\.unsloth\studio\unsloth_studio\Lib\site-packages\torch\lib'
if (Test-Path (Join-Path $cuda 'cudart64_13.dll')) { $env:PATH = $cuda + ';' + $env:PATH }

New-Item -ItemType Directory -Force -Path $Slots, $LogDir, $ResDir | Out-Null

# name, quant, kv, ctx, fill tokens, ubatch, moe cache MiB (Q4_K_XL only)
# ubatch 1024 for IQ4_XS: at 2048 the model leaves ~300 MiB free at 128K and
# prefill falls from 7.083 to 2.390 tok/s. Q4_K_XL is the opposite (experts are
# in host, so the extra compute buffer is absorbed by the moe-cache).
# moe cache: with --cpu-moe, '--moe-cache-mib auto' allocates NOTHING (measured:
# 13.902 MiB left idle, no "MoE cache size" line). Explicit values below.
$Configs = @(
    @{ Name = 'code-64k';   Quant = 'iq4xs'; KV = 'q8_0'; Ctx = 65536;  Fill = 56000;  Ub = 1024; Moe = 0 },
    @{ Name = 'code-96k';   Quant = 'iq4xs'; KV = 'q8_0'; Ctx = 98304;  Fill = 88000;  Ub = 1024; Moe = 0 },
    @{ Name = 'code-128k';  Quant = 'iq4xs'; KV = 'q8_0'; Ctx = 131072; Fill = 120000; Ub = 1024; Moe = 0 },
    @{ Name = 'code-192k';  Quant = 'q4kxl'; KV = 'q8_0'; Ctx = 196608; Fill = 184000; Ub = 2048; Moe = 12000 },
    @{ Name = 'qual-128k';  Quant = 'q4kxl'; KV = 'f16';  Ctx = 131072; Fill = 120000; Ub = 2048; Moe = 13500 },
    @{ Name = 'qual-256k';  Quant = 'q4kxl'; KV = 'q8_0'; Ctx = 262144; Fill = 248000; Ub = 2048; Moe = 11000 }
)
if ($Only.Count -gt 0) { $Configs = $Configs | Where-Object { $Only -contains $_.Name } }

$summary = @()
$current = $null

foreach ($c in $Configs) {
    Write-Host "===== $($c.Name)  q=$($c.Quant) kv=$($c.KV) ctx=$($c.Ctx) fill=$($c.Fill) ====="

    if ($current) {
        Stop-Process -Id $current -Force -ErrorAction SilentlyContinue
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 500
            if (-not (Get-Process -Id $current -ErrorAction SilentlyContinue)) { break }
        }
        $current = $null
    }

    $args = @(
        '-m', $Models[$c.Quant],
        '--host', '127.0.0.1', '--port', "$Port", '--alias', 'qwen4-35b-a3b',
        '--parallel', '1', '--kv-unified',
        '-c', "$($c.Ctx)", '--flash-attn', 'on', '--no-context-shift',
        '--batch-size', '2048', '--ubatch-size', "$($c.Ub)",
        '-t', '16', '-tb', '16',
        '--cache-type-k', $c.KV, '--cache-type-v', $c.KV,
        '--cache-ram', '32768',
        '--ctx-checkpoints', '8', '--checkpoint-min-step', '8192',
        '--fit', 'on', '--fit-target', '1024',
        '--load-mode', 'none', '--lazy-mode', 'off',
        '--metrics', '--jinja', '--reasoning', 'on',
        '--spec-type', 'draft-mtp', '--spec-draft-n-max', '2',
        '--slot-save-path', $Slots, '--api-key-file', $KeyFile,
        '-lv', '4', '--moe-cache-mib', 'auto', '--cache-reuse', '256',
        '-ot', 'per_layer_token_embd=CPU',
        '--temp', '1.0', '--top-p', '0.95', '--top-k', '20', '--min-p', '0.0',
        '--mmproj', $Mmproj, '--no-mmproj-offload'
    )
    # Q4_K_XL: force experts to host RAM so the GPU can cache the hot ones.
    if ($c.Quant -eq 'q4kxl') { $args += '--cpu-moe' }
    if ($c.Moe -gt 0) {
        # replace the auto default with an explicit cache size
        $idx = $args.IndexOf('--moe-cache-mib')
        if ($idx -ge 0) { $args[$idx + 1] = "$($c.Moe)" }
    }

    $outLog = Join-Path $LogDir "$($c.Name)-out.log"
    $errLog = Join-Path $LogDir "$($c.Name)-err.log"
    $proc = Start-Process -FilePath $Exe -ArgumentList $args -PassThru `
                          -RedirectStandardOutput $outLog -RedirectStandardError $errLog `
                          -WindowStyle Hidden
    $current = $proc.Id

    $h = @{ Authorization = "Bearer $Key" }
    $ready = $false
    for ($i = 0; $i -lt 90; $i++) {
        Start-Sleep -Seconds 2
        try {
            $r = Invoke-RestMethod "http://127.0.0.1:$Port/health" -Headers $h -TimeoutSec 3
            if ($r.status -eq 'ok') { $ready = $true; break }
        } catch { }
        if (-not (Get-Process -Id $current -ErrorAction SilentlyContinue)) { break }
    }
    if (-not $ready) {
        Write-Host "  server did not come up; see $errLog" -ForegroundColor Red
        $summary += [pscustomobject]@{ name = $c.Name; quant = $c.Quant; kv = $c.KV; ctx = $c.Ctx; fill = $c.Fill; ok = $false }
        continue
    }

    $props = Invoke-RestMethod "http://127.0.0.1:$Port/props" -Headers $h -TimeoutSec 10
    $realCtx = $props.default_generation_settings.n_ctx

    $json = Join-Path $ResDir "$($c.Name).json"
    $benchOut = Join-Path $LogDir "$($c.Name)-bench.log"
    $bArgs = @(
        (Join-Path $PSScriptRoot 'bench.py'),
        '--url', "http://127.0.0.1:$Port",
        '--key', $Key,
        '--target-tokens', "$($c.Fill)",
        '--n-predict', "$NPredict",
        '--label', $c.Name,
        '--out', $json
    )
    $bp = Start-Process -FilePath $Py -ArgumentList $bArgs -PassThru -Wait `
                        -RedirectStandardOutput $benchOut -RedirectStandardError "$benchOut.err" `
                        -WindowStyle Hidden

    if (Test-Path $json) {
        $d = Get-Content $json -Raw -Encoding utf8 | ConvertFrom-Json
        $vram = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        Write-Host ("  ctx={0} filled={1} prefill={2:N0} decode={3:N1} vram={4}" -f $realCtx, $d.prompt_n, $d.prefill_tok_s, $d.decode_tok_s, $vram)
        $summary += [pscustomobject]@{
            name = $c.Name; quant = $c.Quant; kv = $c.KV; ctx_alloc = $realCtx
            fill = $c.Fill; prompt_n = $d.prompt_n; prefill = [math]::Round($d.prefill_tok_s, 1)
            decode = [math]::Round($d.decode_tok_s, 1); vram = $vram; ok = $true
        }
    } else {
        Write-Host "  bench produced no JSON; see $benchOut" -ForegroundColor Red
        $summary += [pscustomobject]@{ name = $c.Name; quant = $c.Quant; kv = $c.KV; ctx_alloc = $realCtx; fill = $c.Fill; ok = $false }
    }
}

if ($current) { Stop-Process -Id $current -Force -ErrorAction SilentlyContinue }

$summary | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $ResDir 'codebase-summary.json') -Encoding utf8
Write-Host ''
$summary | Format-Table -AutoSize | Out-String | Write-Host
