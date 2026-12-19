# Info terbaru (per 2026-12-17) + rencana testing tambahan

Repo ini berhenti di commit `12621ad` (2026-12-09). Sejak itu upstream bergerak
cepat di semua engine yang diaudit. Dokumen ini merangkum apa yang baru,
hipotesis apa yang sekarang bisa difalsifikasi, dan urutan test yang disarankan
di mesin yang sama (RTX 4090 24 GB, driver 616.92, display di iGPU).

## Snapshot mesin lokal (terverifikasi 2026-12-17)

| Komponen | Lokal sekarang | Versi audit (repo) | Terbaru upstream |
|---|---|---|---|
| llama.cpp | b13029 `19c1e868c` (1.1.1-dev, Unsloth build) | b12966 / b13029 | **v1.2.0 / b13400, 2026-12-16** |
| Strata terminal | 0.2.27 (engine 0.1.74.2) | 0.2.27 / q4-lite 0.1.74 | **0.2.33, 2026-12-16** (Control 0.1.83) |
| Basalt-RTX40 | v0.3.3 (`D:\basalt-rtx40`) | v0.3.3 | **v0.3.12 stabil, 2026-12-15** (v0.3.13-beta.1 prerelease, lewati) |
| GGUF Unsloth | snapshot HF `85a51187` (sudah di-graft MTP `252c8a4e`) | sama | MTP folder HF + **DFlash2 GGUF** baru |

Dry-run clone terverifikasi: `scripts\new-api-key.ps1` lalu `.\run-speed.ps1`
menemukan `llama-server.exe`, model IQ4_XS, CUDA0 (dengan PATH CUDA 13 dari
torch Unsloth; tanpa itu `--list-devices` = `(none)` — trap #6 di README).

## Yang baru sejak 2026-12-09

### 1. llama.cpp v1.2.0 (16 Des) — MoE cache + qwen4exp berubah

- MoE cache: lookup/fill di dalam graph untuk ubatch kecil (#33963), reuse
  scratch prefill sebagai cache saat decode (#33473), pipelined direct I/O dan
  pinned host experts dengan `-lm auto` (#33698 dkk). Ini menyentuh langsung
  temuan audit #1/#4 (`--load-mode none` wajib, `--moe-cache-mib auto` = 0).
- qwen4exp: K/V row lists untuk QSA, direct PLE conv, Hadamard-folded weights
  (#34647), fused QKV (#33853), MTP `eh_proj` satu matmul (#33702).
- dflash: optional attention biases, mrope sections, sanity checks (#34254…).

### 2. Strata 0.2.32/0.2.33 (15–16 Des) — satu engine + GSQ-RCO K-quant + DFlash2

- Keputusan owner 2026-12-14 (rilis 0.2.32): di NVIDIA/Intel/Mac semua Qwen4
  jalan di engine utama `strata`; `strata-q4-lite` dihapus dari paket.
  Konfigurasi lama yang masih menyebut `strata-q4-lite` bermigrasi sendiri
  saat Load/update pertama. Audit ini mengukur 0.1.74 q4-lite — **seluruh
  tabel Strata perlu re-baseline**.
- **ISTA-DASLab GSQ-RCO K-quant** (baru di 0.2.32): Q3_K_XXS 3.0bpw/14.46GB,
  Q3_K 3.5/16.61GB, Q3_K_XL 4.0/18.77GB, Q4_K_S 4.5/20.92GB (model file).
  Klaim RTX 4090 upstream (engine 0.1.81, konteks 128K, baca prompt 16K,
  jawab 127 token): Q4_K_S **8.094 / 406 tok/s**, Q3_K_XXS 5.883 / 400.
  Kualitas golden set: Q4_K_S top-1 97.1% KL 0.021 vs UD-Q4_K_XL 97.7%/0.015.
  Catatan: angka upstream dari Linux + setting aplikasi; belum dibandingkan
  dengan prompt 120K builder audit di Windows.
- **DFlash2 untuk semua** (0.2.33): di NVIDIA opt-in `"drafting": "dflash2"`,
  strata (GGUF) default `--spec 6 --draft-conf 0.35`, pack RadixArk
  `e2d5734…` (405.4MB q4_0 / 222.7MB selq4). Bug 0.2.32: tier `.strata`
  diam-diam fallback ke MTP (folder salah) — diperbaiki di 0.2.33, wajib
  cek log bahwa pack benar-benar termuat.
- Lainnya: `--batch N` (beberapa chat sekaligus di main engine),
  `STRATA_PIPED_CONCURRENT=1` (decode jalan saat prompt dibaca),
  `STRATA_SPEC_COST=1` pada GSQ-RCO IQ2_S/IQ3_S, KV `fp8`/`k8v4` (KL vs fp16:
  int8 0.0070, fp8 0.0080, k8v4 0.0101, q4_0 0.0113 — A6000).

### 3. DFlash2 GGUF untuk llama.cpp (Unsloth HF, commit `3260a77…`, ±9 Des)

`MTP/dflash-Qwen4-35B-A3B-Q8_0.gguf` (431MB) dan `-Q4_K_M.gguf` (240MB)
ditambahkan ke folder MTP. Pernyataan COMPARISONS.md "tidak ada dflash draft
head untuk Qwen4" **sudah tidak berlaku** — backlog #4 sekarang bisa dieksekusi
penuh, bukan sekadar "coba flag, kemungkinan ditolak".

### 4. Basalt-RTX40 v0.3.3 → v0.3.12 (5–15 Des)

Relevan untuk Ada/4090: v0.3.8 memulihkan jalur decode v0.3.6 (tile 16-bit
0.7.3 ~18% lebih lambat di Ada, kembali ke 266–308 tok/s) + fix crash verify
batch; v0.3.12 menambah reserve VRAM minimum 700MiB di Windows/WSL2
(mencegah collapse decode) dan MoE tail terencana untuk pack GSQ-RCO IQ3_S.
Pack & config tidak berubah → retest murah. (0.3.13-beta.1 hanya POST
/shutdown + fix Gemma 4; lewati.)

### 5. Konteks yang sudah tercakup repo (jangan diulang)

MTP `1207` Qwen (7 Des, commit `e45bb95`) + graft Unsloth `252c8a4e` +
retest 2026-12-09 (n-max 2/3/4) sudah ada di README/REPORT. Artikel NYU
Shanghai (8 Des) hanya melaporkan perubahan yang sama dari sisi Qwen —
tidak ada angka baru untuk RTX 4090.

## Rencana test tambahan (prioritas)

Metode wajib (pelajaran audit): satu sampel 368 token @ temp 1.0 = noise
(<5% tidak berarti); ukur **draft acceptance per posisi**, bukan tok/s saja;
silang-cek dengan log engine; `cache_prompt:false`; jangan ubah 4 variabel
sekaligus; verifikasi buffer CUDA_Host/CUDA0 sebelum bench.

| # | Test | Hipotesis / yang difalsifikasi | Script / cara | Estimasi |
|---|---|---|---|---|
| T1 | llama.cpp b13029→v1.2.0 A/B, 32K & 128K, IQ4_XS n-max 2/3/4 + Q4_K_XL `--cpu-moe` | MoE cache in-graph (#33963/#33473) mengubah kesimpulan `--load-mode none` & `--moe-cache-mib auto`; qwen4exp fused-QKV/Hadamard menaikkan prefill | `scripts\retest-mtp.ps1`; bandingkan `--help` vs `llama-server-help.txt` dulu | ~15 mnt | ✅ **2026-12-17 selesai — lihat `T1-LLAMA-AB-2026-12-17.md`** (prefill IQ4_XS +11–24% di b13400, decode MTP −4–19%, prefill Q4_K_XL −55%; `--moe-cache-mib auto` invalid di b13400) |
| T1b | `--load-mode auto` vs `none` di v1.2.0 | Direct-I/O baru menghapus penalti mmap lama (61.3→75.8) | ubah 1 flag dari T1 arm terbaik | ~5 mnt | ✅ diukur di Q4_K_XL: auto tetap terburuk, dio ≈ none — hipotesis tidak terbukti (lihat laporan T1) |
| T2 | DFlash2 llama.cpp: `-md dflash-Q8_0.gguf --spec-type draft-dflash` vs `draft-mtp` builtin, 32K & 128K | DFlash2 (431MB) mengalahkan MTP (286.8 @32K / 260.2 @128K)? Di Basalt dulu kalah: 196.3 vs MTP RadixArk 263.3 | `scripts\launch-profile.ps1 -SpecType draft-dflash -MtpFile <dflash.gguf>` + `bench.ps1` | ~10 mnt (+unduh 431MB) | ✅ **2026-12-17 selesai — lihat `T2-DFLASH-AB-2026-12-17.md`**: DFlash2 kalah di semua sel setara (185.5 vs MTP 216.4 @32K b13400; 151.8 vs 251.1 @32K b13029; 128K 123.9 vs 204.0; satu run 288.9 outlier tak tereproduksi). Greedy identik 404/404 |
| T3 | Strata 0.2.27→0.2.33, ulangi matriks 128K/256K (IQ4_XS & Q4_K_XL, int8, MTP on/off, vision on) | Engine utama (bukan q4-lite 0.1.74) menggeser baseline 250.9/262.2 @128K | backup config dulu → `strata update` → `scripts\retest-strata.ps1` | ~20 mnt | ✅ **2026-12-17 selesai — lihat `T3-STRATA-REBASELINE-2026-12-17.md`**: IQ4_XS prefill +11–15%, decode −4–16%; Q4_K_XL prefill −19–25%, decode −9–11%; VRAM +0.7–1.4 GB; q4_0/fp16 tetap bukan pemenang. (Catatan: `C:\StrataModels` pack+tokenizer hilang sebelum T3, sudah di-regenerate dari GGUF + tokenizer HF pinned) |
| T4 | Strata DFlash2 (`"drafting":"dflash2"`, spec 6/conf 0.35) vs MTP spec 3, prompt sama | Mengulang T2 di engine Strata; wajib cek log: tidak fallback ke MTP (bug 0.2.32) | run config Strata + `bench-strata.py`; cek jawaban greedy identik | ~15 mnt | ✅. **2026-12-19 selesai — lihat `T4-STRATA-DFLASH2-2026-12-19.md`**: IQ4_XS, engine 0.1.83, 2 pass × 3 run per sel/arm. **128K decode 263,0 vs 218,6 (+20,3%)**, prefill 8.219 vs 7.861 (+4,6%, noise); **256K decode 238,4 vs 222,1 (+7,3%)** semua run, subset 368-token penuh 232,0 vs 221,1 (+4,9%, noise), prefill setara; VRAM 23,38/23,56 vs 23,92/23,89 GB (-0,2 s.d. -0,5 GiB); acceptance 59,1/54,9% vs 64,0/65,2%. Log: `DFlash2 drafter on ... no MTP layer is loaded (--draft-fallback none)`; MTP `draft layer loaded` Q8_0 926 MiB. Greedy identik byte-per-byte (short + long 4/4 needle). |
| T5 | GSQ-RCO-Q4_K_S (dan Q3_K_XXS) di Strata 0.2.33, prompt 120K + 256K, six-problem, needle | File 20.92GB fully-resident: decode > IQ4_XS (262) dengan kualitas mendekati Q4_K_XL (yang spill)? Klaim upstream 406 @16K prompt | `strata launch --model GSQ-RCO-Q4_K_S`; `scripts\ab-reasoning.py`, `real-test.py` | ~30–45 mnt (+unduh ±44GB) | ✅ **2026-12-17 selesai — lihat `T5-GSQ-RCO-2026-12-17.md`**: Q4_K_S semua 10.240 expert resident; 120K 7.455/242,7, 233K 6.872/222,2 (prefill −5–7%, decode +2–5% vs IQ4_XS), six-problem high/xhigh 6/6, needle 4/4 di 120K & 233K; Q3_K_XXS prefill 4,1–4,7k tapi decode 248–292 & VRAM 16,7GB, kualitas lebih rendah (off 0/6, high 5/6, xhigh 6/6); klaim 406 tidak tereproduksi di prosa (262–271) tapi di reasoning 368–375/421–458 |
| T6 | Basalt v0.3.12 vs hari ini, RadixArk pack, 120K/233K | Jalur Ada yang dipulihkan menaikkan decode dari 183.9/155.9 (v0.3.3) | `D:\basalt-rtx40\run-basalt.ps1` + `ab-basalt.py` | ~20 mnt | ✅ **2026-12-19 selesai — lihat `T6-BASALT-2026-12-19.md`**: A/B adil v0.3.3 vs v0.3.12 di pack RadixArk NVFP4 sama, 3 run/sel/versi, temp 0.7/top_p 0.9/effort none, nonce unik, 368 tok, tunggu load selesai. **120K decode 221,3 vs 193,4 (+14,4%)**, prefill 10.758 vs 9.394 (+14,5%); **233K decode 200,3 vs 167,1 (+19,9%)**, prefill 10.577 vs 9.608 (+10,1%); semua run 0.3.12 di atas semua run 0.3.3. Acceptance 59,5% vs 53,1% / 59,6% vs 56,0% dengan draft diajukan lebih sedikit (808 vs 988 / 812 vs 911). VRAM post ~sama (23.736 vs 23.804 MiB @120K; 23.694 vs 23.694 @233K). MTP drafter aktif di kedua versi (log `draft layer loaded` 423/571 vs 429/577 MiB; tanpa DFlash2); tabel n-gram/PLE 20,27 GiB RAM dimuat kedua versi. Six-problem: none 5/6 (soal E salah sama), high 6/6 keduanya. Baseline lama RadixArk v0.3.3 (241/186) beda metode (temp 0,0, thinking default, nonce tetap+cache, readiness race) — bukan A/B langsung; old pack 183,9/155,9 beda pack. VRAM idle 1.636 MiB (cek akhir 1.758 MiB). |
| T7 | Backlog lama #5: `ngram-mod` + MTP baru n-max 3 | Hasil "lebih buruk" dulu memakai head lama | `retest-mtp.ps1` dengan SpecType gabungan | ~5 mnt |
| T8 | Backlog #6+: KV sweep termasuk `fp8`/`k8v4` (baru) di Strata main engine | fp16 tetap lebih lambat? fp8 hemat VRAM tanpa rugi kecepatan? | config `--kv fp8\|k8v4\|int8\|q4_0`, 128K/256K | ~30 mnt |
| T9 | MTP head Q4_K (1.58GB) vs Q8_0 standalone (`-md`); Strata MTP pack `q4_0` (923→521MB) | Hemat ±0.4GB VRAM → expert resident +193–291; acceptance sama? | `retest-mtp.ps1 -MtpFile ...Q4_K.gguf`; `qwen4_mtp_rt.py --experts q4_0` | ~10 mnt |
| T10 | Reasoning A/B `high`/`xhigh` dengan MTP baru; `--ple q8` (engram swap, KLD −6%) | `high` tetap sweet spot (6/6, 1.783 tok)? engram Q8_0 21.76GB membaikkan IQ4_XS? | `scripts\ab-reasoning.py`; llama.cpp `--ple <engram-Q8_0>` | ~20 mnt |
| T11 | Concurrency: Strata `--batch 2/4` + `STRATA_PIPED_CONCURRENT=1` (reader+writers) | Upstream 4090 Linux: batch main ≥ q4-lite; Windows GGUF belum ada datanya | `strata-speed.ps1` versi baru; prompt unik per stream | ~20 mnt |
| T12 | 512K feasibility di Strata main engine (bukan rekomendasi produksi) | Upstream V100: 1.048.576 cells hidup, needle 1.035.830 benar. Di 4090 24GB dengan KV pinned di RAM? | `run-512k-feasibility.ps1` (llama) / config Strata 524288 | ~15 mnt |

## Urutan eksekusi yang disarankan

1. **T1** (tanpa unduh model; build llama terbaru) → 2. **T2** (unduh 431MB) →
3. **T3** (`strata update` — sekali jalan, setelah baseline lama tercatat) →
4. **T4** → 5. **T6** (Basalt, engine terpisah) → 6. **T5** (unduhan terbesar,
   nilai tertinggi bila berhasil) → sisanya T7–T12 sesuai waktu.

## Sumber

- Repo ini: commit `12621ad` (2026-12-09); backlog asli di `COMPARISONS.md` §4.
- llama.cpp v1.2.0 (2026-12-16): https://github.com/ggml-org/llama.cpp/releases/tag/v1.2.0
- Strata v0.2.32 (2026-12-15) & v0.2.33 (2026-12-16):
  https://github.com/Niko1221/Strata/releases — detail teknis:
  `docs/QWEN4_35B.md` di repo Strata (§5 KV, §9 MTP sidecar, §13 DFlash2, §14 GSQ-RCO)
- Unsloth HF `MTP/` (DFlash2 GGUF commit `3260a77…`; MTP README benchmark B200):
  https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/main/MTP
- Unsloth docs Qwen4 (terakhir diubah 2026-12-08): https://unsloth.ai/docs/models/qwen4
- Basalt-RTX40 v0.3.8/v0.3.12/v0.3.13-beta.1 (Des 2026):
  https://github.com/FahadAlAlawi/basalt-RTX40/releases
- NYU Shanghai RITS (2026-12-08, konteks MTP 1207): https://rits.shanghai.nyu.edu/ai/qwen-quietly-replaced-the-drafter-that-makes-qwen4-fast/
