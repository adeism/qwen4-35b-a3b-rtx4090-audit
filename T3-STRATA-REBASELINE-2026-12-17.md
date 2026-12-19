# T3 — Strata 0.2.27/q4-lite 0.1.74 → 0.2.33/main engine 0.1.83, re-baseline 2026-12-17

Strata updated di mesin ini dan matriks 128K/256K diukur ulang dengan metode yang
sama seperti `retest-strata.ps1` (prompt handbook, 368 token output, satu
request per sel). Hasil: **prefill IQ4_XS naik 11–15%, decode turun 4–16%;
Q4_K_XL prefill turun 19–25%; VRAM naik ~0.7–1.4 GB.**

## Update yang dilakukan

| Langkah | Hasil |
|---|---|
| Terminal 0.2.27 → 0.2.33 (installer resmi dari feed `v0.2.33`, checksum + signature ok) | `strata 0.2.33 (build 0.1.83)`; terminal lama tetap ada di `terminal\0.1.74.2` |
| `strata update --yes` | Engine Qwen4 **0.1.74 → 0.1.83** (533 MB, CUDA 13) + Control 0.1.83; engine 0.1.74 masih terinstal (`strata components use 0.1.74` bisa revert) |
| Backup config 0.2.27 | `logs/configs/backup-strata-0.2.27/` (semua `strata-qwen4-*.json*`) |

### Drift lingkungan yang ditemukan sebelum benchmark (bukan caused by update)

`C:\StrataModels` **sudah tidak ada** di disk sebelum T3 dimulai, padahal kedua
config menunjuk `--pack C:\StrataModels\packs\qwen4-35b-a3b-ud-*` dan
tokenizer di dalamnya. `strata models inspect` memberi `missing_or_invalid`
(4 komponen hilang) bahkan sebelum update. Data pack q4-lite lama tidak
tersisa; `D:\StrataModels` hanya berisi model Qwen3.8. Perbaikannya:

1. **Tokenizer** diambil ulang dari `Qwen/Qwen4-35B-A3B` folder
   `tokenizer-compat/` + `generation_config.json` di root; keempat file
   **cocok persis dengan SHA-256 yang di-pin 0.1.83** (`TOKENIZER_FILES`), lalu
   diekstrak dengan `strata_tokenizer.extract_hf(..., pre='qwen35')`
   → `vocab_size 248,077` → `C:\StrataModels\packs\qwen4-35b-a3b-ud-*\tokenizer\`.
2. **Pack** di-regenerate dengan `iq_pack.py --compat-bf16` (0.1.83) dari trunk
   view yang sudah ada di snapshot HF (`trunk40-UD-IQ4_XS.gguf`, `trunk40.gguf`)
   ke `C:\StrataModels\packs\qwen4-35b-a3b-ud-iq4_xs` dan `...\ud-q4_k_xl`:
   `dense.bin 809,652,736 B`, `index.txt 901 tensor (252 native, 302 compat-bf16)`,
   arena 0.75 GiB; expert-profile, mtp-rt, mmproj-BF16 tetap yang lama.
3. Kedua config dasar di `D:\Github\qwen3.8\Strata\` di-update minimal:
   `cwd` → `terminal\0.1.83`, `vision.exe` → `0.1.83`, argumen lain
   **tidak diubah** (`--kv-resident 65536`, `--vram-reserve-mib 512`,
   `--prefill 4096`, `qwen4_mtp_spec 3`, `vision` on; effort IQ4_XS `off`,
   Q4_K_XL `high`). `strata models inspect` keduanya: **present, 0 issues**.

Script yang diubah untuk T3: `scripts/retest-strata.ps1` (server/engine ke
0.1.83, `cwd` sel, file output ber-tag `results\<Tag>-<cell>.json` agar tidak
menimpa baseline; sekarang meneruskan `--engine-label`), `scripts/bench-strata.py`
(`--engine-label`, default lama dipertahankan).

## Bukti engine yang dipakai

Log server tiap sel (mis. `logs\s128-iq4-int8-mtpon-server.log`) dan engine log
`D:\Github\qwen3.8\Strata\strata-qwen4-*.log`:

```
engine started: ...\components\shapes\q4_lite\engine\0.1.83-windows-x86_64-cuda-cuda13\strata.exe ...
strata serve: prompt 233813 tokens = 0 reused + 233813 read in 43532 ms (5371.0 tok/s),
              368 generated in 2140 ms (171.9 tok/s), drafts accepted 187 of 278, 6 checkpoints
strata serve: decode expert cache hit rate: 95.9% (140865 hits / 146880 lookups)
strata serve: KV streaming: 96.13% of 2372320 block reads hit VRAM, 370.2 MiB read from RAM
strata generate: KV streaming: 65536 of 262144 cells per QSA layer in VRAM, the K/V in 2.58 GiB of pinned RAM
```

MTP aktif (`drafts accepted` 69–72% pada IQ4 int8 on), vision memuat
`strata-vision.exe` 0.1.83 (satu warning awal mengarahkan reader 0.1.74 di
config ke 0.1.83 — sudah diperbaiki di config dasar). `kv-resident 65536`
berarti hanya 65.536 sel pertama per layer QSA di VRAM; sisanya K/V di RAM
(pinned, 2.58 GiB pada 256K).

## Hasil (rata-rata run, tok/s; VRAM = peak `nvidia-smi` sesudah generate)

Baseline = angka repo terakhir untuk sel yang sama (IQ4 128K int8 memakai
retest 2026-12-09; sel lain tabel 2026-12-07, Strata q4-lite 0.1.74).
`t3new` = pass 1, `t3r2` = pass 2; dua sel 256K diulang 3x (`t3r3`, `t3r3b`).

| Cell | Baseline 0.1.74 (p/d) | 0.1.83 mean (p/d) | Δ prefill | Δ decode | VRAM baru |
|---|---|---|---|---|---|
| s128-iq4-int8-mtpoff | 7,032.5 / 188.4 | **8,049.4** / 167.1 | **+14.5%** | −11.3% | 22,429 |
| s128-iq4-int8-mtpon | 7,029.3 / 262.2 | **7,882.2** / 231.8 | **+12.1%** | −11.6% | 23,336 |
| s128-iq4-fp16-mtpon | 5,551.5 / 243.9 | 5,364.4 / 203.9 | −3.4% | −16.4% | 23,620 |
| s128-q4kxl-int8-mtpon | 7,117.4 / 216.4 | **5,345.1** / 193.0 | **−24.9%** | −10.8% | 23,646 |
| s256-iq4-int8-mtpoff | 6,564.5 / 176.5 | **7,439.2** / 157.1 | **+13.3%** | −11.0% | 22,537 |
| s256-iq4-int8-mtpon | 6,561.7 / 227.0 | **7,363.6** / 218.7 | **+12.2%** | −3.7% | 23,501 |
| s256-iq4-q4_0-mtpon | 6,368.1 / 231.7 | **7,075.1** / 217.6 | **+11.1%** | −6.1% | 23,198 |
| s256-q4kxl-int8-mtpon | 6,511.5 / 186.8 | **5,294.2** / 169.8 | **−18.7%** | −9.1% | 23,600 |

Per-run mentah (prefill / decode / completion tokens):

| Cell | Pass 1 (`t3new`) | Pass 2 (`t3r2`) | Pass 3 |
|---|---|---|---|
| s128-iq4-int8-mtpoff | 7,758.0 / 167.3 / 368 | 8,340.9 / 166.9 / 368 | — |
| s128-iq4-int8-mtpon | 7,724.0 / 226.1 / 368 | 8,040.5 / 237.4 / 368 | — |
| s128-iq4-fp16-mtpon | 5,160.7 / 206.0 / 368 | 5,568.0 / 201.8 / 368 | — |
| s128-q4kxl-int8-mtpon | 4,730.4 / 196.7 / 368 | 5,959.9 / 189.3 / 368 | — |
| s256-iq4-int8-mtpoff | 7,373.4 / 159.2 / 368 | 7,505.0 / 154.9 / 368 | — |
| s256-iq4-int8-mtpon | 7,140.6 / 218.4 / 107 | 7,553.1 / 226.3 / 178 | 7,397.0 / 211.4 / 368 |
| s256-iq4-q4_0-mtpon | 7,021.8 / 211.8 / 368 | 7,082.3 / 211.2 / 104 | 7,121.3 / 229.8 / 98 |
| s256-q4kxl-int8-mtpon | 5,350.1 / 172.3 / 368 | 5,238.4 / 167.2 / 368 | — |

Catatan angka:
- Baseline 128K IQ4 int8 off/on di tabel memakai angka retest 2026-12-09
  (`7,032.5/188.4` dan `7,029.3/262.2`). Tabel 2026-12-07 repo mencatat
  `7,236/197.8` dan `7,242/250.9` — dibanding angka itu, prefill +8–11% dan
  decode −12% / −7%. Arah kesimpulan sama.
- **Early stop**: prompt benchmark lama berbunyi "Ignore the handbook. Write…",
  dan di engine baru model kadang menolak lalu berhenti sendiri (107/178/104/98
  token, bukan 368). Decode tetap dihitung atas token yang dihasilkan. Dua sel
  256K (int8 MTP-on dan q4_0) diulang 3x untuk mengurangi dampak ini.
- Run Q4_K_XL memakai effort `high` (sudah begitu sejak baseline: reasoning
  649 char di baseline 128K; di 0.1.83 550–788 char). IQ4_XS effort `off` dan
  baru kali ini 0 reasoning char.
- Variasi antar-pass cukup besar: prefill Q4_K_XL 128K 4,730 vs 5,960
  (+26% antar-run). Rata-rata 2–3 run dipakai, bukan satu sampel.
- VRAM naik dari baseline 20,988–22,856 menjadi 22,429–23,646 MiB (+~0.7–1.4 GB).
  Di 256K Q4_K_XL tersisa ~0.9 GB dan log engine sendiri menyarankan
  `--vram-reserve-mib 960` (sekarang 512); pada konfigurasi ini decode masih
  170–172 tok/s.

## Kesimpulan T3

1. **IQ4_XS prefill naik konsisten 11–15%** di engine 0.1.83 (128K & 256K).
   Ini keuntungan nyata untuk workload baca-prompt (codebase).
2. **Decode IQ4_XS turun 4–12%** (MTP on 128K −12%; MTP off −11%; fp16 −16%;
   256K q4_0 −6%; 256K MTP on −4%). 0.1.83 membaca lebih cepat, menulis lebih
   lambat pada IQ4_XS.
3. **Q4_K_XL: prefill turun 19–25%** di kedua ukuran konteks; decode turun
   ~9–11%. Tidak kolaps (expert cache 95.9% hit di 256K; tetap ~170 tok/s),
   tetapi rute ini lebih lambat untuk prompt panjang dibanding 0.1.74.
4. **q4_0 KV di 256K tetap tidak menang** (217.6 vs 218.7 int8, dalam noise)
   — sama seperti kesimpulan 2026-12-07.
5. **fp16 KV tetap lebih lambat** daripada int8 (prefill 5,364 vs 7,882;
   decode 204 vs 232) dan memakai VRAM paling banyak. Stay int8.
6. Preset yang disarankan setelah re-baseline:
   - `strata-balanced`/`speed` (IQ4_XS, int8, MTP on, 262K/128K): tetap; prefill
     naik, decode turun sedikit. Untuk 256K pertimbangkan `--vram-reserve-mib`
     640–960 bila melihat free VRAM < 1 GiB.
   - `strata-quality` (Q4_K_XL): kalau prefill matters, engine 0.1.74 masih
     terinstal dan bisa dipilih lewat `strata components use 0.1.74`; di 0.1.83
     Q4_K_XL hanya unggul sebagai kualitas dengan penalti prefill cukup besar.
   - Untuk chat panjang (decode-dominan) IQ4_XS 0.1.74 lebih cepat ~11%; untuk
     prompt-dominan 0.1.83 lebih cepat ~12%.
7. Verifikasi kualitas/needle lewat `/v1/chat/completions` belum diulang di T3
   (benchmark ini throughput). Itu masuk T4/ab-reasoning/real-test bila perlu.

## Artefak

- Ringkasan + semua run: `results\t3-strata-rebaseline-2026-12-17.json`
- Smoke pertama (model menolak prompt, berhenti 128 token): `results\t3-smoke-128-ok.json`
- Per-run: `results\t3new-*.json`, `results\t3r2-*.json`, `results\t3r3*.json`,
  `results\t3new-summary.json`, `results\t3r2-summary.json`,
  `results\t3r3*-summary.json`
- Log server per sel: `logs\<cell>-server.log` / `.err`; engine log:
  `D:\Github\qwen3.8\Strata\strata-qwen4-35b-a3b-ud-*.log`
- Backup config: `logs\configs\backup-strata-0.2.27\`
- Pack baru: `C:\StrataModels\packs\qwen4-35b-a3b-ud-iq4_xs`,
  `C:\StrataModels\packs\qwen4-35b-a3b-ud-q4_k_xl`
