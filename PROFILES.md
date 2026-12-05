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

| Build | Ctx | KV | MTP | Prompt | Prefill | Decode | VRAM |
|---|---|---|---|---|---|---|---|
| UD-IQ4_XS | 131.072 | int8 | off | 119.928 | 7.176 | 241,3 | 22.023 |
| **UD-IQ4_XS** | **131.072** | **int8** | **on** | 119.928 | 7.176 | **250,4** | 22.036 |
| UD-IQ4_XS | 131.072 | fp16 | on | 119.927 | 5.717 | 230,7 | 22.075 |
| UD-Q4_K_XL | 131.072 | int8 | on | 119.927 | 6.597 | 209,4 | 22.099 |
| UD-IQ4_XS | 262.144 | int8 | off | 233.815 | 6.744 | 209,0 | 22.098 |
| UD-IQ4_XS | 262.144 | int8 | on | 233.815 | 6.762 | 212,2 | 22.116 |
| **UD-IQ4_XS** | **262.144** | **q4_0** | **on** | 233.815 | 6.287 | **242,3** | 22.131 |

Tiga hal yang bertentangan dengan dugaan:

- **MTP cuma +3,8% di 128K dan +1,5% di 256K.** Expert cache sudah 99,8-99,9%
  hit, jadi forward pass bukan bottleneck lagi.
- **KV fp16 lebih lambat daripada int8**, bukan lebih baik untuk VRAM.
- **q4_0 KV di 256K justru tercepat** (+14% dari int8) karena KV lebih kecil
  menyisakan ruang expert lebih banyak. Ini tukar presisi V demi kecepatan.


---

## Preset llama.cpp

| Preset | Skrip | Model | Ctx | KV | ubatch | `-ngl` | MTP |
|---|---|---|---|---|---|---|---|
| **speed** | `run-speed.ps1` | UD-IQ4_XS | 131.072 | q8_0 | 1024 | auto | n-max 2 |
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
| `--vram-reserve-mib` | 512 (speed) / 1024 (lain) | menjaga sisa VRAM untuk compute |

### llama.cpp
| Flag | Nilai | Sebab |
|---|---|---|
| `--load-mode none` | wajib | default `auto` = mmap → expert jadi `CPU_Mapped`; terukur 61,3 → 75,8 tok/s |
| `-ot per_layer_token_embd=CPU` | wajib | engram 11 GB tidak boleh rebutan VRAM |
| `-ngl 99` | wajib untuk IQ4_XS ≥128K | tanpa ini `--fit` memangkas per-layer (2.054 MiB di GPU, 17.501 ke host) |
| `--spec-type draft-mtp --spec-draft-n-max 2` | wajib | depth 3+ lebih lambat; `ngram-mod` malah 119 → 101 tok/s |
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
      "qwen4-balanced": {
        "modelID": "qwen4-35b-a3b",
        "name": "Qwen4 balanced | IQ4_XS 256K",
        "limit": { "context": 262144, "output": 32768 },
        "capabilities": { "tools": true, "input": ["text", "image"], "output": ["text"] },
        "compatibility": { "reasoningField": "reasoning_content" },
        "body": { "reasoning_effort": "high" },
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

| Model | modelID | Syarat server |
|---|---|---|
| `strata-qwen4/qwen4-speed` | `qwen4-35b-a3b` | `strata-speed.ps1 -Run` |
| `strata-qwen4/qwen4-balanced` | `qwen4-35b-a3b` | `strata-balanced.ps1 -Run` |
| `strata-qwen4/qwen4-quality` | `qwen4-35b-a3b-ud-q4_k_xl` | `strata-quality.ps1 -Run` |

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
