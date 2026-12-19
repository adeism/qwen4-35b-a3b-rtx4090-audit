# T4 - Strata 0.2.33 (engine 0.1.83): DFlash2 vs MTP, UD-IQ4_XS, 2026-12-19

DFlash2 (`"drafting": "dflash2"`, spec 6, conf 0.35) dibandingkan langsung
dengan MTP sidecar (`"drafting": "off"`, MTP `spec 3`) di engine Strata 0.1.83
pada IQ4_XS, konteks 128K dan 256K. Prompt, config dasar, mesin, dan metode
bench sama untuk kedua arm; yang berubah hanya arm drafter dan `--max-context`.

**Ringkas:** di Strata 0.1.83 DFlash2 **menang decode** dan **lebih hemat
VRAM**, berbeda dari hasil T2 di llama.cpp (DFlash2 kalah) dan Basalt lama.

- **128K: decode 263,0 vs 218,6 tok/s (+20,3%)**, prefill 8.219 vs 7.861
  (+4,6%, dalam noise). Semua 6 run DFlash2 (253,4-274,4) berada di atas semua
  6 run MTP (156,7-248,1); median 263,9 vs 228,3.
- **256K: decode 238,4 vs 222,1 tok/s (+7,3%)** bila semua 6 run dihitung.
  Pada subset **368 token penuh** (pass 2 saja): 232,0 vs 221,1 (+4,9%, di
  ambang noise 5%). Jadi di 256K DFlash2 minimal setara, cenderung sedikit
  lebih cepat; klaim kemenangan besar tidak didukung subset penuh.
- **Prefill tidak berubah** (selisih +4,6% / -0,1% / +3,8%, semuanya noise).
- **VRAM lebih hemat ~0,2-0,5 GiB**: 23.381 vs 23.922 MiB (128K) dan
  23.564 vs 23.892 MiB (256K), rata-rata observasi setelah generate.
- **Greedy identity identik** untuk prompt pendek dan handbook 615K char
  (jawaban sama byte-per-byte, 0 reasoning char).
- Acceptance DFlash2 justru lebih rendah (59,1% / 54,9% vs 64,0% / 65,2%),
  tetapi window draft-nya hingga 8 token vs MTP 3 token; log mengonfirmasi
  tidak ada fallback ke MTP saat arm DFlash2.

## Metode

- Engine: Strata terminal 0.2.33, `q4_lite` engine **0.1.83**
  (`...\components\shapes\q4_lite\engine\0.1.83-windows-x86_64-cuda-cuda13\strata.exe`)
  lewat `serve\server.py` port 18099.
- Config dasar: `D:\Github\qwen3.8\Strata\strata-qwen4-35b-a3b-ud-iq4_xs.json`
  (`--kv int8`, `--kv-resident 65536`, `--prefill 4096`, `--expert-cache auto`,
  `--vram-reserve-mib 512`, vision on, effort off, thinking on).
- Config sel (`logs/configs/t4-iq4xs-<arm>-<cell>.json`) hanya mengubah
  `--max-context` dan field `drafting`:
  - DFlash2: `drafting: "dflash2"` -> engine menerima `--draft dflash2
    --draft-model C:\StrataModels\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack
    --draft-fallback none --mtp-draft-vocab ...\draft_vocab_latin.bin --spec 6
    --draft-conf 0.35 --draft-tap block-input` (tanpa `--mtp`).
  - MTP: `drafting: "off"` + `qwen4_mtp_mode: "on"`, `qwen4_mtp_spec: 3`,
    sidecar `...\UD-IQ4_XS\mtp-rt` (Q8_0/Q8_0).
- Sel: **128K** = `--max-context 131072`, prompt 615.000 char (~119.9K token);
  **256K** = `--max-context 262144`, prompt 1.200.000 char (~233.8K token).
- Prompt: builder `scripts/real-test.py` lewat `scripts/bench-strata.py`, nonce
  12-hex unik di depan handbook tiap run, pertanyaan prosa "Write roughly 350
  words of continuous prose about scheduling long prompts on a single GPU.
  Keep writing."; `max_tokens=368`.
- Dua pass (`t4`, `t4r2`), masing-masing 3 run per sel/arm = **6 run per
  sel/arm (24 run total)**. Server + engine dihentikan dan VRAM dicek kembali
  idle (<2.000 MiB) antar arm.
- VRAM dicatat dengan `nvidia-smi --query-gpu=memory.used` setelah load dan
  setelah tiap generate; angka di laporan adalah observasi pasca-generate
  (bukan rata-rata time-series).
- Aturan noise: selisih <5% dianggap noise.

## Hasil

### Ringkasan (rata-rata semua run valid, tok/s)

| Sel | Arm | n | Prefill mean (rentang) | Decode mean (rentang) | VRAM post-run mean (rentang) MiB | VRAM load MiB | Acceptance |
|---|---|---:|---|---|---|---:|---|
| 128K | DFlash2 | 6 | **8.219,4** (8.110,5-8.345,4) | **263,0** (253,4-274,4) | **23.381** (23.320-23.450) | 23.225-23.359 | 1.069/1.810 = 59,1% |
| 128K | MTP | 6 | 7.860,5 (7.441,2-8.220,9) | 218,6 (156,7-248,1) | 23.922 (23.868-23.981) | 23.880-23.968 | 1.042/1.627 = 64,0% |
| 256K | DFlash2 | 6 | 7.234,4 (6.698,1-7.659,8) | **238,4** (226,4-248,4) | **23.564** (23.297-23.727) | 23.617-23.720 | 672/1.225 = 54,9% |
| 256K | MTP | 6 | 7.240,6 (6.940,2-7.604,3) | 222,1 (206,8-236,5) | 23.892 (23.809-23.960) | 23.833-23.968 | 964/1.478 = 65,2% |

### Dampak DFlash2 vs MTP

| Sel | Subset | Delta prefill | Delta decode | Delta VRAM mean | Delta acceptance |
|---|---|---:|---:|---:|---:|
| 128K | semua 6 run (semua 368 tok) | +4,6% (noise) | **+20,3%** | **-541 MiB** | -4,9 pp |
| 256K | semua 6 run (termasuk early stop) | -0,1% | **+7,3%** | **-328 MiB** | -10,3 pp |
| 256K | hanya 368 token penuh (n=3 DFlash2, n=5 MTP) | +3,8% (noise) | **+4,9%** (ambang noise) | -188 MiB | -10,4 pp |

Subset 256K 368-token penuh: DFlash2 prefill 7.517,0 (SD 124,1), decode 232,0
(SD 9,6), VRAM 23.720 MiB, acceptance 506/930 = 54,4%; MTP prefill 7.243,4
(SD 279,9), decode 221,1 (SD 11,9), VRAM 23.908 MiB, acceptance 884/1.364 =
64,8%. Karena +4,9% masih di bawah ambang 5%, angka ini dibaca sebagai
"setara dengan kecenderungan DFlash2 lebih cepat", bukan kemenangan statistik.

### Early stop (refusal) di pass 1 256K

Tiga run DFlash2 256K pass 1 berhenti sendiri di 111/130/81 token dan satu run
MTP di 157 token (`finish_reason=stop`); isi jawabannya menolak instruksi
"Ignore the handbook" (dianggap prompt injection). Pass 2 kedua arm
menghasilkan 368 token penuh untuk semua run, dan semua run 128K juga 368
token. Decode tetap dihitung dari token yang dihasilkan. Karena metode wajib
memakai output 368 token, tabel subset 368-penuh di atas adalah acuan utama
untuk 256K; angka semua-run disertakan untuk transparansi.

### Per-run mentah

| Pass | Sel | Arm | Run | Prompt tok | Out tok | Prefill | Decode | VRAM MiB | Acceptance |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| 1 | 128K | DFlash2 | 1 | 119.929 | 368 | 8.328,2 | 268,5 | 23.359 | 179/290 = 61,7% |
| 1 | 128K | DFlash2 | 2 | 119.926 | 368 | 8.189,8 | 269,1 | 23.356 | 179/288 = 62,2% |
| 1 | 128K | DFlash2 | 3 | 119.926 | 368 | 8.112,2 | 259,3 | 23.355 | 175/290 = 60,3% |
| 2 | 128K | DFlash2 | 1 | 119.929 | 368 | 8.345,4 | 253,4 | 23.320 | 171/318 = 53,8% |
| 2 | 128K | DFlash2 | 2 | 119.928 | 368 | 8.230,2 | 274,4 | 23.450 | 190/306 = 62,1% |
| 2 | 128K | DFlash2 | 3 | 119.927 | 368 | 8.110,5 | 253,4 | 23.447 | 175/318 = 55,0% |
| 1 | 128K | MTP | 1 | 119.930 | 368 | 7.804,2 | 221,6 | 23.881 | 186/281 = 66,2% |
| 1 | 128K | MTP | 2 | 119.926 | 368 | 7.505,2 | 214,7 | 23.870 | 163/260 = 62,7% |
| 1 | 128K | MTP | 3 | 119.930 | 368 | 7.441,2 | 156,7 | 23.868 | 170/283 = 60,1% |
| 2 | 128K | MTP | 1 | 119.926 | 368 | 8.220,9 | 235,0 | 23.968 | 172/271 = 63,5% |
| 2 | 128K | MTP | 2 | 119.930 | 368 | 8.169,7 | 248,1 | 23.967 | 179/252 = 71,0% |
| 2 | 128K | MTP | 3 | 119.929 | 368 | 8.022,0 | 235,4 | 23.981 | 172/280 = 61,4% |
| 1 | 256K | DFlash2 | 1 | 233.818 | 111 | 6.698,1 | 248,4 | 23.624 | 58/105 = 55,2% |
| 1 | 256K | DFlash2 | 2 | 233.818 | 130 | 7.037,0 | 244,3 | 23.297 | 67/117 = 57,3% |
| 1 | 256K | DFlash2 | 3 | 233.818 | 81 | 7.120,7 | 241,7 | 23.302 | 41/73 = 56,2% |
| 2 | 256K | DFlash2 | 1 | 233.814 | 368 | 7.659,8 | 243,0 | 23.727 | 179/310 = 57,7% |
| 2 | 256K | DFlash2 | 2 | 233.816 | 368 | 7.455,3 | 226,4 | 23.723 | 161/297 = 54,2% |
| 2 | 256K | DFlash2 | 3 | 233.817 | 368 | 7.435,8 | 226,5 | 23.710 | 166/323 = 51,4% |
| 1 | 256K | MTP | 1 | 233.817 | 157 | 7.227,0 | 227,0 | 23.809 | 80/114 = 70,2% |
| 1 | 256K | MTP | 2 | 233.817 | 368 | 6.940,2 | 236,5 | 23.822 | 200/293 = 68,3% |
| 1 | 256K | MTP | 3 | 233.816 | 368 | 6.980,9 | 214,3 | 23.859 | 172/267 = 64,4% |
| 2 | 256K | MTP | 1 | 233.817 | 368 | 7.604,3 | 206,8 | 23.948 | 157/262 = 59,9% |
| 2 | 256K | MTP | 2 | 233.818 | 368 | 7.371,0 | 229,4 | 23.953 | 188/271 = 69,4% |
| 2 | 256K | MTP | 3 | 233.816 | 368 | 7.320,5 | 218,4 | 23.960 | 167/271 = 61,6% |

## Bukti log engine (bukan asumsi)

Arm DFlash2 — server log:

```
[strata] drafting: DFlash2 alone (--draft dflash2, --draft-conf 0.35)
[strata] drafting: draft vocabulary: draft_vocab_latin.bin (by this computer's language: id)
```

Engine log (`logs/t4-iq4xs-dflash2-128k.engine.log`,
`logs/t4r2-iq4xs-dflash2-256k.engine.log`, dst.):

```
strata dflash2: 62102-token draft head (99.5 MiB), drafter 327 MiB of VRAM (Q4_0 weights)
strata dflash2: selector codebooks: Q4_0 rows (about 174 MiB less than bf16)
strata serve: DFlash2 drafter on (C:\StrataModels\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack,
  graphs captured in 4-10 ms); windows up to 8 tokens; no MTP layer is loaded (--draft-fallback none)
strata serve: prompt 119929 tokens = 0 reused + 119929 read in 14315 ms (8378.1 tok/s),
  368 generated in 1374 ms (267.9 tok/s), drafts accepted 179 of 290, 6 checkpoints
```

Baris engine started arm DFlash2 memuat `--draft dflash2 ... --spec 6
--draft-conf 0.35 --draft-tap block-input` dan tidak memuat `--mtp`; log
eksplisit menyatakan `no MTP layer is loaded (--draft-fallback none)`, jadi
angka T4 bukan fallback MTP (bug 0.2.32).

Arm MTP — engine log:

```
strata mtp: draft layer loaded (native Q8_0/Q8_0), 926 MiB of VRAM (experts 816, dense 65),
  files read in 0.46 s (1924 MiB/s)
strata serve: --lookup-max-t 12: MTP windows up to 3 tokens, window sizes 1,2,3,4,5,12
strata serve: prompt 119930 tokens = 0 reused + 119930 read in 15284 ms (7846.9 tok/s),
  368 generated in 1662 ms (221.4 tok/s), drafts accepted 186 of 281, 6 checkpoints
```

Log 256K juga mengonfirmasi arm yang sama: `strata serve: prompt 233818 tokens
... drafts accepted 41 of 73` (DFlash2) dan `strata serve: prompt 233817 tokens
... drafts accepted 200 of 293` (MTP). Blok KV streaming identik antar arm
(~97% block read hit VRAM, ~1,3-2,6 GiB K/V di pinned RAM); cerr perbedaan
bukan dari KV.

## Greedy identity check

`scripts/t4-greedy.ps1` + `scripts/t4-greedy.py`, temperature 0.0, config sel
128K yang sama untuk kedua arm, 256 max token:

| Kasus | Prompt tok | Out tok | DFlash2 | MTP | Identik? |
|---|---:|---:|---|---|---|
| short (aritmetika 17*23 + 19*7) | 55 | 41 | `524` (47 char) | `524` (47 char) | **ya**, answer + reasoning |
| long (handbook 615K char, 4 pertanyaan needle) | 119.981 | 36 | 4 baris jawaban (51 char) | 4 baris jawaban (51 char) | **ya**, answer + reasoning |

Jawaban long kedua arm sama persis: `1: ap-southeast-3`, `2: 47`,
`3: Rahmawati`, `4: 0x9F3A-B71C` (4/4 benar). Reasoning char = 0 di kedua arm.

## Kesimpulan T4

1. **DFlash2 di Strata 0.1.83 adalah pemenang decode 128K**: +20,3% rata-rata
   (263,0 vs 218,6 tok/s), dengan rentang yang tidak tumpang tindih. Prefill
   +4,6% masih noise, VRAM ~0,53 GiB lebih hemat.
2. **256K: DFlash2 setara hingga sedikit lebih cepat** (+7,3% semua run;
   +4,9% subset 368 penuh, di bawah ambang noise), VRAM ~0,2-0,3 GiB lebih
   hemat. Jangan mengklaim kemenangan besar di 256K.
3. **Kualitas output tidak berubah** pada uji greedy (identik byte-per-byte,
   termasuk 4/4 needle). Acceptance lebih rendah tidak berarti lebih lambat:
   DFlash2 memakai window hingga 8 token vs MTP 3 token.
4. **Berbeda dari T2 (llama.cpp) dan Basalt lama**: keunggulan DFlash2
   bergantung pada implementasi engine; di Strata 0.1.83 dengan IQ4_XS + KV
   int8, DFlash2 layak jadi default untuk B300/4090 24 GB, terutama 128K,
   dengan VRAM lebih lega. Untuk 256K tetap pantau acceptance/early-stop.
5. **Batas bukti**: satu mesin (RTX 4090 24 GB), IQ4_XS saja, temperature 0,7,
   2 pass × 3 run per sel; belum diuji dengan Q4_K_XL/GSQ atau vision.

## Artefak

- Agregat JSON: `results\t4-strata-dflash2-2026-12-19.json`
- Ringkasan pass: `results\t4-summary.json`, `results\t4r2-summary.json`
- Per-run: `results\t4-iq4xs-*.json`, `results\t4r2-iq4xs-*.json`,
  `results\t4smoke-*.json`
- Greedy: `results\t4greedy-compare.json`, `results\t4greedy-*-short.json`,
  `results\t4greedy-*-long.json`
- Config sel: `logs\configs\t4-iq4xs-dflash2-128k.json`,
  `...-256k.json`, `...delta mtp...`, `logs\configs\t4greedy-*.json`
- Log server/engine: `logs\t4-iq4xs-*-server.log`, `logs\t4r2-iq4xs-*-*.log`,
  `logs\t4-*.engine.log`, `logs\t4r2-*.engine.log`, `logs\t4-run.log`,
  `logs\t4r2-run.log`
- Script: `scripts\t4-dflash2.ps1`, `scripts\t4-greedy.ps1`,
  `scripts\t4-greedy.py`
- Pack DFlash2: `C:\StrataModels\dflash2\qwen4-35b-a3b-dflash2.q4_0-selq4.pack`
- VRAM idle setelah semua server/engine dihentikan: 1.679 MiB (nvidia-smi).
