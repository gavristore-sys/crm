"""Arsip dokumen (Penawaran, PO, Surat Jalan, Kwitansi, Faktur Pajak).
Datanya (siapa, nomor, tanggal, nilai, tautan) dicatat di tab 'Dokumen' pada Google Sheet yang sama;
file aslinya disimpan di Google Drive (lihat drive_io.py). Tanpa Streamlit di sini, agar mudah diuji."""
import hashlib
import io
import json
import re
from datetime import date

import gspread
from crm_data import kunci_nama
from sheets_io import pastikan_kolom
from tugas import sekarang

JENIS = ["Penawaran", "PO", "Surat Jalan", "Kwitansi", "Faktur Pajak", "Bukti Pembayaran"]
BUKTI = "Bukti Pembayaran"      # satu-satunya jenis yang boleh terdiri dari beberapa file
MAKS_BERKAS_BUKTI = 10
KOLOM = ["id", "jenis", "nama_customer", "no_dokumen", "tanggal_dokumen", "nilai", "no_referensi", "keterangan",
         "nama_file", "ukuran_kb", "sha256", "folder", "drive_file_id", "drive_url", "diunggah_oleh", "diunggah_pada",
         "bank_tujuan", "no_rekening_tujuan", "biaya_admin", "rekening_sumber", "jenis_transaksi", "berkas"]
_TERLARANG = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

# Batas unggahan
MAKS_MB = 3
MAKS_BYTE = MAKS_MB * 1024 * 1024
MAKS_HALAMAN = 5
_TANDA = {"pdf": (b"%PDF",), "jpg": (b"\xff\xd8\xff",), "jpeg": (b"\xff\xd8\xff",), "png": (b"\x89PNG\r\n\x1a\n",)}


def ws_dokumen(sh):
    """Tab 'Dokumen'; dibuat otomatis jika belum ada. Sheet lama otomatis diberi kolom baru."""
    try:
        ws = sh.worksheet("Dokumen")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("Dokumen", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def periksa_berkas(nama, data):
    """Periksa berkas unggahan: hanya PDF/JPG/PNG, isi sesuai ekstensi, maksimal 3 MB, PDF maksimal 5 halaman,
    tidak rusak / tidak dikunci. Mengembalikan jumlah halaman, atau raise ValueError dengan pesan untuk pengguna."""
    ext = str(nama).rsplit(".", 1)[-1].lower() if "." in str(nama) else ""
    if ext not in _TANDA:
        raise ValueError("Hanya file PDF, JPG, atau PNG yang diterima.")
    if not data:
        raise ValueError("File kosong.")
    if len(data) > MAKS_BYTE:
        ukuran = f"{len(data) / 1048576:.1f} MB"
        if len(data) / 1048576 < MAKS_MB + 0.05:
            ukuran = f"sedikit lebih dari {MAKS_MB} MB"
        raise ValueError(f"Ukuran file {ukuran}, melebihi batas {MAKS_MB} MB. "
                         "Kecilkan file (kompres PDF atau kurangi resolusi foto) lalu unggah lagi.")
    if not any(data.startswith(t) for t in _TANDA[ext]):
        raise ValueError("Isi file tidak sesuai dengan ekstensinya. Pastikan file asli PDF, JPG, atau PNG.")
    if ext == "pdf":
        try:
            from pypdf import PdfReader
            r = PdfReader(io.BytesIO(data))
            if r.is_encrypted and not r.decrypt(""):
                raise ValueError("PDF dikunci dengan kata sandi. Buka kuncinya dulu, lalu unggah lagi.")
            halaman = len(r.pages)
        except ValueError:
            raise
        except Exception:
            raise ValueError("PDF tidak bisa dibuka (mungkin rusak). Coba simpan ulang atau cetak ulang ke PDF.")
        if halaman < 1:
            raise ValueError("PDF tidak memiliki halaman.")
        if halaman > MAKS_HALAMAN:
            raise ValueError(f"PDF memiliki {halaman} halaman, maksimal {MAKS_HALAMAN} halaman.")
        return halaman
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
    except Exception:
        raise ValueError("Gambar tidak bisa dibuka (mungkin rusak).")
    return 1


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def bersihkan_nama(teks, maks=80):
    """Aman dipakai sebagai nama file / folder di Google Drive dan komputer."""
    t = _TERLARANG.sub("-", " ".join(str(teks).split()))
    t = re.sub(r"-{2,}", "-", t).strip(" .-")
    return t[:maks].rstrip(" .-") or "tanpa-nama"


def nama_file(jenis, tanggal, no_dokumen, customer, ekstensi, urutan=None, total=None):
    """'2026-10-14 - PO - 123-PO-2026 - PT ABC.pdf'; untuk beberapa file: '... - PT ABC (2 dari 3).pdf'"""
    ext = re.sub(r"[^a-z0-9]", "", str(ekstensi).lower()) or "bin"
    nama = " - ".join([bersihkan_nama(tanggal, 10), bersihkan_nama(jenis, 20), bersihkan_nama(no_dokumen, 40),
                       bersihkan_nama(customer, 50)])
    if total and total > 1 and urutan:
        nama += f" ({urutan} dari {total})"
    return nama + "." + ext


def daftar_berkas(b):
    """Berkas milik satu dokumen: [{nama_file, ukuran_kb, sha256, drive_file_id, drive_url}].
    Dokumen lama (satu file, tanpa kolom 'berkas') tetap terbaca dari kolom-kolom lamanya."""
    try:
        j = json.loads(str(b.get("berkas") or ""))
        if isinstance(j, list) and j:
            return [x for x in j if isinstance(x, dict)]
    except ValueError:
        pass
    if b.get("drive_file_id"):
        return [{"nama_file": b.get("nama_file", ""), "ukuran_kb": b.get("ukuran_kb", ""), "sha256": b.get("sha256", ""),
                 "drive_file_id": b.get("drive_file_id", ""), "drive_url": b.get("drive_url", "")}]
    return []


def jalur_folder(jenis, customer):
    """Subfolder di bawah folder utama: [jenis dokumen, nama customer]."""
    return [bersihkan_nama(jenis, 40), bersihkan_nama(customer, 100)]


def _norm_no(x):
    return re.sub(r"[^A-Z0-9]", "", str(x).upper())


def cari_duplikat(baris, sha256, jenis, nama_customer, no_dokumen):
    """('file', baris) bila file persis sama sudah pernah diunggah; ('nomor', baris) bila jenis + customer + nomor
    dokumen sama sudah ada; selain itu None."""
    for b in baris:
        if sha256 and (str(b.get("sha256", "")) == sha256 or any(x.get("sha256") == sha256 for x in daftar_berkas(b))):
            return "file", b
    no = _norm_no(no_dokumen)
    if no:
        kc = kunci_nama(nama_customer)
        for b in baris:
            if (b.get("jenis") == jenis and kunci_nama(b.get("nama_customer", "")) == kc
                    and _norm_no(b.get("no_dokumen", "")) == no):
                return "nomor", b
    return None


def tambah_dokumen(ws, rec):
    """Catat satu dokumen yang sudah tersimpan di Drive. rec: jenis, nama_customer, no_dokumen, tanggal_dokumen,
    nilai (angka rupiah atau ''), no_referensi, keterangan, nama_file, ukuran_kb, sha256, folder, drive_file_id,
    drive_url, diunggah_oleh. Mengembalikan id."""
    if rec.get("jenis") not in JENIS:
        raise ValueError("Jenis dokumen tidak valid.")
    if not str(rec.get("nama_customer", "")).strip():
        raise ValueError("Nama customer wajib diisi.")
    if not str(rec.get("no_dokumen", "")).strip():
        raise ValueError("Nomor dokumen wajib diisi (tulis '-' bila memang tidak ada).")
    try:
        date.fromisoformat(str(rec.get("tanggal_dokumen", "")))
    except ValueError:
        raise ValueError("Tanggal dokumen tidak valid.")
    def angka(nilai, nama):
        if nilai in ("", None):
            return ""
        try:
            nilai = int(nilai)
        except (TypeError, ValueError):
            raise ValueError(f"{nama} harus berupa angka.")
        if nilai < 0:
            raise ValueError(f"{nama} tidak boleh negatif.")
        return nilai
    nilai = angka(rec.get("nilai", ""), "Nilai")
    biaya = angka(rec.get("biaya_admin", ""), "Biaya admin")
    pastikan_kolom(ws, KOLOM)
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor, "nilai": nilai, "biaya_admin": biaya,
           "nama_customer": " ".join(str(rec["nama_customer"]).split()),
           "no_dokumen": " ".join(str(rec["no_dokumen"]).split()),
           "diunggah_pada": sekarang().isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor
