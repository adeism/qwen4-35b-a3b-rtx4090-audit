<#
  T17 phase 2: Basalt-RTX40 v0.3.20 KV cache format sweep (T8 backlog).
  int8 baseline comes from the T17 run; this runs k8v4, q4_0, nvfp4, k8v5
  (experimental) at 120K/233K, n=3, plus greedy + six-problem per format.
#>
param(
    [string[]]$Kvs = @('k8v4', 'q4_0', 'nvfp4', 'k8v5'),
    [string]$TagPrefix = 't17kv'
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
foreach ($kv in $Kvs) {
    $tag = "$TagPrefix-$kv"
    Write-Host "########## KV $kv (tag $tag) ##########" -ForegroundColor Magenta
    & (Join-Path $here 't17-basalt.ps1') -Versions '0.3.20' -Cells '120k', '233k' -Runs 3 -Tag $tag -Kv $kv -Greedy -SixProblems
}
