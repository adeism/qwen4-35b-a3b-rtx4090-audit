<#
  retest-dflash.ps1 - one DFlash2 arm against llama-server, same method as
  retest-mtp.ps1 (launch-profile.ps1 + bench.ps1, acceptance copied from log).

  Example:
    .\scripts\retest-dflash.ps1 -Tag t2new-32k-dflash-n6 -Ctx 32768 -Fill 30000 `
        -NMax 6 -DraftFile C:\path\dflash-Qwen4-35B-A3B-Q8_0.gguf `
        -ServerExe C:\path\llama-b13400\llama-server.exe -MoeCacheMiB 8192
#>
param(
    [Parameter(Mandatory = $true)][string]$Tag,
    [Parameter(Mandatory = $true)][string]$DraftFile,
    [int]$Port = 18936,
    [ValidateSet('iq4xs','q4kxl')][string]$Quant = 'iq4xs',
    [int]$Ctx = 32768,
    [int]$Fill = 30000,
    [int]$NPredict = 368,
    [int]$NMax = 6,
    [int]$MoeCacheMiB = 8192,
    [string]$ServerExe = '',
    [ValidateSet('auto','none','mmap','dio')][string]$LoadMode = 'none'
)

$ErrorActionPreference = 'Stop'
$Root    = Split-Path -Parent $PSScriptRoot
$LogDir  = Join-Path $Root 'logs'
$ResDir  = Join-Path $Root 'results'
$KeyFile = Join-Path $Root 'api-key.txt'
if (-not (Test-Path $KeyFile)) { throw "Missing $KeyFile - run scripts\new-api-key.ps1 first." }
if (-not (Test-Path $DraftFile)) { throw "Missing draft file: $DraftFile" }
New-Item -ItemType Directory -Force -Path $LogDir, $ResDir | Out-Null
$key = (Get-Content $KeyFile -Raw).Trim()

function Wait-VramFree {
    for ($i = 0; $i -lt 120; $i++) {
        $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1)
        if ($used -lt 2000) { return }
        Start-Sleep -Milliseconds 500
    }
}
function Stop-Server {
    if ($script:srvPid) {
        Stop-Process -Id $script:srvPid -Force -ErrorAction SilentlyContinue
        Wait-Process -Id $script:srvPid -Timeout 30 -ErrorAction SilentlyContinue
        $script:srvPid = $null
    }
    Wait-VramFree
}

$script:srvPid = $null
$summary = $null
try {
    if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $Port is already in use; refusing to touch an unknown server."
    }
    $launch = @{
        Profile       = '128k'
        Quant         = $Quant
        KV            = 'q8_0'
        Ctx           = $Ctx
        Ubatch        = 1024
        SpecType      = 'draft-dflash'
        SpecDraftNMax = $NMax
        MtpFile       = $DraftFile
        Port          = $Port
        Detach        = $true
        Run           = $true
        MoeCacheMiB   = $MoeCacheMiB
        LoadMode      = $LoadMode
    }
    if ($ServerExe) { $launch.ServerExe = $ServerExe }
    & (Join-Path $PSScriptRoot 'launch-profile.ps1') @launch

    $pidFile = Join-Path $LogDir 'bench-server.pid'
    if (-not (Test-Path $pidFile)) { throw 'launcher did not write bench-server.pid' }
    $script:srvPid = [int](Get-Content $pidFile -Raw).Trim()
    $log = Get-ChildItem $LogDir -Filter 'server-128k-*.log' | Sort-Object LastWriteTime -Descending | Select-Object -First 1

    $ready = $false
    for ($i = 0; $i -lt 150; $i++) {
        Start-Sleep -Seconds 2
        if (-not (Get-Process -Id $script:srvPid -ErrorAction SilentlyContinue)) { break }
        try {
            $null = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -Headers @{ Authorization = "Bearer $key" } -TimeoutSec 3
            $ready = $true; break
        } catch { }
    }
    if (-not $ready) { throw "server did not become ready; see $($log.FullName).err" }

    & (Join-Path $PSScriptRoot 'bench.ps1') -Label "$Tag-dflash" -TargetTokens $Fill -NPredict $NPredict `
        -LlamaPid $script:srvPid -Url "http://127.0.0.1:$Port" -KeyFile $KeyFile
    $out = Join-Path $ResDir "$Tag-dflash.json"
    if (-not (Test-Path $out)) { throw 'benchmark failed' }

    Stop-Server
    $acc = @()
    if ($log) {
        foreach ($lf in @($log.FullName, "$($log.FullName).err")) {
            if (Test-Path $lf) {
                $acc += Select-String -Path $lf -Pattern 'draft acceptance|acc per pos|spec common_specu: statistics' -ErrorAction SilentlyContinue |
                    ForEach-Object { $_.Line.Trim() }
            }
        }
    }
    $rb = Get-Content $out -Raw | ConvertFrom-Json
    $summary = [pscustomobject]@{
        name = $Tag; spec = 'draft-dflash'; draft_file = (Split-Path $DraftFile -Leaf)
        n_max = $NMax; ctx = $Ctx; ok = $true
        prompt_tokens = $rb.prompt_tokens; prefill = $rb.prefill_tok_s; decode = $rb.decode_tok_s
        peak_gpu_used_mib = $rb.peak_gpu_used_mib; acceptance = $acc
        server_exe = $ServerExe
    }
    Write-Host ("  prompt={0} prefill={1:N1} decode={2:N1} tok/s" -f $rb.prompt_tokens, $rb.prefill_tok_s, $rb.decode_tok_s) -ForegroundColor Green
} finally {
    Stop-Server
}
$outSummary = Join-Path $ResDir "$Tag-summary.json"
$summary | ConvertTo-Json -Depth 6 | Set-Content $outSummary -Encoding utf8
Write-Host "summary: $outSummary"
