"""Riwayat interaksi (telepon, WhatsApp, kunjungan, ...) di tab 'Interaksi' pada Google Sheet yang sama.
Tanpa Streamlit di sini, agar mudah diuji."""
from datetime import datetime, timezone

import gspread

KOLOM = ["id", "tanggal", "id_pelanggan", "nama_customer", "jenis", "ringkasan", "hasil",
         "dicatat_oleh", "dibuat"]
JENIS = ["Telepon", "WhatsApp", "Email", "Kunjungan", "Rapat", "Lainnya"]


def ws_interaksi(sh):
    """Tab 'Interaksi'; dibuat otomatis (hanya header) jika belum ada."""
    try:
        return sh.worksheet("Interaksi")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("Interaksi", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def tambah_interaksi(ws, rec):
    """rec: tanggal (teks YYYY-MM-DD), id_pelanggan, nama_customer, jenis, ringkasan, hasil, dicatat_oleh."""
    if not str(rec.get("ringkasan", "")).strip():
        raise ValueError("Ringkasan wajib diisi.")
    if rec.get("jenis") not in JENIS:
        raise ValueError("Jenis interaksi tidak valid.")
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor,
           "dibuat": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor
