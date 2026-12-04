# ============================================================================
#  strata-quality.ps1 - kualitas maksimal
#
#  UD-Q4_K_XL, 131.072 konteks, KV int8, MTP on, effort xhigh.
#
#  Terukur di Strata pada quant ini (24.451 / 91.282 token):
#      prefill 6.150 / 6.657 tok/s | decode 188,3 / 141,5 tok/s
#  llama.cpp pada Q4_K_XL hanya 95,8 / 86,6 tok/s, jadi Strata tetap unggul
#  walau memakai quant yang lebih berat.
#
#  Pilihan kualitas, dan harganya:
#    - UD-Q4_K_XL  : KLD 0,0375 vs 0,0532 (IQ4_XS), top-1 93,20% vs 91,83%
#    - --effort xhigh : model berpikir paling lama. Paling lambat, paling teliti.
#    - KV int8     : setara q8_0. fp16 TIDAK muat: KV 128K jadi ~6,4 GB dan
#                    model 22,7 GB sudah menempati VRAM.
#    - --ple q4    : engram yang sudah ada. q8 (21,8 GB unduhan) menurunkan KLD
#                    ~6% pada Q4_K_XL kalau Anda mau mengunduhnya nanti.
#
#  Dry run default. Tambahkan -Run untuk benar-benar menjalankan.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\strata-profile.ps1') -Preset quality -Port 18099 @args
