# ============================================================================
#  strata-balanced.ps1 - titik seimbang
#
#  UD-IQ4_XS, 262.144 konteks, KV int8, MTP on, effort high (default model).
#
#  Kenapa 256K: Qwen menyarankan maksimum 262.144 token untuk reasoning, jadi
#  ini plafon yang masih sesuai desain model.
#
#  Peringatan jujur: 256K di 24 GB masih di tepi. Di llama.cpp kombinasi ini
#  GAGAL (prefill runtuh ke 277-320 tok/s karena sisa VRAM ~456 MiB). Di Strata
#  anggarannya lebih lega (IQ4_XS hanya 21,2 GB pada 128K, sisa 2,9 GB), tetapi
#  256K menambah ~1,7 GB KV sehingga sisa menjadi ~1,2 GB. Karena itu
#  --vram-reserve-mib dinaikkan ke 1024 dan parallel 1.
#
#  Kalau start gagal atau decode jatuh di bawah 100 tok/s, turunkan konteks:
#      .\strata-balanced.ps1 -Run   ->   tambahkan  --context 196608
#
#  Dry run default. Tambahkan -Run untuk benar-benar menjalankan.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\strata-profile.ps1') -Preset balanced -Port 18099 @args
