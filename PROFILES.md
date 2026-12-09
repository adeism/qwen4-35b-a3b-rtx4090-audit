# Konfigurasi Qwen4-35B-A3B — RTX 4090 24 GB

Tiga preset untuk **dua engine**: Strata (lebih cepat untuk generate) dan
llama.cpp (lebih cepat untuk membaca prompt). Semua skrip **dry-run default** —
mencetak perintah lalu keluar. Tambahkan `-Run` untuk menjalankan.

---

## Ringkasan keputusan

| Kebutuhan | Engine + preset |
|---|---|
| Chat / generate panjang, konteks ≤128K | **Strata `speed`** |
| Konteks 256K | **Strata `balanced`** (hati-hati, masih di tepi) |
| Kualitas jawaban tertinggi | **Strata `quality`** (Q4_K_XL + effort xhigh) |
| Baca dokumen besar, jawaban pendek | **llama.cpp `run-speed.ps1`** (prefill 7.083 tok/s) |
| Butuh kontrol penuh / tanpa app pihak ketiga | llama.cpp |

---

## Preset Strata

| Preset | Skrip | Model | Ctx | KV | Effort | MTP | parallel |
|---|---|---|---|---|---|---|---|
| **speed** | `strata-speed.ps1` | UD-IQ4_XS | 131.072 | int8 | off | on | 2 |
| **balanced** | `strata-balanced.ps1` | UD-IQ4_XS | 262.144 | int8 | high | on | 1 |
| **quality** | `strata-quality.ps1` | UD-Q4_K_XL | 131.072 | int8 | xhigh | on | 1 |

### Hasil terukur (Strata q4-lite 0.1.74)

Metode tervalidasi silang ke log engine (`answering: ... tok/s`).

Diukur ulang 2026-12-07: display di iGPU, RAM DDR5-5200, `--vram-reserve-mib 512`,
`--kv-resident 65536`, dan **vision aktif di semua baris**.

| Build | Ctx | KV | MTP | Prompt | Prefill | Decode | VRAM |
|---|---|---|---|---|---|---|---|
| UD-IQ4_XS | 131.072 | int8 | off | 119.928 | 7.236 | 197,8 | 20.988 |
| **UD-IQ4_XS** | **131.072** | **int8** | **on** | 119.926 | 7.242 | **250,9** | 21.934 |
| UD-IQ4_XS | 131.072 | fp16 | on | 119.927 | 5.552 | 243,9 | 22.588 |
| UD-Q4_K_XL | 131.072 | int8 | on | 119.930 | 7.117 | 216,4 | 22.856 |
| UD-IQ4_XS | 262.144 | int8 | off | 233.816 | 6.565 | 176,5 | 21.186 |
| UD-IQ4_XS | 262.144 | int8 | on | 233.816 | 6.562 | 227,0 | 22.132 |
| **UD-IQ4_XS** | **262.144** | **q4_0** | **on** | 233.816 | 6.368 | **231,7** | 21.822 |
| UD-Q4_K_XL | 262.144 | int8 | on | 233.817 | 6.512 | 186,8 | 22.854 |

Apa yang berubah dan apa yang tidak:

- **VRAM yang dibebaskan tidak menambah kecepatan dengan sendirinya.** IQ4_XS
  sudah resident penuh; di 128K angkanya bergerak ~1% (dalam noise). Yang naik
  adalah Q4_K_XL: prefill 6.597 -> 7.117, decode 209,4 -> 216,4 di 128K; dan di
  256K dari 4.736-5.248 / 153-161 menjadi **6.512 / 186,8** berkat
  `--kv-resident 65536`.
- **KV fp16 tetap lebih lambat daripada int8** (prefill 5.552 vs 7.242).
- **q4_0 di 256K bukan lagi kemenangan jelas**: 231,7 vs 227,0 int8 (+2%,
  dalam noise), bukan +14% seperti sebelum `--kv-resident 65536`.
- **Decode MTP-off turun ke 176-198 tok/s** di run ini, sementara MTP-on tetap
  227-251. Tanpa MTP, kecepatan bergantung pada penerimaan draft prompt-lookup
  yang berubah menurut teks; decode di sini hanya satu sampel 368 token. Anggap
  baris MTP-off sebagai satu sampel, bukan baseline stabil.
- **Retest MTP 2026-12-09 (head MTP baru, `252c8a4e`):** UD-IQ4_XS 128K int8,
  vision on, prompt 119.930: MTP off 7.032 / 188,4 tok/s, MTP on 7.029 /
  **262,2** tok/s (VRAM 21.018 / 21.964). MTP-on naik dari 250,9; baris MTP-off
  tetap satu sampel yang naik-turun. Di llama.cpp 128K: n-max 2/3/4 =
  212,0 / 251,6 / 260,2 tok/s dengan VRAM puncak sama (23.390 MiB), jadi preset
  speed kini n-max 3.


---

### Uji A/B reasoning (2026-12-07)

Enam soal dengan jawaban yang bisa diperiksa mesin, satu prompt, temperature 0,7
/ top_p 0,9 / seed 42, dua run per arm, IQ4_XS 262144, vision on.

| Arm | Benar | Token reasoning | Wall | Decode engine |
|---|---|---|---|---|
| `off` | **4/6** (C dan E salah) | 0 | 1,3-1,7 s | 341-342 tok/s |
| `high` | **6/6** | 1.783 | 4,9-5,4 s | 365 tok/s |
| `xhigh`, budget 20.000 | **6/6** | 6.046-11.760 | 16,4-32,2 s | 367-369 tok/s |
| `xhigh` + "berpikir >= 10.000 token" | **6/6** | 8.937-9.951 | 25,2-26,8 s | 367-372 tok/s |

Kesimpulan: thinking memperbaiki kesalahan aritmetika (C 820 vs 269, E 136 vs
115). **`high` adalah titik optimal**: 6/6 dengan 1.783 token dan 4,9-5,4 s —
sama benarnya dengan `xhigh` tetapi 3-6x lebih cepat. `xhigh` (tanpa budget
khusus) memakai 6.046-11.760 token dan 16-32 s untuk hasil yang sama. Instruksi "minimum 10.000 token" tidak
memaksa 10.000 token (8,9k dan 9,9k), dan arm `xhigh` tanpa instruksi sudah 6/6.
`reasoning_budget_tokens` adalah **batas atas, bukan lantai** — tidak ada setting
"minimum thinking" di model.

---

### Basalt-RTX40 v0.3.3 (2026-12-07)

Fork komunitas Basalt untuk Ada (`FahadAlAlawi/basalt-RTX40`, MIT) menjalankan
Qwen4-35B-A3B dari pack **NVFP4 `.basalt` 42,3 GiB** sendiri, bukan GGUF.
Prompt, pertanyaan prosa, dan output 368 token sama; thinking off.

| Konteks | Strata IQ4_XS | Strata Q4_K_XL | Basalt NVFP4 |
|---|---|---|---|
| 32K | 7.154 / 254,3 | - | 8.555 / 200,0 |
| 120K | 7.242 / 250,9 | 7.117 / 216,4 | 10.481 / 183,9 |
| 233K | 6.562 / 227,0 | 6.512 / 186,8 | 10.392 / 155,9 |

Format: prefill / decode (tok/s).

- **Prefill Basalt 47-59% lebih tinggi; decode Strata 15-45% lebih tinggi.**
  Di 233K Basalt membaca prompt dalam 22,3 s (Strata ~35 s), tetapi Strata
  menghasilkan 227 tok/s vs 156 tok/s.
- Di 233K Basalt melaporkan `hit=100.0% pcie=0.3%`, VRAM 21,0 GB (sisa 3,1 GB),
  RAM ~68 GB.
- Uji 6 soal: hasil sama di kedua engine - 4/6 saat thinking off (C dan E
  salah), 6/6 saat thinking on.
- Bukan perbandingan engine murni: pack Basalt NVFP4, baris Strata IQ4_XS /
  Q4_K_XL GGUF.
- Tidak perlu instal CUDA 13: runtime yang sudah ada untuk torch/Strata cukup.
  Binary rilis tidak ditandatangani dan dijalankan sebagai proses user biasa.

---

## Preset llama.cpp

| Preset | Skrip | Model | Ctx | KV | ubatch | `-ngl` | MTP |
|---|---|---|---|---|---|---|---|
| **speed** | `run-speed.ps1` | UD-IQ4_XS | 131.072 | q8_0 | 1024 | auto | n-max 3 |
| **balanced** | `run-balanced.ps1` | UD-IQ4_XS | 262.144 | q8_0 | 512 | 99 | n-max 2 |
| **quality** | `run-quality.ps1` | UD-Q4_K_XL | 131.072 | f16 | 2048 | auto | n-max 2 |

### Hasil terukur (llama.cpp b12966)

| Model | Prompt | Prefill tok/s | Decode tok/s |
|---|---|---|---|
| UD-IQ4_XS + MTP | 110.056 | **7.083** | 145,0 |
| UD-IQ4_XS + MTP | 85.717 | 7.597 | 165,2 |
| UD-Q4_K_XL f16 | 120.042 | 1.879 | 75,8 |
| UD-Q4_K_XL (Studio 4 slot) | 120.036 | 2.235 | 86,6 |

---

## Perbandingan langsung: IQ4_XS, ~24K konteks

| Engine | Prefill | Decode |
|---|---|---|
| llama.cpp + MTP | ~7.100 | ~150 |
| Strata (MTP off) | 5.786 | **228,4** |

**Bukan satu pemenang.** llama.cpp unggul ~1,2× di prefill; Strata unggul
~1,5× di decode. Untuk 110K prompt + 500 token jawaban keduanya selesai
~18–22 detik. Untuk generate 5.000 token, Strata jelas lebih cepat.

---

## Profil codebase (64K – 262K)

Skrip: **`run-codebase.ps1 -Kb <64|96|128|192|256>`**

Beban kerja "memahami codebase" berbeda dari chat: satu prompt besar berisi
banyak file, lalu jawaban pendek. **Prefill yang mendominasi**, bukan decode.
Terukur:

| Engine | Prefill | Untuk 110K prompt |
|---|---|---|
| llama.cpp IQ4_XS | **7.083 tok/s** | ~16 detik |
| Strata IQ4_XS | 5.786 tok/s | ~20 detik |

Karena itu default codebase memakai **llama.cpp**, kecuali di 256K.

| `-Kb` | Engine | Model | KV | Prompt terisi | Prefill | Decode |
|---|---|---|---|---|---|---|
| 64 | llama.cpp | IQ4_XS | q8_0 | 56.164 | **7.538** | **202,5** |
| 96 | llama.cpp | IQ4_XS | q8_0 | 88.231 | 7.387 | 136,6 |
| 128 | llama.cpp | IQ4_XS | q8_0 | 120.042 | 7.101 | 126,1 |
| 192 | llama.cpp | **Q4_K_XL** | q8_0 | 183.611 | 1.803 | 52,5 |
| 256 | **Strata** | IQ4_XS | int8 | 233.814 | **6.250** | **110,3** |

Varian kualitas (`-Prefer quality`, llama.cpp Q4_K_XL):

| `-Kb` | KV | Prompt terisi | Prefill | Decode |
|---|---|---|---|---|
| 128 | f16 | 120.042 | 1.853 | 89,1 |
| 256 | q8_0 | 248.041 | 1.754 | 61,3 |

Catatan: 192K decode 52,5 tok/s ada di bawah ambang 60–80. Itu efek panjang
konteks (183K), bukan cache — MoE cache sudah aktif 11.995 MiB (57% resident).

Dua setelan khusus yang hanya dipakai profil codebase:

* `--cache-ram 32768` — menampung prompt cache besar, jadi bertanya berkali-kali
  tentang repo yang sama tidak mengulang prefill.
* `--cache-reuse 256` — KV shifting untuk prefix yang berubah sebagian
  (mis. saat menambah satu file ke konteks).

Contoh:

```powershell
.\run-codebase.ps1 -Kb 128                 # lihat perintahnya
.\run-codebase.ps1 -Kb 128 -Run            # jalankan
.\run-codebase.ps1 -Kb 128 -Prefer quality -Run
.\run-codebase.ps1 -Kb 256 -Run
```

**Status 256K di Strata: sudah teruji dan berhasil.** 233.814 token terisi,
prefill 6.250 tok/s, decode 110,3 tok/s, VRAM 21.099 MiB (sisa 3.040), dan
retrieval dari 233.810 token dijawab benar. `strata-balanced.ps1` layak dipakai.

---

## Flag yang tidak boleh diubah

### Strata
| Flag | Nilai | Sebab |
|---|---|---|
| `--gguf-dir` | folder GGUF yang ada | memakai file lokal; SHA-256 diverifikasi saat install |
| `--kv int8` | wajib di 128K+ | `fp16` tidak muat (KV 128K jadi ~6,4 GB) |
| `--ple q4` | default | `q8` = unduhan 21,8 GB; hanya kalau mau KLD −6% |
| `--vision no` | untuk benchmark | `mmproj-BF16` 861 MB dan tidak dipakai di uji teks |
| `--vram-reserve-mib` | **512 (semua preset)** sejak 2026-12-07 | display di iGPU; RTX tidak lagi memuat desktop |

### llama.cpp
| Flag | Nilai | Sebab |
|---|---|---|
| `--load-mode none` | wajib | default `auto` = mmap → expert jadi `CPU_Mapped`; terukur 61,3 → 75,8 tok/s |
| `-ot per_layer_token_embd=CPU` | wajib | engram 11 GB tidak boleh rebutan VRAM |
| `-ngl 99` | wajib untuk IQ4_XS ≥128K | tanpa ini `--fit` memangkas per-layer (2.054 MiB di GPU, 17.501 ke host) |
| `--spec-type draft-mtp --spec-draft-n-max 3` | wajib | head MTP baru: 32K 243 → 277 → 287 dan 128K 212 → 252 → 260 (n2/n3/n4); `ngram-mod` malah 119 → 101 tok/s |
| `--parallel 1` | wajib | satu stream, seluruh pool KV untuk satu request |

---

## Pemakaian

```powershell
# lihat perintahnya saja (default)
.\strata-speed.ps1

# jalankan
.\strata-speed.ps1 -Run
```

Port default **18099**. `strata-speed.ps1` dan kawan-kawan **menolak** start
kalau port sudah dipakai.

## OpenCode

Strata menyajikan API OpenAI-compatible di `http://127.0.0.1:18099/v1`, jadi
OpenCode bisa memakainya lewat provider kustom. Tambahkan ke
`~/.config/opencode/opencode.jsonc`:

```jsonc
"providers": {
  "strata-qwen4": {
    "name": "Strata | Qwen4-35B-A3B (fixed :18099)",
    "package": "@opencode/ai/providers/openai-compatible",
    "settings": { "baseURL": "http://127.0.0.1:18099/v1", "apiKey": "local" },
    "models": {
      "qwen4-iq4xs-262k": {
        "modelID": "qwen4-35b-a3b-ud-iq4_xs",
        "name": "Qwen4 IQ4_XS | 262K, vision | tercepat (~251 tok/s @128K)",
        "limit": { "context": 262144, "output": 32768 },
        "capabilities": { "tools": true, "input": ["text", "image"], "output": ["text"] },
        "compatibility": { "reasoningField": "reasoning_content" },
        "body": { "reasoning_effort": "off" },
        "variants": [
          { "id": "off",   "body": { "reasoning_effort": "off" } },
          { "id": "low",   "body": { "reasoning_effort": "low" } },
          { "id": "high",  "body": { "reasoning_effort": "high" } },
          { "id": "xhigh", "body": { "reasoning_effort": "xhigh" } }
        ]
      },
      "qwen4-q4kxl-262k": {
        "modelID": "qwen4-35b-a3b-ud-q4_k_xl",
        "name": "Qwen4 Q4_K_XL | 262K, vision | kualitas (~216 tok/s @128K)",
        "limit": { "context": 262144, "output": 32768 },
        "capabilities": { "tools": true, "input": ["text", "image"], "output": ["text"] },
        "compatibility": { "reasoningField": "reasoning_content" },
        "body": { "reasoning_effort": "off" },
        "variants": [
          { "id": "off",   "body": { "reasoning_effort": "off" } },
          { "id": "low",   "body": { "reasoning_effort": "low" } },
          { "id": "high",  "body": { "reasoning_effort": "high" } },
          { "id": "xhigh", "body": { "reasoning_effort": "xhigh" } }
        ]
      }
    }
  }
}
```

Model yang tersedia:

| Model | modelID | Quant yang harus ter-load |
|---|---|---|
| `strata-qwen4/qwen4-iq4xs-262k` | `qwen4-35b-a3b-ud-iq4_xs` | `switch-strata.ps1 iq4xs` |
| `strata-qwen4/qwen4-q4kxl-262k` | `qwen4-35b-a3b-ud-q4_k_xl` | `switch-strata.ps1 q4kxl` |

Default coding (sejak 2026-12-07): **Q4_K_XL, 262K, effort `high`, `reasoning_budget_tokens 8192`**. Untuk chat ringan pakai IQ4_XS dengan effort `off`. Uji A/B di bagian akhir menunjukkan `high` memberi 6/6 pada soal aritmetika dalam ~5 s, sedangkan `off` 4/6 dalam ~1,5 s dan `xhigh` 6/6 dalam 16-32 s.`n`nKedua config kini `strict_model: true`: kalau model yang dikirim tidak sama
dengan yang sedang diload, server menjawab **404 model_not_found** — bukan lagi
diam-diam melayani quant lain. Jadi urutannya selalu: jalankan
`switch-strata.ps1`, lalu pilih model yang cocok di OpenCode/DSH.

### Basalt-RTX40 (opsional, port 18098)

Selain Strata, Basalt tersedia sebagai provider kedua:

- **OpenCode**: `basalt-qwen4/qwen4-basalt-coding` (effort high, DFlash 2) dan
  `basalt-qwen4/qwen4-basalt-fast` (thinking off).
- **DSH desktop**: provider `basalt-qwen4`, model `Qwen4-35B-A3B`.

Hanya satu engine yang bisa jalan pada satu waktu (keduanya butuh 4090 penuh):

```powershell
D:\basalt-rtx40\switch-basalt.ps1                  # Strata berhenti, Basalt jalan
D:\Github\qwen3.8\Strata\switch-strata.ps1 q4kxl   # sebaliknya
```

Basalt memakai pack `.basalt` NVFP4 46,2 GB sendiri (bukan GGUF); cocok untuk
prefill besar dan output coding terstruktur. Untuk chat prosa panjang, Strata
tetap lebih cepat.
### Mengatur thinking dari OpenCode

Ya — lewat `variants`, masing-masing mengirim `reasoning_effort` di body:

```
strata-qwen4/qwen4-balanced#off     -> thinking mati (terukur ~6,4 s, jawaban singkat)
strata-qwen4/qwen4-balanced#high    -> default
strata-qwen4/qwen4-balanced#xhigh   -> paling dalam (~7,4 s)
```

Pilih di sesi dengan `/models`, atau per-run:

```powershell
opencode run -m strata-qwen4/qwen4-balanced#xhigh "jelaskan arsitektur repo ini"
```

Variant yang tidak ada ditolak: `Variant unavailable for ...: nope`.

Catatan dari dokumentasi OpenCode: field root `model` **tidak** menyimpan
variant, jadi variant harus dipilih per sesi, per agent, atau per command —
bukan di `"model"` global.

`reasoning_effort` adalah nama field yang benar untuk Strata (diuji: `off`
menurunkan output dari 98 ke 8 token). Untuk llama.cpp field-nya berbeda
(`chat_template_kwargs.enable_thinking`), tetapi jalur itu tidak dipakai lagi.

## Catatan penting

1. **Thinking bisa menghabiskan kuota.** Strata memberi peringatan
   `the reply reached max tokens while still thinking`. Setel
   `reasoning_budget_tokens` di request atau di `strata-<model>.json`, atau
   pakai `--effort off` (preset `speed`).
2. **256K masih di tepi** di 24 GB. Kalau preset `balanced` gagal start atau
   decode <100 tok/s, turunkan ke `--context 196608`.
3. **512K di luar desain model.** Qwen membatasi reasoning 262K + jawaban 131K.
4. **Artifact tak terpakai:** `strata-mtp\mtp-Qwen4-35B-A3B-Q8_0.gguf` (1,9 GB)
   tidak dipakai 0.2.27 — boleh dihapus.

---

## Update 2026-12-07 — display di iGPU, VRAM lebih lega

Perubahan sistem: display dipindah ke **Intel UHD 770 (iGPU)** dan RAM 4x32 GB
berjalan di **5200 MT/s**. RTX 4090 kini idle dengan **24.138 MiB bebas**
(hanya ~426 MiB dipakai driver), jadi desktop tidak lagi memakan VRAM.

Yang diterapkan ke semua preset Strata:

| Parameter | Sebelum | Sekarang |
|---|---|---|
| `--vram-reserve-mib` | 1024 | **512** |
| `--kv-resident` | 32768 | **65536** |

`strata install` tidak punya flag `--kv-resident`, jadi config hasil install
ditambal dengan:

```powershell
.\scripts\tune-serving-config.ps1 -Config <path-ke-strata-qwen4-*.json>
```

Skrip itu menulis backup `.bak-vram-tune`, menambal `args` + `args_written`,
lalu mem-parse ulang untuk memastikan server masih bisa membacanya.

Hasil terukur (UD-IQ4_XS, 262144 ctx, kv int8, MTP on):

| Metrik | Nilai |
|---|---|
| VRAM terpakai / bebas | 22.1 GB / 2.0 GB |
| Prefill @120.872 token | 6.939 tok/s |
| Decode @120.872 token (579 token output) | 239,6 tok/s |
| KV streaming | 95,97% block read hit VRAM (561 MiB dari RAM) |
| Retrieval di tengah 120K | benar |

Catatan: RAM 5200 terutama menolong **Q4_K_XL** (expert di RAM), tetapi
jalurnya tetap PCIe — probe engine mencatat **20,2 GB/s** host->device, jauh di
bawah bandwidth RAM. Untuk IQ4_XS efeknya kecil karena bobot sudah resident
penuh di VRAM.

### Soal kecepatan RAM di laporan lama

Laporan sebelum 2026-12-07 hanya mencatat "128 GB RAM", **tidak** mencatat
clock-nya. Kalau run lama berjalan di 4000 MT/s, itu tidak terdokumentasi.

| | DDR5-4000 | DDR5-5200 |
|---|---|---|
| Peak teoretis (dual-channel) | 64 GB/s | 83,2 GB/s |
| Selisih | — | **+30%** |

Konfigurasi sekarang: 4x32 GB Corsair CMK64GX5M2B5200C40, 2 DIMM per channel,
terukur **46,3 GB/s** (triad numpy, single-thread).

Yang benar-benar terpengaruh: prefill/decode Q4_K_XL saat expert dibaca dari
RAM, dan KV streaming ketika konteks melebihi `--kv-resident`. Untuk IQ4_XS
(bobot penuh di VRAM) efeknya kecil.

Penting: uji ulang 2026-12-07 mengubah **empat variabel sekaligus** (RAM 5200,
display ke iGPU, reserve 512, kv-resident 65536) ditambah vision on. Karena itu
selisih angka di laporan ini **tidak boleh** diatribusikan ke RAM saja. Untuk
mengisolasinya perlu satu sel yang sama dijalankan lagi setelah menurunkan RAM
ke 4000 lewat BIOS (tidak bisa dari OS).
