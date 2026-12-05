# Qwen4-35B-A3B di RTX 4090 24 GB — audit, tuning, dan benchmark lokal

> **English:** A reproducible audit, memory analysis and benchmark of
> Qwen4-35B-A3B (hybrid SSM + sparse-attention MoE) on a single 24 GB RTX 4090,
> comparing llama.cpp b12966 against the Strata `q4-lite` engine, with measured
> KV-cache geometry, context limits, and ready-to-run Windows launcher profiles.

Semua angka di dokumen ini **diukur di mesin ini**, bukan disalin dari vendor.
Yang tidak bisa saya buktikan, saya tandai eksplisit sebagai belum diuji.

---

## TL;DR

| Target | Hasil |
|---|---|
| 128K stabil tanpa OOM | **Lulus** — 120.042 token terisi, `truncated=0`, 4/4 uji retrieval benar |
| 256K | **Lulus dengan penempatan yang benar** — 248.041 token (llama.cpp), 233.814 token (Strata, benar saat diuji) |
| 512K | **Tidak disarankan** — di luar desain Qwen (reasoning ≤262K + jawaban ≤131K) |
| Tercepat yang terukur | **prefill 7.538 tok/s**, **decode 250,4 tok/s** (Strata, IQ4_XS) |

**Temuan terpenting:** di 24 GB, untuk ≤128K quant yang benar adalah
**UD-IQ4_XS** (19,2 GB bobot penuh di VRAM). Untuk ≥192K, **Q4_K_XL dengan
`--cpu-moe`** (expert di host + MoE cache) atau **Strata IQ4_XS** yang overhead
VRAM-nya lebih rendah.

---

## Mesin dan perangkat lunak

| Item | Nilai |
|---|---|
| GPU | RTX 4090, 24.563 MiB, driver 616.92 |
| CPU | Intel i9-13900K, 24C/32T (8 P-core + 16 E-core) |
| RAM | 128 GB |
| OS | Windows 11 Pro Education, build 26200 |
| Engine A | llama.cpp **build 12966** (`8c5da94e7`, "Compiled by the Unsloth team") |
| Engine B | Strata **0.2.27** / engine `strata-q4-lite` **0.1.74** (cuda13) |

Model: `unsloth/Qwen4-35B-A3B-GGUF`, revisi `85a51187…`

| File | Ukuran |
|---|---|
| `UD-Q4_K_XL` shard 1 + 2 | 23,02 + 10,73 = **33,75 GiB** |
| `UD-IQ4_XS` shard 1 + 2 | 19,11 + 10,73 = **29,84 GiB** |
| `mmproj-F16.gguf` | 0,84 GiB |

Shard 2 (tabel engram/PLE) **byte-identik di semua quant** — dikonfirmasi dua
sumber independen: hash blob di cache Hugging Face, dan kode sumber Strata
(`qwen4_family.py`).

---

## Arsitektur: kenapa KV-nya kecil

Ini **bukan** transformer biasa. `qwen4exp` = 41 blok, hanya **10 layer full
attention** (Qwen Sparse Attention, indexer `top_k 2048`) + 30 layer Gated
DeltaNet (state tetap) + 1 layer MTP.

| Parameter | Nilai |
|---|---|
| context_length | 1.048.576 |
| embedding / heads / KV heads | 2.048 / 16 / **2** |
| key / value length | 256 / 256 |
| expert | 256 total, 8 aktif, FF 512 |
| engram (PLE) | ~11 GB, selalu di host |

Biaya KV per token:

```
utama   = 10 layer × 2 KV head × (256 + 256) × 2 B = 20,0 KiB/token  [f16]
indexer = 5,0 KiB/token                            [f16]
total   = 25,0 KiB/token
```

Cek silang: 149.248 × 20,0 KiB = **2.915 MiB**, persis buffer yang dilaporkan
llama-server. Model hitungannya tervalidasi, bukan asumsi.

| Konteks | f16 | q8_0 | q4_0 |
|---|---|---|---|
| 128K | 3,20 GiB | 1,92 GiB | 1,28 GiB |
| 256K | 6,40 GiB | 3,84 GiB | 2,56 GiB |
| 512K | 12,80 GiB | 7,68 GiB | 5,12 GiB |

---

## Tabel benchmark

Protokol: prompt sintetis berstruktur (prosa + Python/TypeScript/C++ + JSON +
CSV), **nonce unik di baris pertama**, `cache_prompt=false` sehingga angka
prefill adalah prefill sungguhan. `ignore_eos=true` agar seluruh jendela decode
terukur. Satu server pada satu waktu.

### llama.cpp — kurva konteks (Q4_K_XL, config Studio, f16 KV)

| Prompt terisi | Prefill tok/s | Decode tok/s | Peak VRAM |
|---|---|---|---|
| 2.000 | 2.189 | 101,7 | 23.746 |
| 7.964 | 2.315 | 101,4 | 23.746 |
| 32.000 | 2.395 | 95,8 | 23.746 |
| 63.832 | 2.334 | 88,8 | 23.830 |
| 120.036 | 2.235 | 86,6 | 23.834 |

Prefill praktis **datar** — indexer sparse + 30 layer recurrent.

### llama.cpp — perbandingan konfigurasi pada ~120K

| Konfigurasi | Prefill | Decode | Catatan |
|---|---|---|---|
| Q4_K_XL, f16, ub 2048, tanpa MTP | 1.879 | 75,8 | `load-mode none` |
| Q4_K_XL, q8_0, ub 1024, MTP | 1.036 | 77,1 | MTP tak menolong |
| IQ4_XS, q8_0, ub 1024, MTP | 5.207 | 119,0 | acceptance 0,808 |
| IQ4_XS + MTP + `ngram-mod` | 5.228 | 101,5 | **lebih buruk** |
| **IQ4_XS + MTP + `-ot` engram** | **7.083** | **145,0** | chat API asli |

### Strata — `strata-q4-lite` 0.1.74

Metode: prefill = `prompt_tokens / waktu token pertama (jenis apa pun)`;
decode = `(completion_tokens - 1) / (total - waktu token pertama)`, tervalidasi
silang ke log engine (`answering: … tok/s`). Dua metode sebelumnya salah dan
sudah dibuang: selisih dua panjang output (tercemar variasi prefill), dan
"token pertama" dari `content` (padahal dengan thinking token pertama adalah
`reasoning_content`).

| Build | Ctx | KV | MTP | Prompt | Prefill | Decode | VRAM |
|---|---|---|---|---|---|---|---|
| UD-IQ4_XS | 131.072 | int8 | off | 119.928 | 7.176 | 241,3 | 22.023 |
| **UD-IQ4_XS** | **131.072** | **int8** | **on** | 119.928 | 7.176 | **250,4** | 22.036 |
| UD-IQ4_XS | 131.072 | fp16 | on | 119.927 | 5.717 | 230,7 | 22.075 |
| UD-Q4_K_XL | 131.072 | int8 | on | 119.927 | 6.597 | 209,4 | 22.099 |
| UD-IQ4_XS | 262.144 | int8 | off | 233.815 | 6.744 | 209,0 | 22.098 |
| UD-IQ4_XS | 262.144 | int8 | on | 233.815 | 6.762 | 212,2 | 22.116 |
| **UD-IQ4_XS** | **262.144** | **q4_0** | **on** | 233.815 | 6.287 | **242,3** | 22.131 |

Penyebab Strata lebih cepat, dari telemetri servernya sendiri:
**`expert cache 99,8–99,9% hit`**.

Tiga hasil yang bertentangan dengan dugaan: **MTP cuma +3,8%** di 128K,
**KV fp16 lebih lambat daripada int8**, dan **q4_0 KV di 256K justru tercepat**
(+14% dari int8) karena KV lebih kecil menyisakan ruang expert lebih banyak.

### Uji nyata (bukan sekadar throughput)

Dokumen teknis panjang, 4 fakta ditanam di posisi 5% / 30% / 62% / 93%, dijawab
lewat `/v1/chat/completions` dengan thinking aktif.

| Uji | Prompt | Hasil | Prefill | Decode | Wall |
|---|---|---|---|---|---|
| Retrieval 4 fakta | 110.056 | **4/4 benar** | 7.083 | 145,0 | 16,2 s |
| Urutan kemunculan | 85.717 | **4/4 benar & berurutan** | 7.597 | 165,2 | 13,3 s |

### Preset codebase (64K – 256K)

| Preset | Engine | Quant | Ctx | Prompt terisi | Prefill tok/s | Decode tok/s | Peak VRAM |
|---|---|---|---|---|---|---|---|
| 64K | llama.cpp | IQ4_XS q8_0 | 65.536 | 56.164 | **7.538** | **202,5** | 21.947 |
| 96K | llama.cpp | IQ4_XS q8_0 | 98.304 | 88.231 | 7.387 | 136,6 | 22.743 |
| 128K | llama.cpp | IQ4_XS q8_0 | 131.072 | 120.042 | 7.101 | 126,1 | 23.555 |
| 128K quality | llama.cpp | Q4_K_XL f16 | 131.072 | 120.042 | 1.853 | 89,1 | 22.767 |
| 192K | llama.cpp | Q4_K_XL q8_0 | 196.608 | 183.611 | 1.803 | 52,5 | 22.097 |
| **256K quality** | llama.cpp | Q4_K_XL q8_0 | 262.144 | **248.041** | 1.754 | 61,3 | 23.167 |
| **256K speed** | **Strata** | IQ4_XS int8 | 262.144 | 233.815 | **6.762** | **212,2** | 22.116 |

Catatan jujur:

* **192K decode 52,5 tok/s di bawah ambang 60–80.** Itu efek panjang konteks,
  bukan cache — MoE cache sudah aktif (11.995 MiB, 57% expert resident).
* **256K justru bisa**, meski kesimpulan awal saya menyebut gagal. Yang gagal
  adalah penempatan IQ4_XS lewat `--fit`, bukan 256K-nya. Dengan Q4_K_XL +
  `--cpu-moe` + cache eksplisit, 248.041 token berjalan; dengan Strata IQ4_XS,
  233.814 token berjalan 3,6× lebih cepat di prefill.
* Strata 256K diverifikasi benar: retrieval `ap-southeast-3` dari 233.810 token.


---

## Temuan tuning

1. **`--load-mode none` wajib.** Default `auto` (= mmap) membuat expert jatuh ke
   buffer `CPU_Mapped` yang pageable. Terukur **61,3 → 75,8 tok/s**.
2. **`-ot per_layer_token_embd=CPU`.** Engram 11 GB dipatok ke CPU. Prefill
   5.207 → 7.083 tok/s.
3. **MTP `draft-mtp` saja, `n-max 2`.** depth 3+ dan `ngram-mod` lebih lambat
   (ngram-mod: 119 → 101 tok/s, acceptance 0,81 → 0,52).
4. **Runtime CUDA 13 dari paket torch Studio.** `ggml-cuda.dll` build ini
   menautkan CUDA 13; toolkit `CUDA\v12.9` di PATH salah versi mayor. Tanpa
   direktori torch, server **jatuh ke CPU secara diam-diam** dan tetap terlihat
   "jalan".
5. **`--fit` memilih penempatan yang buruk.** Dua arah kegagalannya:
   - IQ4_XS di 256K → hanya 2.054 MiB di GPU, 17.501 MiB ke host (under-fill).
   - Q4_K_XL di 192K → 23.290 MiB di GPU, 88 MiB sisa (over-fill), prefill 68,9 tok/s.
   Perbaikannya: `-ngl 99` untuk IQ4_XS, `--cpu-moe` untuk Q4_K_XL.
6. **`ubatch` menentukan hidup-matinya prefill IQ4_XS.** Di 128K, `ubatch 2048`
   menyisakan ~300 MiB VRAM dan prefill jatuh ke 2.390 tok/s; `ubatch 1024`
   menyisakan ~1,9 GB dan prefill 7.083 tok/s. Untuk Q4_K_XL justru sebaliknya.
7. **`--kv-unified` mengubah arti `--parallel`.** Pool 149.248 dipakai bersama;
   satu request sudah bisa memakai seluruh pool. Asumsi "4 slot → 37K per
   request" **tidak berlaku** — dibuktikan request 120.036 token yang lolos.

---

## Yang gagal, dan tidak saya paksakan

### 256K
Muat (model 19.222 + KV 3.400 + draft 640 + compute 1.590 = 23.683 MiB dari
24.563), tetapi sisa ~456 MiB dan **prefill 277–320 tok/s sejak awal** — cliff,
bukan degradasi bertahap.

### 512K
KV q8_0 saja 7,68 GB, menyisakan ~10 GB untuk expert dari 20,9 GB → ~45%
resident. Ditambah panduan Qwen (reasoning ≤262K + jawaban ≤131K), 512K berada
**di luar desain model**. Dipertahankan hanya sebagai skrip uji kelayakan.

---

## Config siap pakai

Lihat **[PROFILES.md](PROFILES.md)**. Ringkasnya:

| Kebutuhan | Perintah |
|---|---|
| Chat cepat | `.\strata-speed.ps1 -Run` |
| Konteks 256K | `.\strata-balanced.ps1 -Run` |
| Kualitas maksimal | `.\strata-quality.ps1 -Run` |
| Baca codebase 64–256K | `.\run-codebase.ps1 -Kb 128 -Run` |
| llama.cpp harian 128K | `.\run-speed.ps1 -Run` |

Semua skrip **dry-run default**: mencetak perintah lalu keluar. `-Run` untuk
eksekusi. Semuanya menolak start kalau port sudah dipakai.

---

## Struktur repo

```
README.md              dokumen ini
REPORT.md              audit lengkap (lingkungan, flag, memori, temuan)
PROFILES.md            panduan konfigurasi per kebutuhan
run-*.ps1              profil llama.cpp + codebase
strata-*.ps1           profil Strata
scripts/
  launch-profile.ps1   mesin peluncur llama.cpp (cetak perintah, cek port, cek CUDA)
  strata-profile.ps1   mesin peluncur Strata
  bench.py             benchmark throughput (llama.cpp)
  bench-strata.py      benchmark throughput (Strata, streaming + differencing)
  real-test.py         uji retrieval lewat chat API
  real-test-order.py   uji urutan kemunculan
  test-presets.ps1     driver semua preset, berurutan
  sample-resources.ps1 sampler VRAM/RAM
  gguf_meta.py         pembaca metadata GGUF
  estimate.py          kalkulator anggaran VRAM
  aggregate.py         rekap hasil ke tabel
results/               JSON hasil mentah tiap run
llama-server-help.txt  `--help` yang benar-benar terpasang
model-meta.json        metadata GGUF hasil parsing
```

---

## Cara reproduksi

1. Pasang model `unsloth/Qwen4-35B-A3B-GGUF` (UD-Q4_K_XL dan UD-IQ4_XS).
2. `.\scripts\new-api-key.ps1` untuk membuat `api-key.txt`.
3. Pastikan tidak ada server lain memakai VRAM.
4. Jalankan `.\scripts\test-presets.ps1` untuk seluruh matriks.
5. `.\scripts\aggregate.py` untuk merekap `results/*.json` jadi tabel.

---

## Belum diuji

Saya sebut apa adanya supaya tidak dikira sudah terbukti:

- **MTP di Strata.** Semua preset memakai `--mtp on`, tetapi build `mtp-rt`
  (~0,9 GB) belum dijalankan; angka Strata di tabel adalah **batas bawah**.
- **UD-IQ3_XXS.** Bisa menambah ~2 GB headroom untuk 192–256K, tetapi butuh
  unduhan ~16 GiB dan menurunkan kualitas (KLD 0,0760 vs 0,0532). Belum diuji.
- **512K**, di engine mana pun.
- **Vision.** Semua uji text-only (`--vision no`); `mmproj` tidak diaktifkan.
- **Kualitas jawaban pada 256K** hanya diuji satu kali retrieval, bukan
  benchmark kualitas penuh.
