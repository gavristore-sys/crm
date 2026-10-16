"""Arsip dokumen (Penawaran, PO, Surat Jalan, Kwitansi, Faktur Pajak).
Datanya (siapa, nomor, tanggal, nilai, tautan) dicatat di tab 'Dokumen' pada Google Sheet yang sama;
file aslinya disimpan di Google Drive (lihat drive_io.py). Tanpa Streamlit di sini, agar mudah diuji."""
import hashlib
import re
from datetime import date

import gspread
from crm_data import kunci_nama
from sheets_io import pastikan_kolom
from tugas import sekarang

JENIS = ["Penawaran", "PO", "Surat Jalan", "Kwitansi", "Faktur Pajak"]
KOLOM = ["id", "jenis", "nama_customer", "no_dokumen", "tanggal_dokumen", "nilai", "no_referensi", "keterangan",
         "nama_file", "ukuran_kb", "sha256", "folder", "drive_file_id", "drive_url", "diunggah_oleh", "diunggah_pada"]
_TERLARANG = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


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


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def bersihkan_nama(teks, maks=80):
    """Aman dipakai sebagai nama file / folder di Google Drive dan komputer."""
    t = _TERLARANG.sub("-", " ".join(str(teks).split()))
    t = re.sub(r"-{2,}", "-", t).strip(" .-")
    return t[:maks].rstrip(" .-") or "tanpa-nama"


def nama_file(jenis, tanggal, no_dokumen, customer, ekstensi):
    """'2026-10-14 - PO - 123-PO-2026 - PT ABC.pdf'"""
    ext = re.sub(r"[^a-z0-9]", "", str(ekstensi).lower()) or "bin"
    return " - ".join([bersihkan_nama(tanggal, 10), bersihkan_nama(jenis, 20), bersihkan_nama(no_dokumen, 40),
                       bersihkan_nama(customer, 50)]) + "." + ext


def jalur_folder(jenis, customer):
    """Subfolder di bawah folder utama: [jenis dokumen, nama customer]."""
    return [bersihkan_nama(jenis, 40), bersihkan_nama(customer, 100)]


def _norm_no(x):
    return re.sub(r"[^A-Z0-9]", "", str(x).upper())


def cari_duplikat(baris, sha256, jenis, nama_customer, no_dokumen):
    """('file', baris) bila file persis sama sudah pernah diunggah; ('nomor', baris) bila jenis + customer + nomor
    dokumen sama sudah ada; selain itu None."""
    for b in baris:
        if sha256 and str(b.get("sha256", "")) == sha256:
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
    nilai = rec.get("nilai", "")
    if nilai not in ("", None):
        try:
            nilai = int(nilai)
        except (TypeError, ValueError):
            raise ValueError("Nilai harus berupa angka.")
        if nilai < 0:
            raise ValueError("Nilai tidak boleh negatif.")
    pastikan_kolom(ws, KOLOM)
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor, "nilai": "" if nilai in ("", None) else nilai,
           "nama_customer": " ".join(str(rec["nama_customer"]).split()),
           "no_dokumen": " ".join(str(rec["no_dokumen"]).split()),
           "diunggah_pada": sekarang().isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor
