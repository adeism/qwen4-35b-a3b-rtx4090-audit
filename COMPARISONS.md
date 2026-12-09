# Tabel perbandingan

Ringkasan silang-baca dari angka yang sudah terukur di mesin ini (RTX 4090 24 GB,
lihat `README.md` / `REPORT.md` untuk konteks lengkap). Format sel: **prefill /
decode tok/s** dan VRAM bila ada. Baris satu-sampel (368 token output) ditandai.

Sumber mentah: `results/`. Diperbarui 2026-12-09 (setelah update MTP `252c8a4e`).

---

## 1. UD-IQ4_XS vs UD-Q4_K_XL

| | UD-IQ4_XS | UD-Q4_K_XL |
|---|---|---|
| Ukuran GGUF | 29,84 GiB | 33,75 GiB |
| Muat penuh di 24 GB | **ya**, semua bobot resident | tidak, expert spill ke host |
| Chat template / tokenizer | sama | sama |

**Strata q4-lite 0.1.74, vision on, int8 KV, MTP on:**

| Ctx | UD-IQ4_XS | UD-Q4_K_XL |
|---|---|---|
| 131.072 | **7.242 / 250,9** / 21.934 MiB ¹ | 7.117 / 216,4 / 22.856 MiB |
| 262.144 | **6.562 / 227,0** / 22.132 MiB | 6.512 / 186,8 / 22.854 MiB |

¹ retest 2026-12-09 dengan MTP baru: 7.029 / **262,2** / 21.964 MiB.

**llama.cpp b13029:**

| Ctx | UD-IQ4_XS | UD-Q4_K_XL |
|---|---|---|
| ~110-120K | **7.083 / 145,0** (+MTP) | 2.235 / 86,6 |
| 128K | **7.101 / 126,1** (tanpa MTP, codebase) | 1.853 / 89,1 (f16 KV) |
| 192K | - | 1.803 / 52,5 |
| 256K | - | 1.754 / 61,3 |

**Bacaan:** IQ4_XS menang decode 1,2-2,5x dan menang prefill besar di
llama.cpp (4x), karena Q4_K_XL harus men-stream ~20 GB expert lewat PCIe.
Q4_K_XL masuk akal hanya bila kualitas tambahannya dibutuhkan, atau di Strata
yang expert cache-nya menyerap spill. Di Strata selisih decode 128K hanya
~15%, di llama.cpp ~40-70%.

---

## 2. Strata vs Basalt

Basalt-RTX40 v0.3.3 (NVFP4 `.basalt` pack 42,3 GiB, bukan GGUF), thinking off,
prompt dan 368 token output yang sama. **Bukan perbandingan engine murni**:
engine dan quant berbeda sekaligus.

| Ctx | Strata IQ4_XS | Strata Q4_K_XL | Basalt NVFP4 |
|---|---|---|---|
| 32K | 7.154 / 254,3 | - | **8.555** / 200,0 |
| 120K | 7.242 / 250,9 | 7.117 / 216,4 | **10.481** / 183,9 |
| 233K | 6.562 / **227,0** | 6.512 / 186,8 | 10.392 / 155,9 |

**Bacaan:** Basalt unggul prefill 47-59%, Strata unggul decode 15-45%. Di 233K
Basalt membaca prompt 22,3 s vs Strata ~35 s, tapi Strata menulis 227 tok/s vs
156. Kualitas enam soal sama: 4/6 thinking off, 6/6 thinking on.

> Basalt dihentikan 2026-12-09 untuk tes MTP. Nyalakan lagi dengan
> `D:\basalt-rtx40\run-basalt.ps1`.

---

## 3. MTP vs DFlash

`--spec-type` di build 13029 menerima: `draft-simple, draft-eagle3, draft-mtp,
draft-dflash, draft-dspark, draft-dflash2, draft-lilicorr, ngram-simple,
ngram-map-k, ngram-map-k4v, ngram-mod, ngram-cache`.

| Spec type | Dukungan binary | Data terukur di repo |
|---|---|---|
| `draft-mtp` | ya | **ada** - lihat tabel di README "MTP update" |
| `draft-dflash` | ya (nama flag) | **belum** - tidak ada draft head dflash untuk Qwen4 |
| `draft-dspark`, `draft-eagle3`, `draft-lilicorr` | ya (nama flag) | belum - butuh draft model khusus |
| `ngram-mod` / `ngram-simple` | ya | dengan MTP lama: 119 → 101 tok/s (lebih buruk) |

**Status MTP (head baru):**

| Konfigurasi | n-max 2 | n-max 3 | n-max 4 |
|---|---|---|---|
| 32K decode | 243,1 | 277,2 | **286,8** |
| 32K acceptance (posisi terakhir) | 0,984 | 0,978 | 0,886 |
| 128K decode | 212,0 | 251,6 | **260,2** |
| 128K acceptance | 0,901 | 0,986 | 0,990 |

Q4_K_XL setelah graft (32K, `--cpu-moe`, cache expert 12 GB, n-max 3):
2.348 / 167,5 tok/s, acceptance 1,000.

**Head-to-head 128K, MTP baru** (prompt builder berbeda antar engine, 368
token output - rasio bukan perbandingan murni):

| Engine | Prefill | Decode |
|---|---|---|
| llama.cpp n-max 2 | 7.227 | 212,0 |
| llama.cpp n-max 3 | 7.215 | 251,6 |
| llama.cpp n-max 4 | 7.276 | 260,2 |
| Strata (MTP on) | 7.029 | **262,2** |
| Strata (MTP off) | 7.032 | 188,4 |

**MTP vs DFlash belum bisa disimpulkan:** binary mendukung `draft-dflash`,
tetapi Qwen4-35B-A3B tidak punya file draft head dflash. Percobaan yang bisa
dilakukan nanti: jalankan `--spec-type draft-dflash` dengan `-md` head MTP yang
ada. Kalau server menolak saat load, itu bukti tidak kompatibel; kalau jalan,
benchmark dengan prompt yang sama.

---

## 4. Backlog ide pengujian

Perkiraan waktu termasuk load model per arm.

| # | Ide | Kenapa | Waktu | Prioritas |
|---|---|---|---|---|
| 1 | n-max 2/3/4 di 128K, IQ4_XS | preset 128K masih n-max 2; di 32K depth 3-4 jauh lebih cepat, tapi VRAM 128K ketat | ~15 mnt | ✅ selesai |
| 2 | Benchmark Q4_K_XL setelah graft MTP | sudah di-graft + hash cocok, belum diuji | ~5 mnt | ✅ selesai |
| 3 | Strata vs llama.cpp head-to-head dengan MTP baru, prompt sama, 128K | sekarang kedua engine memakai head yang sama, perbandingan inti audit menjadi adil | ~15 mnt | ✅ selesai |
| 4 | Trial `--spec-type draft-dflash` dengan head MTP | murah; kemungkinan besar ditolak, tapi menghapus tanda tanya | ~5 mnt | P2 |
| 5 | `ngram-mod` di atas MTP baru, n-max 3 | hasil "lebih buruk" diukur dengan head lama | ~5 mnt | P2 |
| 6 | Sweep KV Strata (int8/fp16/q4_0) di 128K/256K dengan MTP baru | fp16 dulu lebih lambat; keunggulan q4_0 hilang setelah `--kv-resident` | ~30 mnt | P2 |
| 7 | Head MTP Q4_K (1,58 GB) vs Q8_0 (2,01 GB) | hemat ~0,4 GB VRAM; klaim Unsloth: acceptance sama | ~10 mnt | P2 |
| 8 | Basalt vs Strata vs llama.cpp dengan semua build terbaru | Basalt terakhir diukur 7 Des | ~20 mnt | P3 |
| 9 | A/B reasoning `high`/`xhigh` dengan MTP baru | MTP mempercepat fase thinking; set 6 soal sudah ada | ~20 mnt | P3 |
| 10 | Vision on/off dengan MTP baru | sebelumnya hanya 1-3% (noise) | ~10 mnt | P3 |
| 11 | `--ple q8`, UD-IQ3_XXS, 512K | sisa daftar "Not proven" di README | ~60 mnt | P3 |
