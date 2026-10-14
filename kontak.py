"""Buku kontak PIC per customer di tab 'Kontak' pada Google Sheet yang sama.
Tanpa Streamlit di sini, agar mudah diuji."""
from urllib.parse import quote

import gspread
from crm_data import kunci_nama
from sheets_io import edit_kolom, pastikan_kolom
from tugas import sekarang
from wa import normalisasi_nomor

KOLOM = ["id", "nama_customer", "nama_pic", "jabatan", "no_hp", "catatan", "aktif",
         "cakupan", "kd_group", "customer_lain",
         "dibuat_oleh", "dibuat", "diubah_oleh", "diubah_pada"]

# Berapa customer yang ditangani PIC. 'nama_customer' adalah customer tempat kontak dicatat (pemilik).
SATU, BEBERAPA, GRUP = "Satu customer", "Beberapa customer", "Semua customer di satu grup"
CAKUPAN = [SATU, BEBERAPA, GRUP]
PEMISAH = " | "  # pemisah nama customer di kolom customer_lain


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


def daftar_customer(lain):
    """Daftar nama customer unik dari teks 'A | B | C' atau list."""
    bagian = lain.split("|") if isinstance(lain, str) else list(lain or [])
    hasil, lihat = [], set()
    for x in bagian:
        x = _rapi(x)
        if x and kunci_nama(x) not in lihat:
            lihat.add(kunci_nama(x))
            hasil.append(x)
    return hasil


def _cek_cakupan(cakupan, kd_group, lain, pemilik):
    """Validasi dan rapikan cakupan -> (cakupan, kd_group, customer_lain) siap disimpan."""
    cakupan = _rapi(cakupan) or SATU
    if cakupan not in CAKUPAN:
        raise ValueError("Cakupan tidak valid.")
    if cakupan == GRUP:
        kd = _rapi(kd_group)
        if not kd:
            raise ValueError("Pilih grup yang ditangani PIC ini (customer ini mungkin belum punya kode grup).")
        return cakupan, kd, ""
    if cakupan == BEBERAPA:
        lain = [x for x in daftar_customer(lain) if kunci_nama(x) != kunci_nama(pemilik)]
        if not lain:
            raise ValueError("Pilih minimal satu customer lain, atau ubah cakupan menjadi 'Satu customer'.")
        return cakupan, "", PEMISAH.join(lain)
    return SATU, "", ""


def berlaku(rec, kunci_c, grup_c):
    """Apakah kontak ini tampil di customer dengan kunci_c yang berada di grup-grup grup_c (set kode)?
    Selalu tampil di customer tempat kontak dicatat. Data lama tanpa cakupan = satu customer."""
    if kunci_nama(rec.get("nama_customer", "")) == kunci_c:
        return True
    cakupan = _rapi(rec.get("cakupan", ""))
    if cakupan == GRUP:
        return _rapi(rec.get("kd_group", "")) in grup_c
    if cakupan == BEBERAPA:
        return kunci_c in {kunci_nama(x) for x in daftar_customer(rec.get("customer_lain", ""))}
    return False


def uraikan_cakupan(rec):
    """Teks singkat cakupan untuk ditampilkan; kosong bila hanya satu customer."""
    cakupan = _rapi(rec.get("cakupan", ""))
    if cakupan == GRUP:
        return f"Menangani semua customer di grup {_rapi(rec.get('kd_group', ''))}"
    if cakupan == BEBERAPA:
        nama = [_rapi(rec.get("nama_customer", ""))] + daftar_customer(rec.get("customer_lain", ""))
        teks = ", ".join(nama[:3]) + (f" dan {len(nama) - 3} lainnya" if len(nama) > 3 else "")
        return f"Menangani {len(nama)} customer: {teks}"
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
    cakupan, kd_group, lain = _cek_cakupan(rec.get("cakupan", ""), rec.get("kd_group", ""),
                                           rec.get("customer_lain", ""), cust)
    kc = kunci_nama(cust)
    for k in baca(ws):
        if (kunci_nama(k.get("nama_customer", "")) == kc and _rapi(k.get("nama_pic", "")).lower() == nama.lower()
                and str(k.get("aktif", "")).strip().lower() != "tidak"):
            raise ValueError(f"{nama} sudah ada di buku kontak customer ini. Gunakan 'Ubah kontak'.")
    pastikan_kolom(ws, KOLOM)  # tab lama / objek sheet yang tersimpan di cache bisa belum punya kolom baru
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor, "nama_customer": cust, "nama_pic": nama, "jabatan": _rapi(rec.get("jabatan", "")),
           "no_hp": hp, "catatan": str(rec.get("catatan", "")).strip(), "aktif": "ya",
           "cakupan": cakupan, "kd_group": kd_group, "customer_lain": lain,
           "dibuat": sekarang().isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor


def ubah_kontak(ws, id_kontak, isi, oleh, pemilik=""):
    """Ubah nama / jabatan / no_hp / catatan / aktif ('ya' atau 'tidak'). Kontak tidak dihapus, hanya
    dinonaktifkan (misalnya PIC pindah kerja), supaya riwayatnya tetap ada."""
    boleh = {"nama_pic", "jabatan", "no_hp", "catatan", "aktif", "cakupan", "kd_group", "customer_lain"}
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
    if ("kd_group" in isi or "customer_lain" in isi) and "cakupan" not in isi:
        raise ValueError("Sertakan 'cakupan' bila mengubah grup atau customer lain.")
    if "cakupan" in isi:  # ketiga kolom cakupan selalu ditulis bersama
        nilai["cakupan"], nilai["kd_group"], nilai["customer_lain"] = _cek_cakupan(
            isi["cakupan"], isi.get("kd_group", ""), isi.get("customer_lain", ""), pemilik)
    if "aktif" in isi and isi["aktif"] not in ("ya", "tidak"):
        raise ValueError("Nilai aktif harus 'ya' atau 'tidak'.")
    nilai.update({"diubah_oleh": oleh, "diubah_pada": sekarang().isoformat(timespec="seconds")})
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(id_kontak)], nilai)
