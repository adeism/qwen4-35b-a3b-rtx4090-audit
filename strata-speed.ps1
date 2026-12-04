# ============================================================================
#  strata-speed.ps1 - kecepatan maksimal (Qwen4-35B-A3B di Strata)
#
#  Terukur di mesin ini, Strata q4-lite 0.1.74, UD-IQ4_XS, 131.072 konteks,
#  KV int8, MTP OFF, prefix dingin:
#      prefill 5.786 tok/s | decode 228,4 tok/s
#
#  Bandingkan dengan llama.cpp pada IQ4_XS + MTP: 145-175 tok/s.
#  Dengan MTP dihidupkan di Strata, angka ini akan naik lagi.
#
#  Yang dipilih dan kenapa:
#    - UD-IQ4_XS : seluruh bobot muat di VRAM (21,2 GB terpakai, 2,9 GB sisa)
#    - --effort off : model tidak "berpikir" dulu, jawaban langsung
#    - --mtp on : draft layer; Unduhan sekali ~0,9 GB saat pertama diaktifkan
#    - --context 131072 : target wajib 128K
#
#  Catatan: --ple q8 (engram Q8_0, kualitas sedikit lebih baik) TIDAK dipakai di
#  sini karena mengunduh 21,8 GB. Default q4 memakai engram yang sudah ada.
#
#  Dry run default. Tambahkan -Run untuk benar-benar menjalankan.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\strata-profile.ps1') -Preset speed -Port 18099 @args
