"""Tugas follow-up di tab 'Tugas' pada Google Sheet yang sama (tanpa Streamlit, agar mudah diuji)."""
from datetime import datetime, timedelta, timezone

import gspread
from sheets_io import edit_kolom

KOLOM = ["id", "id_pelanggan", "nama_customer", "judul", "jatuh_tempo", "status",
         "ditugaskan_ke", "dibuat_oleh", "dibuat", "selesai_pada"]
WIB = timezone(timedelta(hours=7))  # server Streamlit memakai UTC; tanggal tugas mengikuti WIB


def sekarang():
    return datetime.now(WIB)


def hari_ini():
    return sekarang().date()


def ws_tugas(sh):
    """Tab 'Tugas'; dibuat otomatis (hanya header) jika belum ada."""
    try:
        return sh.worksheet("Tugas")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("Tugas", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def tambah_tugas(ws, rec):
    """rec: id_pelanggan, nama_customer, judul, jatuh_tempo (YYYY-MM-DD), ditugaskan_ke, dibuat_oleh."""
    if not str(rec.get("judul", "")).strip():
        raise ValueError("Judul tugas wajib diisi.")
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor, "status": "belum",
           "dibuat": sekarang().isoformat(timespec="seconds")}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor


def selesaikan(ws, id_tugas):
    edit_kolom(ws, [str(id_tugas)], {"status": "selesai",
                                     "selesai_pada": sekarang().isoformat(timespec="seconds")})
