"""Buku kontak PIC per customer di tab 'Kontak' pada Google Sheet yang sama.
Tanpa Streamlit di sini, agar mudah diuji."""
from urllib.parse import quote

import gspread
from crm_data import kunci_nama
from sheets_io import edit_kolom, pastikan_kolom
from tugas import sekarang
from wa import normalisasi_nomor

KOLOM = ["id", "nama_customer", "nama_pic", "jabatan", "no_hp", "catatan", "aktif",
         "dibuat_oleh", "dibuat", "diubah_oleh", "diubah_pada"]


def ws_kontak(sh):
    """Tab 'Kontak'; dibuat otomatis jika belum ada. Sheet lama otomatis diberi kolom baru."""
    try:
        ws = sh.worksheet("Kontak")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("Kontak", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def _rapi(x):
    return " ".join(str(x).split())


def _nomor_valid(n):
    """Nomor format 62xxx, atau '' bila kosong / tidak valid (mis. salah ketik langsung di Sheet)."""
    try:
        return normalisasi_nomor(n)
    except ValueError:
        return ""


def tampil_nomor(n):
    """'6281234567890' -> '0812-3456-7890' agar mudah dibaca."""
    n = _nomor_valid(n)
    if not n:
        return ""
    lokal = "0" + n[2:]
    return f"{lokal[:4]}-{lokal[4:8]}-{lokal[8:]}".rstrip("-")


def link_wa(nomor, teks=""):
    """Tautan yang membuka WhatsApp ke nomor itu (aplikasi di ponsel, WhatsApp Web di komputer)."""
    n = _nomor_valid(nomor)
    if not n:
        return ""
    return f"https://wa.me/{n}" + (f"?text={quote(teks)}" if teks else "")


def link_telp(nomor):
    n = _nomor_valid(nomor)
    return f"tel:+{n}" if n else ""


def tambah_kontak(ws, rec):
    """rec: nama_customer, nama_pic, jabatan, no_hp, catatan, dibuat_oleh. Nomor HP boleh kosong."""
    nama = _rapi(rec.get("nama_pic", ""))
    cust = _rapi(rec.get("nama_customer", ""))
    if not nama:
        raise ValueError("Nama PIC wajib diisi.")
    if not cust:
        raise ValueError("Nama customer wajib diisi.")
    hp = normalisasi_nomor(rec.get("no_hp", ""))  # ValueError bila nomor tidak wajar
    kc = kunci_nama(cust)
    for k in baca(ws):
        if (kunci_nama(k.get("nama_customer", "")) == kc and _rapi(k.get("nama_pic", "")).lower() == nama.lower()
                and str(k.get("aktif", "")).strip().lower() != "tidak"):
            raise ValueError(f"{nama} sudah ada di buku kontak customer ini. Gunakan 'Ubah kontak'.")
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor, "nama_customer": cust, "nama_pic": nama, "jabatan": _rapi(rec.get("jabatan", "")),
           "no_hp": hp, "catatan": str(rec.get("catatan", "")).strip(), "aktif": "ya",
           "dibuat": sekarang().isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor


def ubah_kontak(ws, id_kontak, isi, oleh):
    """Ubah nama / jabatan / no_hp / catatan / aktif ('ya' atau 'tidak'). Kontak tidak dihapus, hanya
    dinonaktifkan (misalnya PIC pindah kerja), supaya riwayatnya tetap ada."""
    boleh = {"nama_pic", "jabatan", "no_hp", "catatan", "aktif"}
    if set(isi) - boleh:
        raise ValueError("Kolom tidak boleh diubah: " + ", ".join(sorted(set(isi) - boleh)))
    nilai = dict(isi)
    if "nama_pic" in isi:
        nilai["nama_pic"] = _rapi(isi["nama_pic"])
        if not nilai["nama_pic"]:
            raise ValueError("Nama PIC wajib diisi.")
    if "jabatan" in isi:
        nilai["jabatan"] = _rapi(isi["jabatan"])
    if "no_hp" in isi:
        nilai["no_hp"] = normalisasi_nomor(isi["no_hp"])
    if "catatan" in isi:
        nilai["catatan"] = str(isi["catatan"]).strip()
    if "aktif" in isi and isi["aktif"] not in ("ya", "tidak"):
        raise ValueError("Nilai aktif harus 'ya' atau 'tidak'.")
    nilai.update({"diubah_oleh": oleh, "diubah_pada": sekarang().isoformat(timespec="seconds")})
    edit_kolom(ws, [str(id_kontak)], nilai)
