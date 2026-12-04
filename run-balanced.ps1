# ============================================================================
#  run-balanced.ps1 - profil SEIMBANG (256K, single stream)
#
#  Titik tengah: tetap IQ4_XS dengan semua bobot di VRAM (kualitas &
#  kecepatan terjaga), tetapi konteks dinaikkan ke 256K - yang sesuai dengan
#  saran Qwen untuk budget reasoning (maks 262.144 token).
#
#  Anggaran VRAM terukur pada 256K, IQ4_XS, q8_0 KV, -ngl 99, MTP:
#      CUDA0 model buffer     19.221,94 MiB   <-- semua bobot di GPU
#      CUDA_Host model buffer    333,44 MiB   <-- praktis nol spill
#      main KV (q8_0)           2.720,00 MiB
#      indexer KV                 680,00 MiB
#      RS (SSM state)              68,13 MiB
#      draft KV (MTP)             640,00 MiB
#      compute                    ~1.590 MiB
#      total terpakai           ~23.683 MiB dari 24.563 MiB
#
#  Catatan penting: profil ini WAJIB memakai -ngl 99.
#  Tanpa itu, --fit memangkas n-gpu-layers per-layer dan hasilnya buruk:
#  terukur hanya 2.054 MiB bobot di GPU dengan 17.501 MiB expert di host.
#
#  PERINGATAN hasil uji 240K: dengan ubatch 1024 sisa VRAM hanya ~456 MiB dan
#  prefill RUNTUH ke ~320 tok/s (bukan bertahap - langsung jatuh dari awal).
#  Karena itu profil ini memakai ubatch 512 dan checkpoint 4 untuk memberi
#  ruang compute. Kalau masih di bawah 1.000 tok/s prefill, turunkan ke
#  -Profile 128k; 256K di 24 GB memang di tepi.
#
#  Dry run default. Tambahkan -Run untuk benar-benar menyalakan server.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 256k `
    -Quant iq4xs `
    -KV q8_0 `
    -Ubatch 512 `
    -CtxCheckpoints 4 `
    -CacheRamMiB 24576 `
    -Ngl 99 `
    -SpecType draft-mtp `
    -SpecDraftNMax 2 `
    -Port 18936 `
    @args
