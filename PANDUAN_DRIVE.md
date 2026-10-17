# Panduan: menyiapkan arsip dokumen (Google Drive + pembacaan otomatis)

Fitur tab **Dokumen** butuh dua hal: (1) akses ke Google Drive, (2) kunci API Anthropic untuk membaca isi dokumen.
Tanpa (2), formulir tetap bisa dipakai, hanya isiannya harus diketik manual.

Struktur penyimpanan di Drive (jenis: Penawaran, PO, Surat Jalan, Kwitansi, Faktur Pajak, Bukti Pembayaran):

```
<folder utama>/<Jenis dokumen>/<Nama customer>/<tanggal> - <jenis> - <nomor> - <customer>.pdf
```

## Penting: kenapa tidak cukup membagikan folder ke service account

Service account (yang dipakai untuk Google Sheets) **tidak punya kuota penyimpanan**, sehingga Google menolak
file baru yang dibuatnya di folder "My Drive" pribadi. Pilih salah satu cara berikut.

| | Cara A: akun Google pribadi (Gmail) | Cara B: Shared Drive (Google Workspace) |
|---|---|---|
| Cocok untuk | akun gmail.com biasa | perusahaan yang memakai Google Workspace |
| Yang disimpan di Secrets | client id, client secret, refresh token | tidak ada tambahan |
| Catatan keamanan | token = akses ke seluruh Drive akun itu | akses hanya ke Shared Drive yang dibagikan |

## Cara A: akun Google pribadi (OAuth)

1. Buka https://console.cloud.google.com dan pilih project **crm-cilacap**. Google Drive API sudah aktif sejak
   Google Sheets disiapkan. Bila belum: APIs & Services > Library > Google Drive API > Enable.
2. Buka **Google Auth Platform** (atau "OAuth consent screen"). Isi nama aplikasi (mis. CRM Cilacap), email Anda,
   jenis pengguna **External**.
3. Di halaman **Audience**, tekan **Publish app** sehingga statusnya **In production**.
   Jika dibiarkan *Testing*, refresh token hangus tiap 7 hari dan unggahan tiba-tiba gagal.
4. **Clients > Create client** > jenis **Web application**. Pada *Authorized redirect URIs* isi persis:
   `https://developers.google.com/oauthplayground`. Setelah dibuat, catat **Client ID** dan **Client secret**.
5. Buka https://developers.google.com/oauthplayground
   - klik ikon roda gigi di kanan atas, centang **Use your own OAuth credentials**, isi Client ID dan Client secret;
   - pada Step 1, ketik scope `https://www.googleapis.com/auth/drive` di kolom *Input your own scopes*, klik **Authorize APIs**;
   - login dengan akun Google pemilik Drive. Bila muncul peringatan "Google hasn't verified this app", pilih
     **Advanced > Go to ... (unsafe)**, lalu **Allow**. Ini normal untuk aplikasi pribadi;
   - pada Step 2, klik **Exchange authorization code for tokens** dan salin **Refresh token**.
6. Buat folder utama di Google Drive akun yang sama (mis. **CRM Dokumen**). Buka folder itu, lalu salin ID-nya dari
   alamat browser (bagian setelah `/folders/`). Boleh juga menempelkan seluruh alamatnya.
7. Isi Secrets (Streamlit Cloud > Settings > Secrets). Semua baris ini harus berada **di atas** `[gcp_service_account]`:

```toml
drive_folder_id = "1AbCdEf..."
drive_client_id = "1234-abcd.apps.googleusercontent.com"
drive_client_secret = "GOCSPX-..."
drive_refresh_token = "1//0g..."
anthropic_api_key = "sk-ant-..."
```

Jaga kerahasiaan refresh token: siapa pun yang memegangnya bisa membuka seluruh Drive akun itu. Jangan taruh di
GitHub. Jika bocor, cabut di https://myaccount.google.com/permissions lalu buat yang baru.

## Cara B: Shared Drive (khusus Google Workspace)

1. Buat Shared Drive, lalu tambahkan `crm-sheets@crm-cilacap.iam.gserviceaccount.com` sebagai anggota dengan peran
   **Content manager**.
2. Buat folder utama di dalam Shared Drive itu dan salin ID-nya.
3. Di Secrets cukup isi `drive_folder_id` (dan `anthropic_api_key`). **Jangan** isi `drive_refresh_token`.

## Batas unggahan

Hanya file **PDF, JPG, atau PNG**, ukuran **maksimal 3 MB**, dan PDF **maksimal 5 halaman**. File yang isinya tidak
sesuai ekstensinya (misalnya file lain yang diganti namanya jadi .pdf), PDF yang rusak, dan PDF berkata sandi ditolak.

## Pembacaan dokumen: tiga pilihan (`pembaca` di Secrets)

| Nilai | Cara kerja | Biaya |
|---|---|---|
| `otomatis` (bawaan) | Pakai Claude bila kunci API ada dan berfungsi; jika gagal (mis. saldo habis) otomatis pindah ke pembacaan lokal | Claude berbayar per dokumen |
| `lokal` | Selalu tanpa AI: teks PDF dibaca langsung, foto/scan dibaca dengan OCR Tesseract, isian dicari dengan aturan pola | Gratis, tanpa batas pemakaian |
| `claude` | Hanya Claude | Berbayar |

Untuk `lokal`, tambahkan `pembaca = "lokal"` di Secrets dan tidak perlu `anthropic_api_key`. Dua file ini harus ada di
repo supaya OCR berfungsi: `packages.txt` (di folder paling luar, bukan di dalam folder lain) dan `requirements.txt` yang baru.

Pembacaan lokal bekerja paling baik pada PDF digital dan format baku seperti Faktur Pajak. Pada foto yang miring, buram,
atau gelap, dan pada PO atau penawaran dengan tata letak bebas, hasilnya lebih sering salah atau kosong. Karena itu
selalu periksa nomor dokumen, tanggal, dan nilai sebelum menyimpan. Teks mentah yang terbaca ditampilkan di bagian
**Lihat teks yang terbaca dari dokumen**, supaya Anda bisa menyalin dari sana bila ada yang meleset.

## Kunci API Anthropic (pembacaan otomatis)

1. Buat kunci di https://console.anthropic.com > API keys, isi sebagai `anthropic_api_key` di Secrets.
2. Setiap dokumen yang dibaca = satu panggilan API berbayar (pantau biaya di console). Isi dokumen dikirim ke Anthropic
   untuk dibaca. Model bawaan `claude-sonnet-5-5`; bisa diganti lewat `anthropic_model` (mis. model Haiku bila ingin
   lebih hemat, dengan risiko akurasi turun pada foto yang buram).

## Batas unggahan dan pembacaan tanpa AI (gratis)

- Hanya **PDF, JPG, atau PNG**. Maksimal **3 MB** dan **5 halaman** per file. File yang melewati batas, rusak, dikunci
  kata sandi, atau isinya tidak sesuai ekstensinya ditolak dengan pesan yang jelas.
- Pembaca dokumen punya tiga mode (`pembaca` di Secrets):

| Mode | Cara kerja |
|---|---|
| `otomatis` (bawaan) | Claude bila `anthropic_api_key` terisi dan saldo ada; jika gagal, otomatis memakai pembacaan lokal |
| `lokal` | Tanpa AI: teks bawaan PDF atau OCR Tesseract, lalu isian dicari dengan aturan pola. Gratis, tanpa batas pemakaian, isi dokumen tidak keluar dari server |
| `claude` | Hanya Claude |

- Untuk **foto dan PDF hasil scan**, OCR memerlukan file `packages.txt` di GitHub (sudah disediakan: berisi
  `tesseract-ocr` dan `tesseract-ocr-ind`). Unggah ke folder utama repo bersama file lain, lalu Reboot.
  Di bagian **Pengaturan dan tes koneksi (admin)** ada baris yang menunjukkan OCR sudah terpasang atau belum.
- Pembacaan lokal paling akurat untuk **PDF digital** (misalnya Faktur Pajak dari e-Faktur). Untuk foto yang miring,
  buram, atau gelap, hasilnya lebih sering salah. Periksa nomor dokumen, tanggal, dan nilai sebelum menyimpan.
  Bagian **Lihat teks yang terbaca dari dokumen** menunjukkan teks mentahnya untuk membantu memeriksa.

## Bukti Pembayaran (boleh beberapa file sekaligus)

Jenis **Bukti Pembayaran** menerima sampai 10 file dalam satu unggahan (struk transfer, resi bank, tangkapan layar,
formulir kiriman uang). File-file itu dibaca satu per satu, lalu digabung menjadi **satu catatan**:

| Isian | Cara digabung |
|---|---|
| Tanggal dokumen | tanggal **terlama** |
| Nilai | **dijumlahkan** (nominal yang dikirim, tanpa biaya admin) |
| Biaya admin | **dijumlahkan** |
| Nama customer | pembayar (pemilik rekening sumber), bukan penerima |
| Nomor dokumen | ID transaksi pertama, ditambah "(+n)" bila ada lebih dari satu |
| Bank tujuan, no. rekening tujuan, rekening sumber, jenis transaksi | diisi langsung bila semua file sama; bila berbeda-beda, kolomnya berisi "Beberapa (lihat keterangan)" |
| Keterangan | rincian tiap transaksi (tanggal, nominal, biaya admin, jenis, ID, berita) dan semua data yang lebih dari satu |

Tiap file disimpan sendiri di Drive dengan akhiran "(1 dari 3)", "(2 dari 3)", dan seterusnya, di folder
`Bukti Pembayaran/<nama customer>/`. Bila ada file yang gagal diunggah di tengah jalan, file yang sudah terunggah
dibatalkan (dipindah ke tempat sampah Drive) dan tidak ada yang dicatat di daftar.

Catatan pembacaan:
- Struk internet banking dan resi PDF terbaca baik, baik oleh Claude maupun pembaca lokal.
- **Formulir kiriman uang bank dengan tulisan tangan** (misalnya formulir BNI) praktis tidak terbaca oleh pembaca lokal.
  Pakai pembacaan Claude, atau isi manual. File yang tidak terbaca ditandai di peringatan dan nilainya tidak ikut
  dijumlahkan, jadi tambahkan sendiri di kolom nilai.
- Jumlahnya selalu dihitung dari angka yang terbaca, jadi periksa kembali total akhirnya sebelum menyimpan.

## Setelah semua terisi

1. Unggah ke GitHub: `app.py`, `dokumen.py`, `drive_io.py`, `baca_dokumen.py`, `baca_lokal.py`, `requirements.txt`, dan `packages.txt`.
2. **Reboot** aplikasi di Streamlit, lalu Ctrl+F5.
3. Buka tab **Dokumen** > bagian bawah **Pengaturan dan tes koneksi (admin)** > **Tes koneksi Google Drive**.
   Bila berhasil tertulis nama folder utama.

## Bila ada pesan error

| Pesan | Artinya |
|---|---|
| `drive_folder_id belum diisi` | Isi `drive_folder_id` di Secrets (di atas baris `[gcp_service_account]`). |
| `folder/file tidak ditemukan, atau belum dibagikan` | ID folder salah, atau akun yang dipakai aplikasi tidak punya akses ke folder itu. |
| `service account tidak punya kuota` | Aplikasi memakai service account ke My Drive pribadi. Pakai Cara A atau B. |
| `Izin Google Drive ditolak atau kedaluwarsa` | Refresh token hangus/dicabut. Pastikan status *In production*, lalu buat token baru. |
| `library 'anthropic' belum terpasang` | Pastikan `requirements.txt` yang baru sudah diunggah, lalu Reboot. |
| `Dokumen belum bisa dibaca otomatis` | Kunci API salah / saldo habis (mode `otomatis` lalu memakai pembacaan lokal), atau foto tidak terbaca. Isi manual, file tetap bisa disimpan. |
| `OCR (Tesseract) belum terpasang` | Unggah `packages.txt` ke GitHub lalu Reboot aplikasi. |
