"""Daftar staf penerima WhatsApp (nama + nomor) yang dikelola admin, di tab 'StafWA' pada Google Sheet yang sama.
Dipakai untuk memilih staf admin yang dikirimi PO dan bukti pembayaran. Tanpa Streamlit di sini."""
import gspread
from sheets_io import edit_kolom, pastikan_kolom
from tugas import sekarang
from wa import normalisasi_nomor

KOLOM = ["nama", "no_wa", "aktif", "dibuat_oleh", "dibuat"]


def ws_staf(sh):
    """Tab 'StafWA'; dibuat otomatis jika belum ada."""
    try:
        ws = sh.worksheet("StafWA")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("StafWA", rows=100, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    """Staf aktif: [{'nama', 'no_wa'}]."""
    hasil = []
    for r in ws.get_all_records(numericise_ignore=["all"]):
        if str(r.get("aktif", "ya")).strip().lower() != "tidak" and str(r.get("no_wa", "")).strip():
            hasil.append({"nama": " ".join(str(r.get("nama", "")).split()), "no_wa": str(r["no_wa"]).strip()})
    return hasil


def tambah_staf(ws, nama, nomor, oleh):
    nama = " ".join(str(nama).split())
    if not nama:
        raise ValueError("Nama staf wajib diisi.")
    no = normalisasi_nomor(nomor)  # ValueError bila nomor tidak wajar
    if not no:
        raise ValueError("Nomor WhatsApp wajib diisi.")
    if any(s["no_wa"] == no for s in baca(ws)):
        raise ValueError("Nomor itu sudah ada di daftar staf.")
    pastikan_kolom(ws, KOLOM)
    header = ws.row_values(1)
    rec = {"nama": nama, "no_wa": no, "aktif": "ya", "dibuat_oleh": oleh, "dibuat": sekarang().isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")


def nonaktifkan_staf(ws, nomor):
    """Hapus lunak: staf tidak muncul lagi di pilihan, barisnya tetap ada."""
    pastikan_kolom(ws, KOLOM)
    edit_kolom(ws, [str(nomor)], {"aktif": "tidak"}, kolom_kunci="no_wa")
