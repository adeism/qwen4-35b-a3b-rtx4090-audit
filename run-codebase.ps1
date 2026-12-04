# ============================================================================
#  run-codebase.ps1 - profil untuk MEMAHAMI CODEBASE (64K - 262K)
#
#  Beban kerja codebase berbeda dari chat: satu prompt besar berisi banyak file,
#  lalu jawaban yang relatif pendek. Artinya PRE-FILL yang mendominasi.
#  Terukur di mesin ini:
#      llama.cpp IQ4_XS : prefill 7.083 tok/s  (110K prompt -> ~16 detik)
#      Strata   IQ4_XS  : prefill 5.786 tok/s  (110K prompt -> ~20 detik)
#  Jadi untuk membaca repo, llama.cpp ~20% lebih cepat pada prompt besar,
#  meski Strata lebih cepat saat generate panjang.
#
#  Pemetaan otomatis (bisa ditimpa dengan -Engine / -Prefer):
#    64K - 128K : llama.cpp, IQ4_XS q8_0. Seluruh bobot di VRAM, prefill tercepat.
#                 -Prefer quality -> Q4_K_XL + f16 KV (masih muat).
#    192K       : llama.cpp, Q4_K_XL q8_0. Strata belum punya preset 192K, dan
#                 IQ4_XS di llama.cpp sudah tidak nyaman (sisa VRAM tipis).
#    256K       : Strata IQ4_XS (overhead VRAM ~2,6 GB lebih rendah) untuk
#                 kecepatan; -Prefer quality -> llama.cpp Q4_K_XL (expert
#                 di-cache di host, tetap muat di 256K).
#
#  --cache-ram 32768 + --cache-reuse 256 khusus profil ini: saat bertanya
#  berkali-kali tentang repo yang sama, prefix besar dipakai ulang sehingga
#  prefill berikutnya nyaris gratis.
#
#  Contoh:
#      .\run-codebase.ps1 -Kb 128
#      .\run-codebase.ps1 -Kb 128 -Prefer quality -Run
#      .\run-codebase.ps1 -Kb 256 -Run
# ============================================================================
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('64', '96', '128', '192', '256')][string]$Kb,
    [ValidateSet('auto', 'llama', 'strata')][string]$Engine = 'auto',
    [ValidateSet('speed', 'quality')][string]$Prefer = 'speed',
    [int]$Port = 18936,
    [switch]$Run
)

$ErrorActionPreference = 'Stop'
$ctx = [int]$Kb * 1024

# --- engine + model decision ---------------------------------------------
$why = @()
if ($Engine -eq 'auto') {
    if ($ctx -ge 262144) {
        $Engine = if ($Prefer -eq 'quality') { 'llama' } else { 'strata' }
        $why += '256K: Strata IQ4_XS punya overhead VRAM ~2,6 GB lebih rendah'
    } else {
        $Engine = 'llama'
        $why += 'prefill llama.cpp lebih cepat, dan itu yang dominan saat membaca repo'
    }
}

if ($Engine -eq 'strata' -and $ctx -ne 131072 -and $ctx -ne 262144) {
    Write-Host "Strata hanya punya preset 128K dan 256K; $Kb K tidak tersedia." -ForegroundColor Yellow
    Write-Host "Pakai -Kb 128 atau -Kb 256, atau -Engine llama untuk $Kb K." -ForegroundColor Yellow
    exit 1
}

if ($Engine -eq 'strata') {
    $quant = 'iq4xs'; $kv = 'q8_0'
} elseif ($Prefer -eq 'quality' -and $ctx -le 131072) {
    $quant = 'q4kxl'; $kv = 'f16'
    $why += 'Q4_K_XL + f16 KV karena kualitas diminta dan masih muat'
} elseif ($ctx -ge 196608) {
    $quant = 'q4kxl'; $kv = 'q8_0'
    $why += 'Q4_K_XL: expert di-cache di host, satu-satunya yang muat di >=192K'
} else {
    $quant = 'iq4xs'; $kv = 'q8_0'
}

$kvKiB = if ($kv -eq 'f16') { 25 } else { 15 }
$kvMiB = [int]($ctx * $kvKiB / 1024)

Write-Host ''
Write-Host "Codebase preset : $Kb K  ($('{0:N0}' -f $ctx) token)" -ForegroundColor Cyan
Write-Host "Engine          : $Engine"
Write-Host "Model           : $($quant.ToUpper())   KV: $kv  (~$('{0:N0}' -f $kvMiB) MiB)"
Write-Host "Port            : $Port"
Write-Host "Alasan          : $($why -join '; ')"
Write-Host ''

# --- dispatch -------------------------------------------------------------
if ($Engine -eq 'strata') {
    $p = @{
        Preset = $(if ($ctx -ge 262144) { 'balanced' } else { 'speed' })
        Port   = $Port
    }
    if ($Run) { $p.Run = $true }
    & (Join-Path $PSScriptRoot 'scripts\strata-profile.ps1') @p
} else {
    $p = @{
        Profile        = $(if ($ctx -ge 196608) { '256k' } else { '128k' })
        Quant          = $quant
        KV             = $kv
        # ubatch matters for VRAM here, measured:
        #   IQ4_XS  (all weights resident) : ubatch 2048 leaves ~300 MiB free at
        #           128K and prefill drops 7.083 -> 2.390 tok/s; 1024 keeps ~1,9 GB.
        #   Q4_K_XL (experts in host)      : ubatch 2048 is faster (1.879 vs 1.036),
        #           because the moe-cache absorbs the extra compute buffer.
        Ubatch         = $(if ($quant -eq 'iq4xs') { 1024 } else { 2048 })
        CtxCheckpoints = 8
        CacheRamMiB    = 32768
        CacheReuse     = 256
        SpecType       = 'draft-mtp'
        SpecDraftNMax  = 2
        Port           = $Port
    }
    if ($ctx -ne 131072 -and $ctx -ne 262144) { $p.Ctx = $ctx }
    # Q4_K_XL must keep its experts in host RAM; otherwise --fit packs the whole
    # model on the GPU and prefill collapses (measured 68.9 tok/s at 192K).
    # The cache size must ALSO be explicit: with --cpu-moe, 'auto' allocated
    # nothing and left 13.9 GB of VRAM idle (decode 54.7 tok/s).
    if ($quant -eq 'q4kxl') {
        $p.CpuMoe = $true
        $p.MoeCacheMiB = switch ($ctx) {
            131072 { 12600 }
            196608 { 12800 }
            default { 11600 }   # 262144
        }
    }
    if ($Run) { $p.Run = $true }
    & (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') @p
}
