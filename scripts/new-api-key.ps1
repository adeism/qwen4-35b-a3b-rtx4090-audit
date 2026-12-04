# Generate a random API key for the standalone benchmark/server profiles.
# Writes it once; refuses to overwrite an existing key.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$keyFile = Join-Path $root 'api-key.txt'

if (Test-Path $keyFile) {
    Write-Host "Key already exists: $keyFile (leaving it untouched)" -ForegroundColor Yellow
    exit 0
}

$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$key = -join ($bytes | ForEach-Object { $_.ToString('x2') })

# No trailing newline: llama-server reads one key per line.
[System.IO.File]::WriteAllText($keyFile, $key, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Wrote new API key to $keyFile" -ForegroundColor Green
