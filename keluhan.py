"""Pencatatan keluhan pelanggan di tab 'Keluhan' pada Google Sheet yang sama.
Tanpa Streamlit di sini, agar mudah diuji."""
from datetime import date

import gspread
from sheets_io import edit_kolom, pastikan_kolom
from tugas import hari_ini, sekarang

KOLOM = ["id", "tanggal", "id_pelanggan", "nama_customer", "judul", "uraian", "kategori", "prioritas",
         "status", "nama_pic", "penanggung_jawab", "perkembangan", "penyelesaian", "tgl_selesai",
         "dibuat_oleh", "dibuat", "diubah_oleh", "diubah_pada"]
KATEGORI = ["Kualitas produk", "Pengiriman", "Harga / penagihan", "Layanan", "Lainnya"]
PRIORITAS = ["Rendah", "Sedang", "Tinggi"]
STATUS = ["Baru", "Diproses", "Selesai"]
TERBUKA = ("Baru", "Diproses")


def ws_keluhan(sh):
    """Tab 'Keluhan'; dibuat otomatis jika belum ada. Sheet lama otomatis diberi kolom baru."""
    try:
        ws = sh.worksheet("Keluhan")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("Keluhan", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def umur_hari(tanggal, hari=None):
    """Berapa hari sejak keluhan dicatat; None bila tanggalnya kosong / tidak valid."""
    try:
        return ((hari or hari_ini()) - date.fromisoformat(str(tanggal).strip())).days
    except ValueError:
        return None


def tambah_keluhan(ws, rec):
    """rec: id_pelanggan, nama_customer, judul, uraian, kategori, prioritas, nama_pic, penanggung_jawab,
    dibuat_oleh, serta (opsional) tanggal (YYYY-MM-DD; bawaan hari ini)."""
    if not str(rec.get("judul", "")).strip():
        raise ValueError("Judul keluhan wajib diisi.")
    if rec.get("kategori") not in KATEGORI:
        raise ValueError("Kategori tidak valid.")
    if rec.get("prioritas") not in PRIORITAS:
        raise ValueError("Prioritas tidak valid.")
    tanggal = str(rec.get("tanggal") or hari_ini().isoformat())
    try:
        date.fromisoformat(tanggal)
    except ValueError:
        raise ValueError("Tanggal tidak valid.")
    pastikan_kolom(ws, KOLOM)  # tab lama / objek sheet yang tersimpan di cache bisa belum punya kolom baru
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor, "tanggal": tanggal, "status": "Baru",
           "dibuat": sekarang().isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor


def ubah_keluhan(ws, id_keluhan, isi, oleh, perkembangan_lama=""):
    """Ubah judul / uraian / kategori / prioritas / status / penanggung jawab / penyelesaian.
    'catatan_baru' ditambahkan ke riwayat perkembangan (tanggal + nama pencatat), tidak menimpa yang lama.
    Menutup keluhan (status Selesai) mewajibkan penyelesaian terisi dan mengisi tgl_selesai;
    membukanya kembali mengosongkan tgl_selesai. Sertakan 'status' hanya bila berubah."""
    boleh = {"judul", "uraian", "kategori", "prioritas", "status", "penanggung_jawab", "penyelesaian",
             "catatan_baru"}
    if set(isi) - boleh:
        raise ValueError("Kolom tidak boleh diubah: " + ", ".join(sorted(set(isi) - boleh)))
    if "judul" in isi and not str(isi["judul"]).strip():
        raise ValueError("Judul keluhan wajib diisi.")
    if "kategori" in isi and isi["kategori"] not in KATEGORI:
        raise ValueError("Kategori tidak valid.")
    if "prioritas" in isi and isi["prioritas"] not in PRIORITAS:
        raise ValueError("Prioritas tidak valid.")
    if "status" in isi and isi["status"] not in STATUS:
        raise ValueError("Status tidak valid.")
    nilai = {k: v for k, v in isi.items() if k != "catatan_baru"}
    if "status" in isi:
        if isi["status"] == "Selesai":
            if not str(isi.get("penyelesaian", "")).strip():
                raise ValueError("Isi penyelesaian (apa yang dilakukan / hasilnya) sebelum menutup keluhan.")
            nilai["tgl_selesai"] = hari_ini().isoformat()
        else:
            nilai["tgl_selesai"] = ""
    catatan = str(isi.get("catatan_baru", "")).strip()
    if catatan:
        baris = f"{hari_ini().isoformat()} · {oleh}: {' '.join(catatan.split())}"
        nilai["perkembangan"] = (str(perkembangan_lama).rstrip() + "\n" if str(perkembangan_lama).strip() else "") + baris
    nilai.update({"diubah_oleh": oleh, "diubah_pada": sekarang().isoformat(timespec="seconds")})
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(id_keluhan)], nilai)
