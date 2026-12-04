# ============================================================================
#  run-quality.ps1 - profil KUALITAS MAKSIMAL yang masih muat (128K)
#
#  Dua pilihan yang menaikkan kualitas, dan harganya:
#
#  1. Quant UD-Q4_K_XL, bukan IQ4_XS.
#     Dari tabel Unsloth:  mean KLD 0,0375 vs 0,0532
#                          top-1 agreement 93,20% vs 91,83%
#     Harganya: bobot tak muat di 24 GB, jadi ~20 GB expert harus lewat PCIe.
#     Decode terukur turun ke 75-87 tok/s pada 120K terisi.
#
#  2. KV cache f16, bukan q8_0.
#     f16 = bit-exact, tanpa kuantisasi pada K/V. Biayanya 3,2 GB di 128K
#     (vs 1,9 GB untuk q8_0), yang mengurangi porsi expert resident di VRAM.
#
#  MTP tetap dipakai: speculative decoding bersifat lossless - setiap draft
#  diverifikasi terhadap model target, jadi distribusi output tidak berubah.
#
#  Terukur (120K terisi, f16 KV, MTP):
#      prefill ~1.879 tok/s | decode ~75,8 tok/s | VRAM ~23.388 MiB
#      expert resident ~74% dari 20.928 MiB
#
#  Kalau kualitas lebih penting daripada 128K, turunkan konteks dan naikkan
#  quant - tetapi quant di atas Q4_K_XL (UD-Q5/Q6) belum ada di disk dan
#  butuh unduhan >1 GB, jadi tidak dipakai di sini.
#
#  Dry run default. Tambahkan -Run untuk benar-benar menyalakan server.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 128k `
    -Quant q4kxl `
    -KV f16 `
    -Ubatch 2048 `
    -CtxCheckpoints 26 `
    -CacheRamMiB 16384 `
    -SpecType draft-mtp `
    -SpecDraftNMax 2 `
    -Port 18936 `
    @args
