# Shared portable config resolver for Qwen4 audit PowerShell scripts.
# Resolution order: explicit CLI value > environment variable > scripts/config.local.json > actionable error.
# Copy scripts/config.example.json to scripts/config.local.json and edit the placeholders.

$script:Qwen4ConfigDir = $PSScriptRoot

function Get-Qwen4LocalConfig {
    $path = Join-Path $script:Qwen4ConfigDir 'config.local.json'
    if (-not (Test-Path $path)) { return $null }
    try {
        return Get-Content -Path $path -Raw -Encoding UTF8 | ConvertFrom-Json
    } catch {
        throw "Invalid JSON in $path : $($_.Exception.Message)"
    }
}

function Get-Qwen4ConfigValue {
    param($Config, [string]$Key)
    if ($null -eq $Config) { return $null }
    $prop = $Config.PSObject.Properties[$Key]
    if ($null -eq $prop) { return $null }
    return $prop.Value
}

function Resolve-Qwen4ConfigString {
    param(
        [bool]$HasCli = $false,
        [string]$CliValue = '',
        [string]$EnvName = '',
        [string]$ConfigKey = '',
        [string]$ParamName = '',
        [string]$ExampleKey = '',
        [string]$DefaultValue = ''
    )
    if ($HasCli -and -not [string]::IsNullOrWhiteSpace($CliValue)) { return $CliValue }
    if ($EnvName) {
        $ev = [Environment]::GetEnvironmentVariable($EnvName)
        if (-not [string]::IsNullOrWhiteSpace($ev)) { return $ev }
    }
    $cfg = Get-Qwen4LocalConfig
    $cv = Get-Qwen4ConfigValue -Config $cfg -Key $ConfigKey
    if ($null -ne $cv -and -not [string]::IsNullOrWhiteSpace([string]$cv)) { return [string]$cv }
    if (-not [string]::IsNullOrWhiteSpace($DefaultValue)) { return $DefaultValue }
    $cfgPath = Join-Path $script:Qwen4ConfigDir 'config.local.json'
    $how = "Copy scripts/config.example.json to scripts/config.local.json and set '$ExampleKey'"
    if ($EnvName) { $how += ", set environment variable $EnvName" }
    if ($ParamName) { $how += ", or pass -$ParamName" }
    throw "Missing configuration value. $how (config path checked: $cfgPath)."
}
