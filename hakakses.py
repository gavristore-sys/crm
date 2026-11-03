"""Hak akses pengguna: menu yang ditampilkan dan hak atas data (lihat, input, edit, hapus).
Pengaturan disimpan di tab 'HakAkses' pada Google Sheet yang sama (satu baris per username).
Pengguna tanpa pengaturan memakai hak bawaan menurut perannya. Admin selalu punya semua menu dan semua hak.
Tanpa Streamlit di sini, agar mudah diuji."""
import gspread
from sheets_io import edit_kolom, pastikan_kolom
from tugas import sekarang

MENU = ["Catat Cepat Interaksi", "Pelanggan", "Aktivitas", "Grup", "Tambah pelanggan", "Tugas Internal", "Keluhan", "Dokumen", "Penjualan & Pengiriman", "Pipeline", "Surat Keluar", "Kalkulasi Harga"]
KOLOM = ["username", "menu", "input", "edit", "hapus", "berlaku", "diubah_oleh", "diubah_pada"]
_YA = "ya"
MENU_KHUSUS_ADMIN = {"Kalkulasi Harga"}   # memuat HPP dan margin: hanya admin, atau pengguna yang diberi hak eksplisit
_MENU_UMUM = [m for m in MENU if m not in MENU_KHUSUS_ADMIN]


def ws_hak(sh):
    """Tab 'HakAkses'; dibuat otomatis jika belum ada."""
    try:
        ws = sh.worksheet("HakAkses")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("HakAkses", rows=200, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    """{username huruf kecil: baris} untuk pengaturan yang masih berlaku."""
    hasil = {}
    for r in ws.get_all_records(numericise_ignore=["all"]):
        u = str(r.get("username", "")).strip()
        if u and str(r.get("berlaku", _YA)).strip().lower() != "tidak":
            hasil[u.lower()] = r
    return hasil


def _ya(x):
    return str(x).strip().lower() == _YA


def hak_efektif(peran, rec=None):
    """Hak yang berlaku untuk satu pengguna.
    menu: daftar menu yang tampil; input / edit: boleh menambah / mengubah data;
    hapus_semua: boleh menghapus data siapa pun; hapus_sendiri: hanya menghapus data yang ia buat sendiri;
    eksplisit: True bila diatur admin (bukan bawaan peran)."""
    peran = str(peran or "").strip().lower()
    if peran == "admin":
        return {"menu": list(MENU), "input": True, "edit": True, "hapus_semua": True, "hapus_sendiri": True,
                "eksplisit": False, "admin": True}
    if rec:
        nama_lama = {"Surat Jalan": "Penjualan & Pengiriman", "Tugas": "Tugas Internal", "Catat cepat": "Catat Cepat Interaksi"}
        menu = [nama_lama.get(m, m) for m in str(rec.get("menu", "")).split("|")]   # nama lama menu tetap terbaca
        menu = [m for m in menu if m in MENU]
        if "Pelanggan" in menu and "Aktivitas" not in menu:   # menu Aktivitas (tugas, interaksi, keluhan, kontak, peluang) dulu bagian Pelanggan
            menu.insert(menu.index("Pelanggan") + 1, "Aktivitas")
        hapus = _ya(rec.get("hapus", ""))
        return {"menu": menu, "input": _ya(rec.get("input", "")), "edit": _ya(rec.get("edit", "")),
                "hapus_semua": hapus, "hapus_sendiri": hapus, "eksplisit": True, "admin": False}
    if peran == "staf":  # bawaan: semua menu umum, boleh input dan ubah, hapus hanya milik sendiri
        return {"menu": list(_MENU_UMUM), "input": True, "edit": True, "hapus_semua": False, "hapus_sendiri": True,
                "eksplisit": False, "admin": False}
    return {"menu": list(_MENU_UMUM), "input": False, "edit": False, "hapus_semua": False, "hapus_sendiri": False,
            "eksplisit": False, "admin": False}  # peran 'lihat' dan lainnya: hanya melihat


def ringkas_hak(h):
    """'lihat, input, edit, hapus' dari hasil hak_efektif."""
    bagian = ["lihat"]
    if h["input"]:
        bagian.append("input")
    if h["edit"]:
        bagian.append("edit")
    if h["hapus_semua"]:
        bagian.append("hapus")
    elif h["hapus_sendiri"]:
        bagian.append("hapus (milik sendiri)")
    return ", ".join(bagian)


def simpan_hak(ws, username, menu, boleh_input, boleh_edit, boleh_hapus, oleh):
    """Simpan (atau perbarui) pengaturan hak satu username."""
    username = str(username).strip()
    if not username:
        raise ValueError("Username kosong.")
    menu = [m for m in menu if m in MENU]
    nilai = {"menu": "|".join(menu), "input": _YA if boleh_input else "tidak", "edit": _YA if boleh_edit else "tidak",
             "hapus": _YA if boleh_hapus else "tidak", "berlaku": _YA, "diubah_oleh": oleh,
             "diubah_pada": sekarang().isoformat(timespec="seconds")}
    pastikan_kolom(ws, KOLOM)
    ada = {str(r.get("username", "")).strip().lower(): str(r.get("username", "")).strip()
           for r in ws.get_all_records(numericise_ignore=["all"])}
    if username.lower() in ada:
        edit_kolom(ws, [ada[username.lower()]], nilai, kolom_kunci="username")
    else:
        header = ws.row_values(1)
        ws.append_row([({**nilai, "username": username}).get(k, "") for k in header], value_input_option="RAW")


def hapus_hak(ws, username):
    """Kembalikan ke hak bawaan peran (pengaturan ditandai tidak berlaku; barisnya tetap ada sebagai jejak)."""
    pastikan_kolom(ws, KOLOM)
    for r in ws.get_all_records(numericise_ignore=["all"]):
        if str(r.get("username", "")).strip().lower() == str(username).strip().lower():
            edit_kolom(ws, [str(r["username"]).strip()], {"berlaku": "tidak"}, kolom_kunci="username")
            return
