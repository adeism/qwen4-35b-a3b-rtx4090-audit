# Qwen4-35B-A3B — Audit, Optimasi, dan Benchmark Lokal

Mesin: RTX 4090 24 GB · i9-13900K (24C/32T) · 128 GB RAM · Windows 11

Proyek: `C:\Users\MSI\qwen4-a3b-bench`

---

## Ringkasan eksekusi

| Target | Status | Bukti |
|---|---|---|
| **128K stabil, tanpa OOM** | **LULUS** | 120.036 token terisi penuh (`truncated=0`), 4/4 uji retrieval benar, peak VRAM 23.398 MiB |
| **256K (stretch)** | **GAGAL sebagian** | Muat (23.683 MiB) tetapi prefill runtuh ke 277–320 tok/s karena sisa VRAM ~456 MiB |
| **512K (uji kelayakan)** | **Tidak disarankan** | Di luar desain Qwen (reasoning ≤262K + jawaban ≤131K); KV saja 7,7 GB |
| Kecepatan terbaik | **7.083 tok/s prefill, 165 tok/s decode** | UD-IQ4_XS + MTP, 128K, chat API asli |

Kesimpulan utama: **UD-IQ4_XS, bukan UD-Q4_K_XL, adalah quant yang benar untuk 24 GB.**
Q4_K_XL (33,75 GiB) memaksa ~20 GB expert lewat PCIe tiap token dan mentok di
75–87 tok/s. IQ4_XS menaruh 19.222 MiB bobot penuh di VRAM → 145–175 tok/s.

---

## Tahap 1 — Lingkungan

| Item | Nilai |
|---|---|
| OS | Windows 11 Pro Education 26200 |
| Driver | 616.92 |
| GPU | RTX 4090, 24.563 MiB |
| CPU | i9-13900K, 24C/32T (8 P-core + 16 E-core) |
| RAM | 128 GB |
| Engine | llama.cpp **build 12966** (`8c5da94e7`), MSVC 19.44, "Compiled by the Unsloth team" |
| Studio | Unsloth Studio Desktop 0.1.929-beta |

### Pemakaian VRAM saat idle

`nvidia-smi` tidak melaporkan per-proses di WDDM, jadi dipakai counter
`GPU Process Memory(*)\Local Usage`.

| Konsumen | MiB |
|---|---|
| `llama-server.exe` | 22.621 |
| seluruh proses lain (84 proses) | **569** |
| terbesar non-llama (`craft-anything`) | 97 |
| `dwm` | 83 |

**Tidak ada satu pun proses non-llama >300 MB.** Total desktop ±0,6–1,1 GB,
dan angka itulah yang dipakai sebagai reserve di semua perhitungan.

### Inventaris model

| File | Ukuran |
|---|---|
| `UD-Q4_K_XL` shard 1 + 2 | 23,02 + 10,73 = **33,75 GiB** |
| `UD-IQ4_XS` shard 1 + 2 | 19,11 + 10,73 = **29,84 GiB** |
| `mmproj-F16.gguf` | 0,84 GiB |

Dua catatan:

* `blobs\513d029c…` tampak 0 byte tetapi itu **symlink ke shared-blob store**
  (`hub\blobs\bf\bf4ee…`, 19,11 GiB). Bukan unduhan rusak.
* Shard 2 dipakai bersama oleh Q4_K_XL dan IQ4_XS. Ini **bukan** bug: shard 2
  adalah tabel engram (PLE) yang memang byte-identik di semua quant. Sumber
  Strata mengonfirmasi hal yang sama secara independen.

### Arsitektur (dibaca dari metadata GGUF)

`qwen4exp` · 41 blok · context 1.048.576 · embd 2.048 · 16 head / **2 KV head**
· key/value 256 · 256 expert (8 aktif) · expert FF 512.

Hibrida: **10 layer full attention** (Qwen Sparse Attention, indexer `top_k 2048`)
+ 30 layer Gated DeltaNet (state tetap) + 1 layer MTP.

---

## Tahap 2 — Verifikasi flag (b12966)

Semua nama flag diverifikasi lewat `llama-server.exe --help`, bukan ditebak.
Berkas lengkap: `llama-server-help.txt`.

| Diminta | Ada? | Bentuk resmi |
|---|---|---|
| single stream | ya | `-np, --parallel N` |
| context | ya | `-c, --ctx-size N` |
| KV quantization | ya | `-ctk/--cache-type-k`, `-ctv/--cache-type-v`; `f32 f16 bf16 f8_e4m3 q8_0 q4_0 q4_1 iq4_nl q5_0 q5_1` |
| cache RAM | ya | `-cram, --cache-ram N\|auto` |
| fit | ya | `-fit, --fit [on\|off]` (default on) |
| MoE cache | ya | `--moe-cache-mib N\|auto` |
| vision di CPU | ya | `--mmproj-offload / --no-mmproj-offload` |
| flash attention | ya | `-fa, --flash-attn [on\|off\|auto]` |
| thread | ya | `-t/--threads`, `-tb/--threads-batch` |
| `--no-context-shift` | ya | pasangan `--context-shift` |
| `--ubatch-size` | ya | `-ub, --ubatch-size N` |
| `--ctx-checkpoints` | ya | `-ctxcp, --ctx-checkpoints N` + `--checkpoint-min-step` |
| `--defrag` | **tidak** | tidak ada |
| `--mlock` / `--mmap` | **tidak** | dihapus di fork ini |

Tambahan yang ditemukan dan dipakai: `--kv-unified`, `--moe-cache-cpu-share`,
`-ncmoe/--n-cpu-moe`, `-ot/--override-tensor`, `-C/-Cr` (afinitas CPU),
`--fit-ctx`, `--load-mode`, `--lazy-mode`, `--spec-type` (menerima daftar
dipisah koma), `--spec-draft-n-max`.

---

## Tahap 3 — Memori nyata dan anggaran KV

### Buffer terukur (bukan estimasi)

`-c 149248 --parallel 4`, Q4_K_XL:

| Buffer | MiB |
|---|---|
| CPU model (engram, selalu host) | 10.986,57 |
| CUDA0 model (dense/attention) | 2.324,32 |
| CUDA_Host model (expert, pinned) | 20.672,81 |
| CUDA0 KV (utama) | 2.915,00 |
| CUDA0 KV (indexer) | 728,75 |
| CUDA0 RS (state SSM, 4 slot) | 252,38 |
| CUDA0 compute @ ubatch 2048 | 2.681,93 |
| MoE cache (auto) | 13.082,72 dari 20.400 |

### Biaya KV per token

```
utama   = 10 layer × 2 KV head × (256 K + 256 V) × 2 B = 20,0 KiB/token  [f16]
indexer = 5,0 KiB/token                                  [f16, tidak terpengaruh -ctk/-ctv]
total   = 25,0 KiB/token
```

Cek silang: 149.248 × 20,0 KiB = 2.915 MiB — **persis** buffer terukur.
149.248 × 5,0 KiB = 729 MiB — persis. Model hitungannya valid.

| Konteks | f16 | q8_0 | q4_0 |
|---|---|---|---|
| 128K | 3,20 GiB | 1,92 GiB | 1,28 GiB |
| 256K | 6,40 GiB | 3,84 GiB | 2,56 GiB |
| 512K | 12,80 GiB | 7,68 GiB | 5,12 GiB |

### Apakah 128K muat tanpa eviction berlebihan?

**Ya, dengan margin.** Pada Q4_K_XL 128K f16, `--fit` menaruh 2.324 MiB di GPU,
20.673 MiB di host, dan memberi MoE cache 15.175 MiB dari 20.400 — **74%
expert resident**. Pada IQ4_XS 128K, seluruh 19.222 MiB bobot resident di GPU
(0% streaming).

---

## Hasil benchmark

Prompt sintetis berstruktur (prosa + Python/TypeScript/C++ + JSON + CSV),
nonce unik di baris pertama, `cache_prompt:false` sehingga `prompt_n` = prefill
sungguhan. `ignore_eos:true` agar seluruh jendela decode terukur.

### Kurva konteks — Q4_K_XL, config Studio asli (149K pool, f16, ubatch 2048)

| Prompt terisi | Prefill tok/s | Decode tok/s | Peak VRAM |
|---|---|---|---|
| 2.000 | 2.189 | 101,7 | 23.746 |
| 7.964 | 2.315 | 101,4 | 23.746 |
| 32.000 | 2.395 | 95,8 | 23.746 |
| 63.832 | 2.334 | 88,8 | 23.830 |
| **120.036** | **2.235** | **86,6** | 23.834 |

Prefill praktis **datar** (indexer sparse + 30 layer recurrent). Decode turun
halus 101,7 → 86,6 (−15%).

### Perbandingan konfigurasi pada ~120K terisi

| Konfigurasi | Prefill | Decode | Catatan |
|---|---|---|---|
| Q4_K_XL, f16, ub 2048, tanpa MTP | 1.879 | 75,8 | `load-mode none` |
| Q4_K_XL, q8_0, ub 1024, **MTP** | 1.036 | 77,1 | MTP nyaris tak menolong |
| **IQ4_XS, q8_0, ub 1024, MTP** | 5.207 | **119,0** | acceptance 0,808 |
| IQ4_XS + MTP + `ngram-mod` | 5.228 | 101,5 | **lebih buruk** |
| **IQ4_XS + MTP + `-ot` engram** | **7.083** | **145,0** | chat API asli, 110K |

MTP tidak menolong Q4_K_XL karena bottleneck-nya streaming expert lewat PCIe:
setiap draft tetap butuh forward pass penuh. Pada IQ4_XS (expert resident)
MTP bekerja seperti seharusnya.

### Uji nyata (bukan sekadar throughput)

Dokumen teknis panjang, 4 fakta ditanam di posisi 5% / 30% / 62% / 93%,
dijawab lewat `/v1/chat/completions` dengan thinking aktif.

| Uji | Prompt | Hasil | Prefill | Decode | Wall |
|---|---|---|---|---|---|
| Retrieval 4 fakta | 110.056 | **4/4 benar** | 7.083 | 145,0 | 16,2 s |
| Urutan kemunculan | 85.717 | **4/4 benar & berurutan** | 7.597 | 165,2 | 13,3 s |

Jawaban: `1: ap-southeast-3 / 2: 47 / 3: Rahmawati / 4: 0x9F3A-B71C` — format
diminta dipatuhi tanpa basa-basi.

---

## Preset codebase (64K – 256K), terukur

Satu driver, satu server pada satu waktu, `cache_prompt=false`.

| Preset | Quant | KV | Ctx | Prompt terisi | Prefill tok/s | Decode tok/s | Peak VRAM |
|---|---|---|---|---|---|---|---|
| 64K | IQ4_XS | q8_0 | 65.536 | 56.164 | **7.538** | **202,5** | 21.947 |
| 96K | IQ4_XS | q8_0 | 98.304 | 88.231 | 7.387 | 136,6 | 22.743 |
| 128K | IQ4_XS | q8_0 | 131.072 | 120.042 | 7.101 | 126,1 | 23.555 |
| 128K quality | Q4_K_XL | f16 | 131.072 | 120.042 | 1.853 | 89,1 | 22.767 |
| 192K | Q4_K_XL | q8_0 | 196.608 | 183.611 | 1.803 | 52,5 | 22.097 |
| **256K** | Q4_K_XL | q8_0 | 262.144 | **248.041** | 1.754 | 61,3 | 23.167 |

Catatan: 192K decode 52,5 tok/s **di bawah** ambang 60–80. Itu efek panjang
konteks (183K), bukan cache — MoE cache sudah aktif 11.995 MiB / 57% resident.

---

## Temuan tuning yang menentukan

1. **`--load-mode none` wajib.** Default `auto` (= mmap) membuat expert jatuh ke
   buffer `CPU_Mapped` yang pageable. Terukur **61,3 → 75,8 tok/s** hanya dari
   perubahan ini.
2. **`-ot per_layer_token_embd=CPU`.** Engram 11 GB dipatok ke CPU secara
   eksplisit. Prefill naik dari 5.207 → 7.083 tok/s.
3. **MTP `draft-mtp`, `n-max 2`.** Dengan head MTP lama, depth 3+ dan
   `ngram-mod` sama-sama lebih lambat (ngram-mod: 119 → 101 tok/s, acceptance
   0,81 → 0,52). Head MTP 2026-12-07 membalik kesimpulan depth: n-max 3-4 kini
   lebih cepat - lihat "Update MTP 2026-12-09".
4. **Runtime CUDA 13 dari paket torch Studio.** `ggml-cuda.dll` build ini
   menautkan CUDA 13; toolkit `CUDA\v12.9` di PATH adalah versi mayor yang
   salah. Tanpa direktori torch, server **jatuh ke CPU secara diam-diam** dan
   tetap "terlihat jalan".
5. **`--fit` punya granularitas kasar pada IQ4_XS di 256K.** Terukur hanya
   2.054 MiB di GPU + 17.501 MiB ke host. `-ngl 99` memaksa 19.222 MiB penuh.
   Kebalikannya juga terjadi: Q4_K_XL di 192K justru dipaksa **semua ke GPU**
   (23.290 MiB, sisa 88 MiB) sehingga prefill 68,9 tok/s. Penawarnya `--cpu-moe`.
6. **`--kv-unified` mengubah arti `--parallel`.** Pool 149.248 dipakai bersama;
   satu request sudah bisa memakai seluruh pool. Asumsi "4 slot → 37K per
   request" tidak berlaku untuk satu request — dibuktikan oleh request 120.036
   token yang lolos tanpa restart.
7. **`ubatch` menentukan hidup-matinya prefill IQ4_XS.** Di 128K, `ubatch 2048`
   menyisakan ~300 MiB VRAM dan prefill jatuh ke 2.390 tok/s; `ubatch 1024`
   menyisakan ~1,9 GB dan prefill **7.101 tok/s**. Untuk Q4_K_XL justru
   sebaliknya, karena expert-nya di host.
8. **`--cpu-moe` + `--moe-cache-mib auto` menghasilkan cache NOL.** Terukur
   hanya 7.096 MiB terpakai, **13.902 MiB VRAM menganggur**, dan tidak ada baris
   "MoE cache size" di log; decode 54,7 tok/s. Dengan `--moe-cache-mib`
   eksplisit → cache 11.995 MiB (57% expert resident), dan pada 128K decode
   naik **43,4 → 89,1 tok/s**.

---

## Kegagalan yang dilaporkan, bukan dipaksakan

### 256K — kesimpulan awal saya salah, dan sudah dikoreksi

Percobaan pertama dengan **IQ4_XS** memang runtuh: muat (23.683 MiB) tetapi
sisa hanya ~456 MiB dan prefill jatuh ke 277–320 tok/s sejak awal.

Penyebabnya bukan 256K-nya, melainkan penempatan. Dengan **Q4_K_XL +
`--cpu-moe` + MoE cache eksplisit**, 256K berjalan:

| Konfigurasi | Prompt terisi | Prefill | Decode | VRAM |
|---|---|---|---|---|
| IQ4_XS, `--fit` (percobaan awal) | 147.456 (0,61) | **277–320** | — | 23.683 |
| **Q4_K_XL, `--cpu-moe`, cache 11 GB** | **248.041** | **1.754** | **61,3** | 23.167 |

### 512K

KV q8_0 saja 7,68 GB, menyisakan ~10 GB untuk expert dari 20,9 GB → hanya ~45%
resident. Ditambah panduan Qwen sendiri membatasi reasoning 262K + jawaban 131K,
512K berada **di luar desain model**. Dipertahankan sebagai skrip uji kelayakan.

---

## Artefak

| File | Isi |
|---|---|
| `run-speed.ps1` | profil kecepatan (IQ4_XS 128K, MTP) |
| `run-balanced.ps1` | profil seimbang (IQ4_XS 256K, MTP) |
| `run-quality.ps1` | profil kualitas (Q4_K_XL 128K, f16 KV) |
| `run-128k.ps1` / `run-256k.ps1` / `run-512k-feasibility.ps1` | profil sesuai brief awal |
| `scripts/launch-profile.ps1` | mesin peluncur; cetak perintah, cek port, cek CUDA |
| `scripts/bench.py` + `bench.ps1` | benchmark throughput + sampler VRAM/RAM |
| `scripts/real-test.py` + `real-test-order.py` | uji retrieval & urutan lewat chat API |
| `scripts/sample-resources.ps1` | sampler VRAM/RAM |
| `scripts/gguf_meta.py` | pembaca metadata GGUF |
| `scripts/estimate.py` | kalkulator anggaran VRAM |
| `scripts/aggregate.py` | rekap hasil ke tabel |
| `llama-server-help.txt`, `model-meta.json` | bukti mentah |
| `PROFILES.md` | ringkasan tiga profil |
| `results/`, `logs/` | JSON hasil dan log server |

Semua skrip peluncur **dry-run default**; `-Run` untuk eksekusi.

---

## Catatan tentang Strata

Strata (**`Niko1221/Strata`**, MIT, 51k stars) nyata dan sudah terpasang di
mesin ini, tetapi versinya **0.2.10** dengan hanya engine DeepSeek — Qwen4 baru
masuk sejak **0.2.26** dengan engine `strata-q4-lite`.

Yang sudah dilakukan:

| Langkah | Hasil |
|---|---|
| Terminal 0.2.10 → **0.2.27** | terpasang, checksum + signature feed lolos |
| Engine `q4_lite` **0.1.74** (cuda13) | terpasang, 931 MB |
| Verifikasi SHA-256 shard 1 & 2 | **lolos** (24,72 GB + 11,52 GB) |
| `qwen4_split_gguf.py` | `trunk40.gguf`, 1.021 tensor, trunk 40 (+1 MTP dikecualikan), **23,0 GB** |
| `iq_pack.py` | pack di `C:\StrataModels\packs\qwen4-35b-a3b-ud-q4_k_xl` |
| Model terdaftar | `qwen4-35b-a3b-ud-q4_k_xl  present` |

Sumber Strata mengonfirmasi dua hal yang juga saya ukur sendiri: shard 2
(engram) byte-identik antar quant, dan `UD-IQ4_XS` diberi catatan "faster, fits
fully on a 24 GB card".

**Koreksi penting:** sidecar `MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf` (1,95 GB) sudah
**tidak dipakai lagi** oleh 0.2.27 — Strata membangun `mtp-rt` sendiri (~923 MiB)
lewat `mtp_fetch → mtp_pack → mtp_rt`. Saya sempat mengunduh file 1,914 MB itu
(hash `397B01D2…` cocok dengan tabel, jadi asli), tetapi file itu **tidak
terpakai** dan bisa dihapus dari `qwen4-a3b-bench\strata-mtp\`.

### Hasil Strata - matriks terukur

Semua angka di bawah memakai metode yang **divalidasi silang ke log engine**
(`answering: ... tok/s`), bukan hanya saling percaya antar-skrip. Dua kesalahan
metodologi sebelumnya saya buang:

- decode dari selisih dua panjang output tercemar variasi prefill yang
  besarnya sebanding dengan durasi decode itu sendiri;
- "token pertama" dihitung dari `content`, padahal dengan thinking aktif token
  pertama adalah `reasoning_content`, sehingga yang terukur justru akhir fase
  berpikir.

Metode yang dipakai: prefill = `prompt_tokens / waktu token pertama (jenis apa
pun)`; decode = `(completion_tokens - 1) / (total - waktu token pertama)`.

| Build | Ctx | KV | MTP | Prompt | Prefill | Decode | VRAM |
|---|---|---|---|---|---|---|---|
| UD-IQ4_XS | 131.072 | int8 | off | 119.928 | 7.176 | 241,3 | 22.023 |
| **UD-IQ4_XS** | **131.072** | **int8** | **on** | 119.928 | 7.176 | **250,4** | 22.036 |
| UD-IQ4_XS | 131.072 | fp16 | on | 119.927 | 5.717 | 230,7 | 22.075 |
| UD-Q4_K_XL | 131.072 | int8 | on | 119.927 | 6.597 | 209,4 | 22.099 |
| UD-IQ4_XS | 262.144 | int8 | off | 233.815 | 6.744 | 209,0 | 22.098 |
| UD-IQ4_XS | 262.144 | int8 | on | 233.815 | 6.762 | 212,2 | 22.116 |
| **UD-IQ4_XS** | **262.144** | **q4_0** | **on** | 233.815 | 6.287 | **242,3** | 22.131 |

Empat hal yang bertentangan dengan dugaan awal:

1. **MTP hanya +3,8% di 128K dan +1,5% di 256K**, jauh dari klaim ~1,3x.
   Expert cache Strata sudah 99,8-99,9% hit, jadi forward pass bukan lagi
   bottleneck yang bisa ditolong drafter. (Head MTP 2026-12-07 mengubah ini:
   128K MTP-on kini 262,2 vs 188,4 MTP-off - lihat "Update MTP 2026-12-09".)
2. **KV fp16 lebih lambat daripada int8** (5.717 vs 7.176 prefill; 230,7 vs
   250,4 decode). Cache yang lebih besar mengambil ruang expert cache dan
   bandwidth.
3. **q4_0 KV di 256K justru konfigurasi tercepat** (242,3 tok/s, +14% dari
   int8), karena KV lebih kecil menyisakan lebih banyak ruang expert.
4. **Q4_K_XL tetap layak di 128K** (6.597 / 209,4) karena expert cache menyerap
   spill, berbeda jauh dari load mmap biasa yang runtuh.

Run config yang benar-benar dipakai engine terlihat di
`%LOCALAPPDATA%\Strata\procs\<pid>.json`, dan mengonfirmasi MTP memakai
`--spec 3 --spec-min-p 0.5` (bukan 2 seperti anjuran Unsloth untuk llama.cpp).

### Strata vs llama.cpp, per quant

| Quant | Engine | Prompt | Prefill | Decode | Rasio prefill/decode |
|---|---|---|---|---|---|
| UD-IQ4_XS | llama.cpp b12966 (MTP) | 110.056 | 7.083 | 145,0 | - |
| UD-IQ4_XS | **Strata** (MTP) | 119.928 | **7.176** | **250,4** | **1,01x / 1,73x** |
| UD-Q4_K_XL | llama.cpp b12966 | 120.036 | 2.235 | 86,6 | - |
| UD-Q4_K_XL | **Strata** (MTP) | 119.927 | **6.597** | **209,4** | **2,95x / 2,42x** |

Kesimpulan yang lebih jujur daripada sebelumnya: pada **IQ4_XS prefill-nya
setara** (7.176 vs 7.083) dan Strata menang di decode (1,7x). Keunggulan besar
Strata muncul pada **Q4_K_XL**, di mana llama.cpp harus men-stream ~20 GB expert
lewat PCIe sementara Strata menahan 99,9% di cache.

### Update MTP 2026-12-09 (revisi `252c8a4e`)

Unsloth merilis ulang head MTP pada 2026-12-07. Head itu di-graft ke
`UD-IQ4_XS` dan `UD-Q4_K_XL` shard 1 dengan `MTP/graft_mtp.py` resmi; sha256
hasilnya cocok dengan Hugging Face (`9ac1d6d2…`, `df7f699d…`). `mtp-rt` Strata
sudah dibangun ulang 2026-12-08.

Diukur ulang 2026-12-09, prompt builder sama, 368 token output:

| Engine | Arm | Decode | Acceptance per posisi |
|---|---|---|---|
| llama.cpp 32K | MTP off | 146,0 | - |
| llama.cpp 32K | MTP lama, n-max 2 | 231,1 | 0,897 (1,000 / 0,794) |
| llama.cpp 32K | MTP baru standalone, n-max 2 | 243,1 | 0,992 (1,000 / 0,984) |
| llama.cpp 32K | MTP baru hasil graft, n-max 2 | 244,0 | 0,988 (1,000 / 0,976) |
| llama.cpp 32K | MTP baru hasil graft, n-max 3 | 277,2 | 0,982 (0,989 / 0,978 / 0,978) |
| llama.cpp 32K | MTP baru hasil graft, n-max 4 | **286,8** | 0,920 (1,000 / 0,962 / 0,886 / 0,797) |
| llama.cpp 128K | MTP baru hasil graft, n-max 2 | 212,0 | 0,901 (0,939 / 0,863) |
| llama.cpp 128K | MTP baru hasil graft, n-max 3 | 251,6 | 0,986 (1,000 / 0,978 / 0,968) |
| llama.cpp 128K | MTP baru hasil graft, n-max 4 | 260,2 | 0,990 (1,000 / 0,986 / 0,986 / 0,986) |
| llama.cpp 32K | Q4_K_XL setelah graft, n-max 3 | 167,5 | 1,000 (1,000 / 1,000 / 0,989) |
| Strata 128K | MTP off | 188,4 | - |
| Strata 128K | MTP baru | **262,2** | - |

Konsekuensinya: klaim lama "MTP hanya +3,8%" dan "depth 3+ lebih lambat"
berlaku untuk head lama. Dengan head baru, acceptance posisi draft ke-2
melesat **0,794 → 0,984**, dan n-max 3-4 justru lebih cepat (243 → 277 → 287
tok/s). Strata 128K MTP-on: 250,9 → 262,2. Angka tetap satu sampel 368 token
pada temperature 1.0; selisih di bawah ~5% jangan dianggap pasti. Di 128K
kurvanya sama: 212,0 (n2) → 251,6 (n3) → 260,2 (n4) dengan VRAM puncak
identik, jadi `run-speed.ps1` kini memakai n-max 3. `UD-Q4_K_XL` yang sudah
di-graft mencapai acceptance 1,000 pada n-max 3 (32K, `--cpu-moe` + cache
expert 12 GB; 2.348 / 167,5 tok/s) - tanpa layout dipaksa file yang sama
runtuh ke 100,4 / 27,0.

**Kenapa Strata lebih cepat.** Telemetri server Strata sendiri menjawabnya:
`expert cache 99,8-99,9% hit` pada setiap run, sementara llama.cpp dengan
`--moe-cache-mib auto` hanya menahan sebagian expert dan membaca sisanya lewat
PCIe tiap token.

**Jebakan yang ditemukan.** Dengan `max_tokens` kecil, Qwen4 bisa menghabiskan
seluruh kuota untuk *thinking* dan tidak sempat menjawab:
`the reply reached max tokens while still thinking, so it has no answer`.
Strata menyarankan `reasoning_budget_tokens` (per-request atau di
`strata-<model>.json`) agar tersisa ruang untuk jawaban. Untuk pengukuran
throughput ini tidak berpengaruh, tetapi untuk pemakaian nyata ini penting.

---

## Update 2026-12-08 - MTP Dec 7 dan pack Basalt RadixArk

**Strata (MTP Q8_0 Dec 7 vs Dec 5).** Prompt identik ~119,9K token (128K) atau
~233,8K (256K), 6 run per arm, spec 3, kv int8. Q4_K_XL: 227,6 -> 241,5 tok/s
(+6,1%) di 128K dan 205,1 -> 219,9 (+7,2%) di 256K; IQ4_XS:
227,0 -> 256,6 tok/s (+13,0% termasuk satu stall; +6,6% tanpa stall) di 128K dan
219,1 -> 249,0 (+13,6%) di 256K. Prefill dan VRAM MTP tidak berubah
(928 -> 926 MiB). Acceptance rate turun karena drafter baru menerima rantai lebih
panjang (proposal per request naik 190 -> 217/282 di 128K).

**Basalt (pack RadixArk NVFP4).** Checkpoint RadixArk NVFP4 dikonversi ke pack
`.basalt` 42,26 GiB (vision + MTP dari checkpoint, tanpa DFlash2). Tanpa drafting
kedua pack identik (164,3 tok/s), tetapi MTP pack baru mencapai 263,3 tok/s vs
196,3 tok/s DFlash2 pack lama (+34%) di 128K, dan 200,2 -> 214,2 tok/s (+7,0%)
di 256K. Tabel kualitas Basalt: KLD 0,0196 vs 0,0230,
top-1 95,69% vs 95,19%. Aider smoke: pack lama 3/5, RadixArk 4/5 (set task berbeda,
bukan paired).

**Matriks 2026-12-07 (smoke).** Overall 8% (Basalt) vs 22% (Strata); aider 20% vs
80%, gpqa 20% vs 30%, arc_agi 40% vs 40%, hle/swe 0. Aider satu-satunya sel dengan
gap besar dan n=5 (Fisher p~0,21), jadi sinyal, bukan bukti.

Detail: `MTP-AND-BASALT-2026-12-08.md`; data: `results/mtp-ab-*`,
`results/basalt-ab-*`, `results/aider-*`, `results/benchmark-matrix-2026-12-07.csv`.
