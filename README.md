# 🖼️ Steganografi Citra dengan LSB & Fuzzy Logic

![Python](https://img.shields.io/badge/Python-3.13-blue?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-black?logo=flask&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-2.3-013243?logo=numpy&logoColor=white)
![scikit-fuzzy](https://img.shields.io/badge/scikit--fuzzy-0.5-orange)

Aplikasi web berbasis **Flask** untuk menyembunyikan pesan teks ke dalam gambar
(*steganografi*) menggunakan metode **LSB (Least Significant Bit)** yang
dikombinasikan dengan **Fuzzy Logic (Sistem Inferensi Mamdani)** untuk memilih
blok gambar yang paling cocok secara adaptif.

Alih-alih menyisipkan bit pesan secara berurutan di semua piksel, aplikasi ini
membagi gambar menjadi blok **8×8**, lalu memakai logika fuzzy untuk menilai
tiap blok berdasarkan **intensitas** dan **kontras**-nya. Blok dengan skor
kelayakan tertinggi didahulukan, sehingga pesan disembunyikan di area yang paling
sulit terdeteksi oleh mata dan menjaga kualitas gambar tetap tinggi.

---

## 📑 Daftar Isi

- [Fitur](#-fitur)
- [Contoh Hasil](#-contoh-hasil)
- [Cara Kerja](#-cara-kerja)
- [Teknologi](#️-teknologi)
- [Instalasi](#-instalasi)
- [Menjalankan Aplikasi](#-menjalankan-aplikasi)
- [Cara Penggunaan](#-cara-penggunaan)
- [Struktur Proyek](#-struktur-proyek)
- [Parameter Konfigurasi](#-parameter-konfigurasi)
- [Metrik Kualitas](#-metrik-kualitas)
- [Keterbatasan](#-keterbatasan)
- [Troubleshooting](#-troubleshooting)
- [Catatan](#-catatan)

---

## ✨ Fitur

- **Embedding** — menyisipkan pesan rahasia ke dalam gambar (cover image).
- **Extracting** — mengekstrak kembali pesan tersembunyi dari gambar stego.
- **Seleksi blok adaptif berbasis fuzzy logic** — memilih blok terbaik untuk penyisipan.
- **Metrik kualitas** — menghitung **MSE** dan **PSNR** untuk mengukur perubahan gambar.
- **Statistik penyisipan** — distribusi kelayakan blok, kapasitas, & persentase payload.
- **Format lossless** — mendukung **PNG, BMP, dan WEBP (lossless)** agar bit LSB tidak rusak.
- Antarmuka web sederhana dengan Tailwind CSS.

---

## 🎯 Contoh Hasil

Contoh nyata hasil enkoding pesan **260 karakter** ke dalam gambar uji **Lena
(512×512)** menggunakan aplikasi ini:

| Gambar Asli (Cover) | Gambar Stego | Peta Selisih (diperkuat ×255) |
| :-----------------: | :----------: | :---------------------------: |
| ![Asli](assets/lena_original.png) | ![Stego](assets/lena_stego.png) | ![Diff](assets/lena_diff.png) |
| Gambar sebelum disisipi | Gambar setelah disisipi pesan | Lokasi piksel yang diubah |

> Secara kasat mata, gambar asli dan gambar stego **tidak dapat dibedakan**.
> Peta selisih (perbedaan LSB yang diperkuat) memperlihatkan bahwa perubahan
> hanya terjadi pada **sedikit blok bertekstur/kontras tinggi** — persis
> area yang dipilih oleh fuzzy logic (tepi topi, bulu, dan tepi cermin).

### 📈 Metrik hasil

| Metrik | Nilai |
| ------ | ----- |
| Gambar uji | Lena (512 × 512 px) |
| Panjang pesan | 260 karakter (2.088 bit) |
| **MSE** | **0,00131** |
| **PSNR** | **76,95 dB** |
| Total blok 8×8 | 4.096 |
| Blok layak (kandidat) | 728 |
| Blok terpakai | 11 |
| Kapasitas tersedia | 139.776 bit (± 17.472 karakter) |
| Payload terpakai | 1,49 % |
| Ekstraksi ulang (*round-trip*) | ✅ pesan berhasil dibaca identik |

> **PSNR di atas 40 dB** umumnya dianggap sangat baik (perbedaan tak terlihat
> oleh mata). Hasil **76,95 dB** menunjukkan distorsi yang sangat kecil.

<sub>Angka di atas dihasilkan langsung dari fungsi <code>encode_message()</code>
aplikasi ini terhadap gambar uji <code>lena.png</code> (512×512).</sub>

---

## 🧠 Cara Kerja

```
┌─────────────┐   ┌──────────────────┐   ┌─────────────────┐   ┌──────────────┐
│ Gambar Cover│──▶│ Bagi jadi blok   │──▶│  Fuzzy Logic    │──▶│ Urutkan blok │
│  (RGB)      │   │      8×8         │   │ (intensitas +   │   │ skor >= 45   │
└─────────────┘   └──────────────────┘   │   kontras)      │   └──────┬───────┘
                                          └─────────────────┘          │
┌─────────────┐   ┌──────────────────┐   ┌─────────────────┐          ▼
│Gambar Stego │◀──│ Sisipkan bit ke  │◀──│ Pesan → bit     │◀── blok terbaik
│ (lossless)  │   │ LSB kanal R,G,B  │   │ (UTF-8 + \x00)  │
└─────────────┘   └──────────────────┘   └─────────────────┘
```

### 1. Ekstraksi Fitur Blok
Untuk setiap blok 8×8, LSB tiap piksel dinolkan (`& 0xFE`), lalu dihitung:
- **Intensitas** — rata-rata nilai grayscale (0–255).
- **Kontras** — standar deviasi nilai grayscale (0–127).

### 2. Inferensi Fuzzy (Mamdani)
Nilai intensitas & kontras dimasukkan ke sistem fuzzy dengan **9 aturan** untuk
menghasilkan skor **kelayakan (suitability)** 0–100. Ambang batas yang dipakai:

| Kategori          | Skor              |
| ----------------- | ----------------- |
| Tidak Layak       | `< 45`            |
| Layak             | `45 – < 70`       |
| Sangat Layak      | `>= 70`           |

**Basis aturan fuzzy (9 rule):**

| Intensitas \ Kontras | Rendah        | Sedang        | Tinggi         |
| -------------------- | ------------- | ------------- | -------------- |
| **Rendah**           | Tidak Layak   | Tidak Layak   | Layak          |
| **Sedang**           | Tidak Layak   | Layak         | Sangat Layak   |
| **Tinggi**           | Layak         | Layak         | Sangat Layak   |

> Intinya: blok dengan **kontras/tekstur tinggi** lebih dipilih karena perubahan
> LSB di area ramai lebih sulit dideteksi dibanding area rata/polos.

### 3. Penyisipan LSB (Embedding)
- Pesan dikonversi ke bit (UTF-8) dan diakhiri *null terminator* (`\x00`).
- Blok layak (skor `>= 45`) diurutkan dari skor tertinggi ke terendah.
- Bit pesan disisipkan ke LSB kanal **R, G, B** tiap piksel pada blok terpilih.
- Bila kapasitas tidak cukup, aplikasi menampilkan error.

### 4. Ekstraksi (Extracting)
Proses seleksi blok diulang dengan cara yang sama untuk citra stego, lalu LSB
dibaca berurutan hingga ditemukan *null terminator* untuk merekonstruksi pesan.

> ⚠️ **Penting:** Gunakan format **lossless** (PNG/BMP/WEBP lossless). Format lossy
> seperti JPG akan merusak bit LSB dan membuat pesan tidak bisa diekstrak.

---

## 🛠️ Teknologi

| Komponen        | Kegunaan                          |
| --------------- | --------------------------------- |
| **Python 3**    | Bahasa pemrograman                |
| **Flask**       | Backend & web server              |
| **NumPy**       | Manipulasi array piksel           |
| **Pillow (PIL)**| Membaca & menyimpan gambar        |
| **scikit-fuzzy**| Sistem inferensi fuzzy (Mamdani)  |
| **Tailwind CSS**| Tampilan antarmuka                |

---

## 📦 Instalasi

1. **Clone / masuk ke folder proyek**
   ```bash
   cd Steganografi
   ```

2. **Buat & aktifkan virtual environment**
   ```bash
   python -m venv stego
   # Windows
   stego\Scripts\activate
   # Linux / macOS
   source stego/bin/activate
   ```

3. **Install dependensi**
   ```bash
   pip install -r requirements.txt
   ```

---

## 🚀 Menjalankan Aplikasi

```bash
python stegos.py
```

Buka browser dan akses: **http://127.0.0.1:5000**

- Tab **Embedding** — unggah gambar cover + ketik pesan → unduh gambar stego.
- Tab **Extracting** — unggah gambar stego → tampilkan pesan tersembunyi.

---

## 📖 Cara Penggunaan

### Menyembunyikan pesan (Embedding)
1. Buka tab **Embedding**.
2. Klik **Choose Cover Image** dan pilih gambar `PNG`, `BMP`, atau `WEBP` (lossless).
3. Ketik pesan rahasia pada kolom **Secret Message**.
4. Klik **Embed**.
5. Lihat metrik kualitas (MSE, PSNR) dan statistik blok, lalu klik
   **Download Stego Image** untuk mengunduh hasilnya.

### Mengekstrak pesan (Extracting)
1. Buka tab **Extracting**.
2. Klik **Choose Stego Image** dan pilih gambar stego yang sebelumnya diunduh.
3. Klik **Extract**.
4. Pesan tersembunyi akan ditampilkan dan dapat disalin dengan tombol **Copy**.

---

## 📁 Struktur Proyek

```
Steganografi/
├── stegos.py           # Aplikasi Flask utama (encode, decode, fuzzy, metrik)
├── requirements.txt    # Daftar dependensi Python
├── templates/
│   ├── embedding.html  # Halaman penyisipan pesan
│   └── ekstrak.html    # Halaman ekstraksi pesan
├── assets/             # Gambar contoh hasil untuk README
├── uploads/            # Gambar yang diunggah (dibuat otomatis)
├── outputs/            # Gambar stego hasil (dibuat otomatis)
├── .gitignore
└── README.md
```

---

## 📊 Parameter Konfigurasi

Nilai berikut dapat diubah di bagian atas `stegos.py`:

| Parameter                  | Nilai   | Keterangan                                  |
| -------------------------- | ------- | ------------------------------------------- |
| `BLOCK_SIZE`               | `8`     | Ukuran blok (8×8 piksel)                     |
| `SUITABILITY_THRESHOLD`    | `45.0`  | Ambang minimal blok dianggap layak dipakai  |
| `VERY_SUITABLE_THRESHOLD`  | `70.0`  | Ambang blok dianggap "sangat layak"         |

---

## 📐 Metrik Kualitas

Aplikasi menghitung dua metrik untuk mengukur seberapa besar perubahan gambar
setelah disisipi pesan:

- **MSE (Mean Squared Error)** — rata-rata kuadrat selisih piksel antara gambar
  asli dan stego. **Semakin kecil semakin baik** (0 = identik).
- **PSNR (Peak Signal-to-Noise Ratio)** — rasio sinyal puncak terhadap derau,
  dalam desibel (dB). **Semakin besar semakin baik.**

| PSNR         | Interpretasi                          |
| ------------ | ------------------------------------- |
| `> 40 dB`    | Sangat baik — perbedaan tak terlihat  |
| `30 – 40 dB` | Baik — perbedaan sulit terlihat       |
| `< 30 dB`    | Perbedaan mulai terlihat              |

---

## ⚠️ Keterbatasan

- **Hanya format lossless.** Menyimpan/mengonversi gambar stego ke JPG (atau
  WEBP lossy) akan menghancurkan bit LSB sehingga pesan hilang.
- **Bukan enkripsi.** Steganografi menyembunyikan *keberadaan* pesan, bukan
  mengenkripsi isinya. Untuk kerahasiaan tambahan, enkripsi pesan sebelum disisipkan.
- **Kapasitas bergantung pada gambar.** Gambar yang polos/rata memiliki sedikit
  blok "layak", sehingga kapasitas pesan lebih kecil.
- Aplikasi ditujukan untuk keperluan **edukasi/penelitian**, bukan produksi.

---

## 🔧 Troubleshooting

| Masalah | Penyebab & Solusi |
| ------- | ----------------- |
| *"Kapasitas embedding tidak cukup"* | Pesan terlalu panjang untuk gambar tersebut. Gunakan gambar lebih besar/kompleks atau perpendek pesan. |
| *"Format file tidak didukung"* | Unggah hanya `PNG`, `BMP`, atau `WEBP` (lossless). |
| Pesan tidak bisa diekstrak | Gambar stego kemungkinan telah dikompres ulang (mis. dikirim via aplikasi chat) atau dikonversi ke format lossy. Gunakan file hasil unduhan asli. |
| Error saat `pip install` | Pastikan Python 3 & `pip` terbaru; jalankan di dalam virtual environment. |

---

## 📝 Catatan

- Folder `uploads/` dan `outputs/` dibuat otomatis dan tidak perlu ikut di-commit
  (sudah diatur di `.gitignore`).
- Aplikasi berjalan dalam mode `debug=True` — **matikan** sebelum dipakai di
  lingkungan produksi.
- Gambar contoh pada bagian [Contoh Hasil](#-contoh-hasil) tersimpan di
  `assets/` dan dihasilkan langsung dari fungsi `encode_message()` aplikasi
  ini terhadap gambar uji `lena.png` (512×512).
