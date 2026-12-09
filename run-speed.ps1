# ============================================================================
#  run-speed.ps1 - profil KECEPATAN MAKSIMAL (128K, single stream)
#
#  Dasarnya: di RTX 4090, quant yang bobotnya MUAT di VRAM jauh lebih cepat
#  daripada yang expert-nya harus lewat PCIe.
#      UD-Q4_K_XL  : 2.324 MiB di GPU + 20.673 MiB expert di host  -> 77 tok/s
#      UD-IQ4_XS   : 19.222 MiB SEMUA di GPU                       -> 119 tok/s
#  Karena itu profil tercepat memakai IQ4_XS, bukan quant terbesar.
#
#  Terukur di mesin ini lewat chat API asli (110.056 token, MTP draft-mtp):
#      prefill 7.083 tok/s | decode 145,0 tok/s | 79 token jawaban
#      acceptance MTP 0,800 (pos-0 1,000, pos-1 0,600)
#      uji isi dokumen: 4/4 fakta benar, termasuk urutan kemunculannya
#
#  Yang membuatnya cepat:
#    - IQ4_XS  : seluruh bobot resident di VRAM, nol expert streaming
#    - ubatch 1024 : compute buffer hanya 850 MiB. ubatch 2048 menaikkannya ke
#                ~1.590 MiB dan menyisakan <400 MiB VRAM -> prefill bisa runtuh
#    - -ot per_layer_token_embd=CPU : engram eksplisit di CPU, tidak rebutan VRAM
#    - q8_0 KV : 128K hanya 1,7 GB, setengah dari f16
#    - MTP n-max 3 : 128K terukur 251,6 tok/s (n2: 212,0; n4: 260,2), VRAM sama
#                dengan n-max 2
#    - load-mode none : expert/host buffer jadi pinned CUDA_Host, bukan
#                pageable CPU_Mapped (terukur 61,3 -> 75,8 tok/s)
#
#  Di 128K, --fit menempatkan sendiri dengan benar (19.222 MiB di GPU,
#  333 MiB di host), jadi -ngl sengaja TIDAK dipaksa supaya proteksi --fit
#  tetap hidup kalau suatu saat angkanya berubah.
#
#  Trade-off: IQ4_XS sedikit di bawah Q4_K_XL pada KLD/top-1, tetapi
#  RULER long-context 32K/64K/128K tetap 1.000 (setara Q8_K_XL).
#
#  Dry run default. Tambahkan -Run untuk benar-benar menyalakan server.
# ============================================================================
$ErrorActionPreference = 'Stop'

& (Join-Path $PSScriptRoot 'scripts\launch-profile.ps1') `
    -Profile 128k `
    -Quant iq4xs `
    -KV q8_0 `
    -Ubatch 1024 `
    -CtxCheckpoints 8 `
    -CacheRamMiB 16384 `
    -SpecType draft-mtp `
    -SpecDraftNMax 3 `
    -Port 18936 `
    @args
