<#
  sample-resources.ps1

  Samples GPU and RAM usage while a benchmark request is in flight.
  Runs as its own process so it never blocks the client. Writes a CSV of
  samples and a summary JSON containing the peaks.

  Stops when the -StopFile sentinel appears (or after -MaxSeconds).
#>
param(
    [Parameter(Mandatory = $true)][int]$LlamaPid,
    [Parameter(Mandatory = $true)][string]$Out,
    [Parameter(Mandatory = $true)][string]$Summary,
    [Parameter(Mandatory = $true)][string]$StopFile,
    [int]$IntervalMs = 1000,
    [int]$MaxSeconds = 7200
)

$ErrorActionPreference = 'SilentlyContinue'

# Record the machine's physical RAM once.
$os = Get-CimInstance Win32_OperatingSystem
$totalRamKb = [double]$os.TotalVisibleMemorySize

$rows = New-Object System.Collections.Generic.List[object]
$peakGpuTotal = 0.0
$peakLlamaVram = 0.0
$peakProcWs = 0.0
$peakProcPriv = 0.0
$minAvailKb = [double]::MaxValue

$deadline = (Get-Date).AddSeconds($MaxSeconds)
$proc = Get-Process -Id $LlamaPid

while (-not (Test-Path $StopFile) -and (Get-Date) -lt $deadline) {
    $ts = Get-Date -Format 'HH:mm:ss.fff'

    # Total board VRAM in use (MiB).
    $gpuTotal = [double](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1)

    # This process's dedicated VRAM (MiB) via the Windows GPU performance counter.
    $llamaVram = 0.0
    $c = Get-Counter '\GPU Process Memory(*)\Local Usage' -ErrorAction SilentlyContinue
    if ($c) {
        $hit = $c.CounterSamples | Where-Object { $_.InstanceName -like "pid_${LlamaPid}_*" } |
               Measure-Object CookedValue -Sum
        if ($hit.Sum) { $llamaVram = [math]::Round($hit.Sum / 1MB, 1) }
    }

    $osNow = Get-CimInstance Win32_OperatingSystem
    $availKb = [double]$osNow.FreePhysicalMemory

    $p = Get-Process -Id $LlamaPid -ErrorAction SilentlyContinue
    $ws = if ($p) { [math]::Round($p.WorkingSet64 / 1MB, 1) } else { 0 }
    $priv = if ($p) { [math]::Round($p.PrivateMemorySize64 / 1MB, 1) } else { 0 }

    if ($gpuTotal -gt $peakGpuTotal) { $peakGpuTotal = $gpuTotal }
    if ($llamaVram -gt $peakLlamaVram) { $peakLlamaVram = $llamaVram }
    if ($ws -gt $peakProcWs) { $peakProcWs = $ws }
    if ($priv -gt $peakProcPriv) { $peakProcPriv = $priv }
    if ($availKb -lt $minAvailKb) { $minAvailKb = $availKb }

    $rows.Add([pscustomobject]@{
        time          = $ts
        gpu_used_mib  = $gpuTotal
        llama_vram_mib = $llamaVram
        proc_ws_mib   = $ws
        proc_priv_mib = $priv
        ram_avail_mib = [math]::Round($availKb / 1024, 1)
    })

    Start-Sleep -Milliseconds $IntervalMs
}

if ($rows.Count -gt 0) { $rows | Export-Csv -Path $Out -NoTypeInformation -Encoding utf8 }

$ramTotalMib = [math]::Round($totalRamKb / 1024, 1)
$ramUsedPeakMib = [math]::Round($ramTotalMib - ($minAvailKb / 1024), 1)

[pscustomobject]@{
    samples            = $rows.Count
    peak_gpu_used_mib  = $peakGpuTotal
    peak_llama_vram_mib = $peakLlamaVram
    peak_proc_ws_mib   = $peakProcWs
    peak_proc_priv_mib = $peakProcPriv
    ram_total_mib      = $ramTotalMib
    ram_min_avail_mib  = [math]::Round($minAvailKb / 1024, 1)
    ram_used_peak_mib  = $ramUsedPeakMib
    csv                = $Out
} | ConvertTo-Json | Out-File -FilePath $Summary -Encoding utf8
