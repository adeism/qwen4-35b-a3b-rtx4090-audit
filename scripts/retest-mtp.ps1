<#
  retest-mtp.ps1 - re-run the MTP A/B on llama.cpp against the current MTP release.

  Three arms, same model, prompt and sampling:
    mtp-off        no speculative decoding
    mtp-builtin    the MTP layer built into the main GGUF (cached revision)
    mtp-standalone MTP/mtp-...-Q8_0.gguf from the HF revision, passed with -md

  This measures draft acceptance and decode tok/s, not long context: 32K keeps
  the standalone draft head comfortable beside an already-resident IQ4_XS.

  Writes results\<Tag>-<arm>.json and results\<Tag>-summary.json. Server logs
  stay in logs\; the draft acceptance lines are copied into the summary.
#>
param(
    [int]$Port = 18936,
    [ValidateSet('iq4xs', 'q4kxl')][string]$Quant = 'iq4xs',
    [int]$Ctx = 32768,
    [int]$Fill = 30000,
    [int]$NPredict = 368,
    [int]$NMax = 2,
    [switch]$CpuMoe,
    [int]$MoeCacheMiB = 0,
    [string]$MtpFile = '',
    [string[]]$Only = @(),
    [string]$Tag = 'mtp-ab',
    [string]$ServerExe = '',         # override llama-server.exe (e.g. a newer build)
    [ValidateSet('auto','none','mmap','dio')][string]$LoadMode = 'none'
)

$ErrorActionPreference = 'Stop'
$Root    = Split-Path -Parent $PSScriptRoot
$LogDir  = Join-Path $Root 'logs'
$ResDir  = Join-Path $Root 'results'
$KeyFile = Join-Path $Root 'api-key.txt'
if (-not $MtpFile) { $MtpFile = Join-Path $Root 'models\mtp-252c8a4e\MTP\mtp-Qwen4-35B-A3B-Q8_0.gguf' }

New-Item -ItemType Directory -Force -Path $LogDir, $ResDir | Out-Null
if (-not (Test-Path $KeyFile)) { throw "Missing $KeyFile - run scripts\new-api-key.ps1 first." }

$Arms = @(
    @{ Name = 'mtp-off';        SpecType = 'none';      UseMtpFile = $false },
    @{ Name = 'mtp-builtin';    SpecType = 'draft-mtp'; UseMtpFile = $false },
    @{ Name = 'mtp-standalone'; SpecType = 'draft-mtp'; UseMtpFile = $true  }
)
if ($Only.Count -gt 0) { $Arms = $Arms | Where-Object { $Only -contains $_.Name } }

$currentPid = $null
$key = (Get-Content $KeyFile -Raw).Trim()

function Wait-VramFree {
    for ($i = 0; $i -lt 120; $i++) {
        $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        if ($used -lt 2000) { return }
        Start-Sleep -Milliseconds 500
    }
}

function Stop-Server {
    if ($script:currentPid) {
        Stop-Process -Id $script:currentPid -Force -ErrorAction SilentlyContinue
        Wait-Process -Id $script:currentPid -Timeout 30 -ErrorAction SilentlyContinue
        $script:currentPid = $null
    }
    Wait-VramFree
}

$summary = @()
try {
    foreach ($a in $Arms) {
        Write-Host "===== $($a.Name)  quant=$Quant ctx=$Ctx fill=$Fill spec=$($a.SpecType) md=$(if ($a.UseMtpFile) { 'yes' } else { 'no' }) =====" -ForegroundColor Cyan
        Stop-Server

        if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
            throw "Port $Port is already in use; refusing to touch an unknown server."
        }

        $launch = @{
            Profile      = '128k'
            Quant        = $Quant
            KV           = 'q8_0'
            Ctx          = $Ctx
            Ubatch       = 1024
            SpecType     = $a.SpecType
            SpecDraftNMax = $NMax
            Port         = $Port
            Detach       = $true
            Run          = $true
        }
        if ($a.UseMtpFile) { $launch.MtpFile = $MtpFile }
        if ($ServerExe) { $launch.ServerExe = $ServerExe }
        $launch.LoadMode = $LoadMode
        if ($MoeCacheMiB -gt 0) { $launch.MoeCacheMiB = $MoeCacheMiB }
        if ($CpuMoe) { $launch.CpuMoe = $true }
        if ($MoeCacheMiB -gt 0) { $launch.MoeCacheMiB = $MoeCacheMiB }
        & (Join-Path $PSScriptRoot 'launch-profile.ps1') @launch

        $pidFile = Join-Path $LogDir 'bench-server.pid'
        if (-not (Test-Path $pidFile)) { throw 'launcher did not write bench-server.pid' }
        $script:currentPid = [int](Get-Content $pidFile -Raw).Trim()

        $log = Get-ChildItem $LogDir -Filter 'server-128k-*.log' | Sort-Object LastWriteTime -Descending | Select-Object -First 1

        $ready = $false
        for ($i = 0; $i -lt 300; $i++) {
            Start-Sleep -Seconds 2
            if (-not (Get-Process -Id $script:currentPid -ErrorAction SilentlyContinue)) { break }
            try {
                $null = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -Headers @{ Authorization = "Bearer $key" } -TimeoutSec 3
                $ready = $true; break
            } catch { }
        }
        if (-not $ready) {
            Write-Host '  server did not become ready; see the newest log in logs\' -ForegroundColor Red
            $summary += [pscustomobject]@{ name = $a.Name; ok = $false }
            continue
        }

        & (Join-Path $PSScriptRoot 'bench.ps1') -Label "$Tag-$($a.Name)" -TargetTokens $Fill -NPredict $NPredict `
            -LlamaPid $script:currentPid -Url "http://127.0.0.1:$Port" -KeyFile $KeyFile
        $out = Join-Path $ResDir "$Tag-$($a.Name).json"
        if (-not (Test-Path $out)) {
            Write-Host '  benchmark failed' -ForegroundColor Red
            $summary += [pscustomobject]@{ name = $a.Name; ok = $false }
            continue
        }

        # Stop first: llama-server may flush the draft statistics on shutdown.
        Stop-Server
        $acc = @()
        if ($log) {
            foreach ($lf in @($log.FullName, "$($log.FullName).err")) {
                if (Test-Path $lf) {
                    $acc += Select-String -Path $lf -Pattern 'draft acceptance|acc per pos' -ErrorAction SilentlyContinue |
                        ForEach-Object { $_.Line.Trim() }
                }
            }
        }

        $rb = Get-Content $out -Raw | ConvertFrom-Json
        Write-Host ("  prompt={0} prefill={1:N1} decode={2:N1} tok/s" -f $rb.prompt_tokens, $rb.prefill_tok_s, $rb.decode_tok_s) -ForegroundColor Green
        $summary += [pscustomobject]@{
            name = $a.Name; spec = $a.SpecType; standalone = $a.UseMtpFile; ok = $true
            prompt_tokens = $rb.prompt_tokens; prefill = $rb.prefill_tok_s; decode = $rb.decode_tok_s
            peak_gpu_used_mib = $rb.peak_gpu_used_mib; acceptance = $acc
        }
    }
} finally {
    Stop-Server
}

$outSummary = Join-Path $ResDir "$Tag-summary.json"
$summary | ConvertTo-Json -Depth 6 | Set-Content $outSummary -Encoding utf8
Write-Host ''
$summary | Select-Object name, ok, prompt_tokens, prefill, decode, peak_gpu_used_mib | Format-Table -AutoSize | Out-String | Write-Host
Write-Host "summary: $outSummary"
