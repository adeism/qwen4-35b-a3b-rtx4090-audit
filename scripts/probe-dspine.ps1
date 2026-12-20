<#
  probe-dspine.ps1 - read-only capability probe for Qwen4 DSpine2 on this machine.

  Checks, without installing, downloading, starting servers or benchmarking:
    * llama.cpp  : whether --spec-type exposes draft-dspine / draft-dspine2
    * Strata     : local drafting modes / DSpine mentions (if installed)
    * Basalt     : local docs for --drafter / DSpine mentions (if installed)
    * SGLang     : sglang + sglang_dspine + torch in the configured Python
    * GPU        : name, compute capability, total/free VRAM, driver
    * HF cache   : whether tencent/Qwen4-35B-A3B-DSpine2-b8 config/weights exist
    * Assessment : ready_for_benchmark + blockers

  Writes JSON to results\qwen4-2026-12\dspine-probe-<timestamp>.json unless
  -NoWrite or -Out. Paths resolve CLI > environment variable >
  scripts\config.local.json > auto-detect (same order as the other scripts;
  see scripts\config-resolve.ps1). In this repository the audited llama.cpp
  help evidence lives at llama-server-help.txt in the repo root.

  Examples:
    .\scripts\probe-dspine.ps1
    .\scripts\probe-dspine.ps1 -Out results\qwen4-2026-12\dspine-probe-2026-12-20.json
    .\scripts\probe-dspine.ps1 -SglangBin C:\path\to\sglang.cmd -DraftConfig C:\path\to\DSpine2-b8
#>
param(
    [string]$LlamaServerBin = '',
    [string]$StrataBin = '',
    [string]$BasaltBin = '',
    [string]$SglangBin = '',
    [string]$Python = '',
    [string]$DraftConfig = '',
    [string]$Out = '',
    [switch]$NoWrite
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'config-resolve.ps1')

function Get-Qwen4OptionalConfigValue {
    param([string]$Key)
    $cfg = Get-Qwen4LocalConfig
    $v = Get-Qwen4ConfigValue -Config $cfg -Key $Key
    if ($null -eq $v) { return $null }
    $s = [string]$v
    if ([string]::IsNullOrWhiteSpace($s)) { return $null }
    return $s.Trim()
}

function Resolve-Qwen4OptionalPath {
    param(
        [string]$CliValue = '',
        [string]$EnvName = '',
        [string[]]$ConfigKeys = @(),
        [string[]]$AutoCandidates = @()
    )
    if ($CliValue -and $CliValue.Trim()) { return $CliValue.Trim() }
    if ($EnvName) {
        $ev = [Environment]::GetEnvironmentVariable($EnvName)
        if ($ev -and $ev.Trim()) { return $ev.Trim() }
    }
    foreach ($k in $ConfigKeys) {
        $cv = Get-Qwen4OptionalConfigValue -Key $k
        if ($cv) { return $cv }
    }
    foreach ($c in $AutoCandidates) {
        if ($c -and (Test-Path -LiteralPath $c)) { return $c }
    }
    return $null
}

function Get-SpecTypesFromHelp {
    param([string]$HelpText)
    $m = [regex]::Match($HelpText, '(?m)^\s*--spec-type\s+([^\r\n]+)')
    if (-not $m.Success) { return @() }
    $line = ($m.Groups[1].Value -split '\s{2,}')[0].Trim()
    # Some help builds wrap the description right after the list; keep the
    # comma-list token only.
    if ($line -match '^([A-Za-z0-9_,\-]+)') { $line = $Matches[1] }
    return @($line -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}

# --- 1. GPU -----------------------------------------------------------------
$gpu = $null
try {
    $line = (& nvidia-smi --query-gpu=name,compute_cap,memory.total,memory.free,driver_version --format=csv,noheader 2>$null | Select-Object -First 1)
    if ($line) {
        $p = $line -split ',' | ForEach-Object { $_.Trim() }
        $gpu = [pscustomobject]@{
            name             = $p[0]
            compute_cap      = $p[1]
            memory_total_mib = [int]($p[2] -replace '[^0-9]', '')
            memory_free_mib  = [int]($p[3] -replace '[^0-9]', '')
            driver_version   = $p[4]
        }
    }
} catch { $gpu = $null }

# --- 2. llama.cpp --spec-type ----------------------------------------------
$llamaPath = Resolve-Qwen4OptionalPath -CliValue $LlamaServerBin -EnvName 'LLAMA_SERVER_BIN' `
    -ConfigKeys @('llama_server_bin') -AutoCandidates @()
$llamaHelp = $null
$llamaHelpSource = $null
if ($llamaPath -and (Test-Path -LiteralPath $llamaPath)) {
    try {
        $llamaHelp = (& $llamaPath --help 2>&1 | Out-String)
        $llamaHelpSource = 'live --help'
    } catch {
        $llamaHelp = $null
    }
}
if (-not $llamaHelp) {
    $helpFile = Join-Path $RepoRoot 'llama-server-help.txt'
    if (Test-Path -LiteralPath $helpFile) {
        $llamaHelp = Get-Content -LiteralPath $helpFile -Raw -Encoding utf8
        $llamaHelpSource = 'llama-server-help.txt (audited b12966)'
    }
}
$llamaTypes = if ($llamaHelp) { @(Get-SpecTypesFromHelp -HelpText $llamaHelp) } else { @() }
$llamaProbe = [pscustomobject]@{
    configured_path       = $llamaPath
    path_exists           = [bool]($llamaPath -and (Test-Path -LiteralPath $llamaPath))
    help_source           = $llamaHelpSource
    spec_types            = @($llamaTypes)
    supports_draft_dspine = [bool]($llamaTypes -contains 'draft-dspine' -or $llamaTypes -contains 'draft-dspine2')
    note                  = 'llama.cpp PR #31941 adds draft-dspine (DSpine v1 Qwen3-8B/27B) but is open/unmerged; Qwen4 DSpine2 is a different architecture.'
}

# --- 3. Strata --------------------------------------------------------------
$strataPath = Resolve-Qwen4OptionalPath -CliValue $StrataBin -EnvName 'STRATA_BIN_DIR' `
    -ConfigKeys @('strata_bin', 'strata_cmd') `
    -AutoCandidates @((Join-Path $env:LOCALAPPDATA 'Strata\terminal\current\bin\strata.cmd'))
if ($strataPath -and (Test-Path -LiteralPath $strataPath) -and (Get-Item -LiteralPath $strataPath).PSIsContainer) {
    $strataCmd = Join-Path $strataPath 'strata.cmd'
    if (Test-Path -LiteralPath $strataCmd) { $strataPath = $strataCmd }
}
$strataProbe = [pscustomobject]@{
    configured_path  = $strataPath
    path_exists      = [bool]($strataPath -and (Test-Path -LiteralPath $strataPath))
    drafting_modes   = @()
    dspine_mentions  = 0
    supports_dspine  = $null
    note             = 'Checked local Strata CLI/serve sources only; no server started.'
}
if ($strataProbe.path_exists) {
    $strataBinDir = Split-Path -Parent $strataPath
    $terminalDir = Split-Path -Parent $strataBinDir
    $mentions = 0
    $modes = @()
    $targets = @(
        (Join-Path $terminalDir 'strata_cli\launch\settings.py'),
        (Join-Path $terminalDir 'serve\qwen4_kind.py'),
        (Join-Path $terminalDir 'serve\hy4_kind.py'),
        (Join-Path $terminalDir 'strata_cli\launch\modelstate.py')
    )
    foreach ($tf in $targets) {
        if (Test-Path -LiteralPath $tf) {
            $txt = Get-Content -LiteralPath $tf -Raw -Encoding utf8 -ErrorAction SilentlyContinue
            if ($txt) {
                $mentions += ([regex]::Matches($txt, '(?i)dspine')).Count
                if ($modes.Count -eq 0) {
                    $mm = [regex]::Match($txt, 'DRAFTING_MODES\s*=\s*\(([^)]+)\)')
                    if ($mm.Success) {
                        $modes = @([regex]::Matches($mm.Groups[1].Value, '"([^"]+)"|''([^'']+)''') | ForEach-Object {
                            if ($_.Groups[1].Success) { $_.Groups[1].Value } else { $_.Groups[2].Value }
                        })
                    }
                }
            }
        }
    }
    $strataProbe.drafting_modes = @($modes)
    $strataProbe.dspine_mentions = $mentions
    $strataProbe.supports_dspine = ($mentions -gt 0)
}

# --- 4. Basalt-RTX40 --------------------------------------------------------
$basaltPath = Resolve-Qwen4OptionalPath -CliValue $BasaltBin -EnvName 'BASALT_BIN_DIR' -ConfigKeys @('basalt_bin')
if (-not $basaltPath) {
    $basaltBase = Get-Qwen4OptionalConfigValue -Key 'basalt_root'
    if ($basaltBase -and (Test-Path -LiteralPath $basaltBase)) {
        # This machine keeps vendor releases under <basalt_root>\v<version>\...\bin\basalt.exe.
        $found = @(Get-ChildItem -Path (Join-Path $basaltBase 'v*\*\bin\basalt.exe') -File -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending)
        if ($found.Count -gt 0) { $basaltPath = $found[0].FullName }
    }
}
if ($basaltPath -and (Test-Path -LiteralPath $basaltPath) -and (Get-Item -LiteralPath $basaltPath).PSIsContainer) {
    $exe = Get-ChildItem -LiteralPath $basaltPath -Filter 'basalt.exe' -File -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($exe) { $basaltPath = $exe.FullName }
}
$basaltProbe = [pscustomobject]@{
    configured_path = $basaltPath
    path_exists     = [bool]($basaltPath -and (Test-Path -LiteralPath $basaltPath))
    docs_path       = $null
    dspine_mentions = 0
    drafter_values  = @()
    supports_dspine = $null
    note            = 'Scanned local model docs only; no Basalt server started.'
}
if ($basaltProbe.path_exists) {
    $basaltRoot = Split-Path -Parent (Split-Path -Parent $basaltPath)
    $doc = Join-Path $basaltRoot 'docs\models\qwen4-35b-a3b.md'
    if (Test-Path -LiteralPath $doc) {
        $txt = Get-Content -LiteralPath $doc -Raw -Encoding utf8 -ErrorAction SilentlyContinue
        $basaltProbe.docs_path = $doc
        if ($txt) {
            $basaltProbe.dspine_mentions = ([regex]::Matches($txt, '(?i)dspine')).Count
            $basaltProbe.drafter_values = @([regex]::Matches($txt, '--drafter\s+(?:mtp|dflash2|[a-z0-9_\-]+)') | ForEach-Object { $_.Value } | Select-Object -Unique)
            $basaltProbe.supports_dspine = ($basaltProbe.dspine_mentions -gt 0)
        }
    }
}

# --- 5. SGLang / Python -----------------------------------------------------
$pyPath = Resolve-Qwen4OptionalPath -CliValue $Python -EnvName 'QWEN4_PYTHON' -ConfigKeys @('python')
if (-not $pyPath) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source
    if ($cmd) { $pyPath = $cmd }
}
if (-not $pyPath) {
    $cmd = Get-Command py -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source
    if ($cmd) { $pyPath = $cmd }
}
$sglangCmd = Resolve-Qwen4OptionalPath -CliValue $SglangBin -EnvName 'SGLANG_BIN' -ConfigKeys @('sglang_bin')
if (-not $sglangCmd) {
    $sc = Get-Command sglang, sglang.cmd -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($sc) { $sglangCmd = $sc.Source }
}
$pyInfo = [pscustomobject]@{
    path             = $pyPath
    version          = $null
    sglang           = $false
    sglang_dspine    = $false
    torch            = $false
    check_error      = $null
}
if ($pyPath -and (Test-Path -LiteralPath $pyPath)) {
    try { $pyInfo.version = ((& $pyPath --version 2>&1 | Out-String).Trim()) } catch { }
    $code = "import importlib.util as i, json; print(json.dumps({'sglang': bool(i.find_spec('sglang')), 'sglang_dspine': bool(i.find_spec('sglang_dspine')), 'torch': bool(i.find_spec('torch'))}))"
    try {
        $raw = (& $pyPath -c $code 2>&1 | Select-Object -Last 1 | Out-String).Trim()
        $obj = $raw | ConvertFrom-Json
        $pyInfo.sglang = [bool]$obj.sglang
        $pyInfo.sglang_dspine = [bool]$obj.sglang_dspine
        $pyInfo.torch = [bool]$obj.torch
    } catch {
        $pyInfo.check_error = $_.Exception.Message
    }
}
$sglangProbe = [pscustomobject]@{
    command_path      = $sglangCmd
    command_exists    = [bool]($sglangCmd -and (Test-Path -LiteralPath $sglangCmd))
    python            = $pyInfo
    official_install  = 'SGLang 1.0.0 + sglang-dspine (Python 3.11+), Qwen4 DSpine2 worker'
    supports_dspine   = [bool]($pyInfo.sglang -and $pyInfo.sglang_dspine)
}

# --- 6. HF cache / draft checkpoint ----------------------------------------
$hfCache = if ($env:HF_HOME) { $env:HF_HOME } else { Join-Path $env:USERPROFILE '.cache\huggingface\hub' }
$draftRepoDirName = 'models--tencent--Qwen4-35B-A3B-DSpine2-b8'
$draftCacheDir = Join-Path $hfCache $draftRepoDirName
$draftInfo = [pscustomobject]@{
    repo                      = 'tencent/Qwen4-35B-A3B-DSpine2-b8'
    hf_cache_dir              = $hfCache
    cache_dir_exists          = (Test-Path -LiteralPath $draftCacheDir)
    snapshots_with_weights    = @()
    config                    = $null
    config_source             = $null
}
$configCandidates = @()
if ($DraftConfig) {
    if ((Test-Path -LiteralPath $DraftConfig) -and (Get-Item -LiteralPath $DraftConfig).PSIsContainer) {
        $configCandidates += (Join-Path $DraftConfig 'config.json')
    } else {
        $configCandidates += $DraftConfig
    }
}
if (Test-Path -LiteralPath $draftCacheDir) {
    $snapDir = Join-Path $draftCacheDir 'snapshots'
    if (Test-Path -LiteralPath $snapDir) {
        foreach ($snap in (Get-ChildItem -LiteralPath $snapDir -Directory -ErrorAction SilentlyContinue)) {
            $cfg = Join-Path $snap.FullName 'config.json'
            if (Test-Path -LiteralPath $cfg) { $configCandidates += $cfg }
            $weights = Get-ChildItem -LiteralPath $snap.FullName -Filter '*.safetensors' -File -ErrorAction SilentlyContinue
            if ($weights) {
                $draftInfo.snapshots_with_weights += [pscustomobject]@{
                    snapshot = $snap.Name
                    weight_files = @($weights | ForEach-Object { $_.Name })
                    weight_bytes = [long](($weights | Measure-Object -Property Length -Sum).Sum)
                }
            }
        }
    }
}
foreach ($cfg in $configCandidates) {
    if ($cfg -and (Test-Path -LiteralPath $cfg)) {
        try {
            $j = Get-Content -LiteralPath $cfg -Raw -Encoding utf8 | ConvertFrom-Json
            $d2 = $j.dspine2_config
            $df = $j.dflash_config
            $draftInfo.config = [pscustomobject]@{
                architectures           = @($j.architectures)
                model_type              = $j.model_type
                base_model_name_or_path = $j.base_model_name_or_path
                num_hidden_layers       = $j.num_hidden_layers
                hidden_size             = $j.hidden_size
                intermediate_size       = $j.intermediate_size
                vocab_size              = $j.vocab_size
                block_size              = $j.block_size
                num_proposals           = $j.num_proposals
                max_position_embeddings = $j.max_position_embeddings
                use_fp8_weights         = [bool]$d2.use_fp8_weights
                target_layer_ids        = @($df.target_layer_ids)
                qsa_target_layers       = @($d2.qsa_target_layers)
            }
            $draftInfo.config_source = $cfg
            break
        } catch { }
    }
}

# --- 7. Local Qwen4 caches (metadata only) ----------------------------------
$qwen4Caches = @()
if (Test-Path -LiteralPath $hfCache) {
    foreach ($d in (Get-ChildItem -LiteralPath $hfCache -Directory -Filter 'models--*Qwen4*' -ErrorAction SilentlyContinue | Sort-Object Name)) {
        $snapRoot = Join-Path $d.FullName 'snapshots'
        $snapNames = @()
        $hasSafetensors = $false
        $hasGguf = $false
        if (Test-Path -LiteralPath $snapRoot) {
            $snaps = @(Get-ChildItem -LiteralPath $snapRoot -Directory -ErrorAction SilentlyContinue)
            $snapNames = @($snaps | ForEach-Object { $_.Name })
            foreach ($s in $snaps) {
                $files = @(Get-ChildItem -LiteralPath $s.FullName -Recurse -File -ErrorAction SilentlyContinue)
                if ($files | Where-Object { $_.Extension -eq '.safetensors' }) { $hasSafetensors = $true }
                if ($files | Where-Object { $_.Extension -eq '.gguf' }) { $hasGguf = $true }
            }
        }
        $qwen4Caches += [pscustomobject]@{
            cache_dir       = $d.Name
            snapshots       = $snapNames
            has_safetensors = $hasSafetensors
            has_gguf        = $hasGguf
        }
    }
}
$modelsDir = Resolve-Qwen4OptionalPath -EnvName 'QWEN4_MODELS_DIR' -ConfigKeys @('models_dir')

# --- 8. Assessment ----------------------------------------------------------
$draftWeightsPresent = @($draftInfo.snapshots_with_weights).Count -gt 0
$draftConfigPresent = $null -ne $draftInfo.config
$blockers = @()
if (-not $pyInfo.sglang) { $blockers += 'sglang is not installed in the checked Python' }
if (-not $pyInfo.sglang_dspine) { $blockers += 'sglang_dspine plugin is not installed in the checked Python' }
if (-not $draftWeightsPresent -and -not $draftConfigPresent) { $blockers += 'DSpine2-b8 checkpoint is not in the local HF cache (1,217,486,672 bytes / ~1.13 GiB download)' }
if ($gpu -and $gpu.memory_total_mib -lt 30000) { $blockers += 'official target is Qwen4-35B-A3B-FP8 (~56 GiB) / NVFP4 (~44 GiB incl PLE); 24 GB VRAM has no validated SGLang DSpine2 recipe' }
if (-not $llamaProbe.supports_draft_dspine) { $blockers += 'llama.cpp build lacks draft-dspine (and DSpine2 needs separate support)' }
if ($strataProbe.supports_dspine -ne $true) { $blockers += 'Strata local build has no DSpine drafting mode' }
if ($basaltProbe.supports_dspine -ne $true) { $blockers += 'Basalt local build has no DSpine drafter option' }
if ($sglangCmd -eq $null) { $blockers += 'sglang command not found on PATH/config' }

$result = [pscustomobject]@{
    generated_utc = (Get-Date).ToUniversalTime().ToString('o')
    probe         = 'dspine'
    host          = [pscustomobject]@{
        os         = [System.Environment]::OSVersion.VersionString
        powershell = $PSVersionTable.PSVersion.ToString()
    }
    gpu            = $gpu
    llama_cpp      = $llamaProbe
    strata         = $strataProbe
    basalt_rtx40   = $basaltProbe
    sglang         = $sglangProbe
    dspine         = $draftInfo
    qwen4_caches   = @($qwen4Caches)
    models_dir     = $modelsDir
    assessment     = [pscustomobject]@{
        official_engine_path  = 'SGLang 1.0.0 + sglang-dspine plugin (Qwen4 DSpine2 worker)'
        ready_for_benchmark   = [bool]($pyInfo.sglang -and $pyInfo.sglang_dspine -and ($draftWeightsPresent -or $draftConfigPresent))
        blockers              = @($blockers)
    }
}

$json = $result | ConvertTo-Json -Depth 8
if (-not $NoWrite) {
    if (-not $Out) {
        $stamp = (Get-Date).ToString('yyyyMMdd-HHmmss')
        $Out = Join-Path 'results\qwen4-2026-12' "dspine-probe-$stamp.json"
    }
    if (-not [System.IO.Path]::IsPathRooted($Out)) { $Out = Join-Path $RepoRoot $Out }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Out) | Out-Null
    [System.IO.File]::WriteAllText($Out, $json, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "probe JSON: $Out" -ForegroundColor Green
}
Write-Host ''
Write-Host ("GPU                : {0} ({1} MiB total, {2} MiB free, cc {3})" -f $(if ($gpu) { $gpu.name } else { 'n/a' }), $(if ($gpu) { $gpu.memory_total_mib } else { 0 }), $(if ($gpu) { $gpu.memory_free_mib } else { 0 }), $(if ($gpu) { $gpu.compute_cap } else { 'n/a' }))
Write-Host ("llama.cpp dspine   : {0} ({1})" -f $llamaProbe.supports_draft_dspine, $llamaProbe.help_source)
Write-Host ("Strata dspine      : {0} (modes: {1})" -f $strataProbe.supports_dspine, ($strataProbe.drafting_modes -join ', '))
Write-Host ("Basalt dspine      : {0}" -f $basaltProbe.supports_dspine)
Write-Host ("SGLang + dspine    : {0} (sglang={1}, plugin={2}, torch={3})" -f $sglangProbe.supports_dspine, $pyInfo.sglang, $pyInfo.sglang_dspine, $pyInfo.torch)
Write-Host ("DSpine2 checkpoint : cache={0}, weights={1}, config={2}" -f $draftInfo.cache_dir_exists, $draftWeightsPresent, $draftConfigPresent)
Write-Host ("Ready for benchmark: {0}" -f $result.assessment.ready_for_benchmark)
Write-Host ("Blockers           : {0}" -f (@($blockers) -join ' | '))
