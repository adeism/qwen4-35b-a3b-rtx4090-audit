# ============================================================================
#  run-balanced.ps1 - titik seimbang, 256K, engine llama.cpp
#
#  RIWAYAT: versi pertama profil ini memakai UD-IQ4_XS dan GAGAL. Pada 256K,
#  IQ4_XS harus resident penuh (19,2 GB) + KV 3,4 GB + compute, sehingga sisa
#  VRAM hanya ~456 MiB dan prefill runtuh ke 277-320 tok/s.
#
#  Versi ini memakai UD-Q4_K_XL dengan expert di host RAM:
#
#      --cpu-moe                 expert -> pinned host RAM (CUDA_Host)
#      --moe-cache-mib 11000     cache expert di VRAM (WAJIB eksplisit!)
#
#  Kenapa eksplisit: dengan --cpu-moe, '--moe-cache-mib auto' mengalokasikan
#  cache NOL. Terukur: hanya 7.096 MiB terpakai, 13.902 MiB VRAM menganggur,
#  decode 54,7 tok/s. Setelah eksplisit, cache jadi 11.995 MiB (57% expert
#  resident) dan decode 128K naik 43,4 -> 89,1 tok/s.
#
#  Terukur di mesin ini (248.041 token terisi):
#      prefill 1.754 tok/s | decode 61,3 tok/s | VRAM 23.167 MiB
#
#  Catatan: prefill Q4_K_XL hanya ~1.750 tok/s karena expert lewat PCIe.
#  Kalau prefill lebih penting daripada kualitas Q4_K_XL, pakai Strata:
#      .\strata-balanced.ps1
#  yang mengukur 6.250 tok/s prefill / 110,3 tok/s decode pada 233.814 token.
#
#  Dry run default. Tambahkan -Run untuk benar-benar menyalakan server.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 256k `
    -Quant q4kxl `
    -KV q8_0 `
    -Ubatch 2048 `
    -CtxCheckpoints 8 `
    -CacheRamMiB 24576 `
    -CpuMoe `
    -MoeCacheMiB 11000 `
    -SpecType draft-mtp `
    -SpecDraftNMax 2 `
    -Port 18936 `
    @args
