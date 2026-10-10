"""Pipeline penjualan (peluang / deal) di tab 'Deal' pada Google Sheet yang sama.
Tanpa Streamlit di sini, agar mudah diuji."""
import gspread
from sheets_io import edit_kolom
from tugas import hari_ini, sekarang

KOLOM = ["id", "id_pelanggan", "nama_customer", "nama_deal", "tahap", "nilai",
         "tgl_closing_perkiraan", "dibuat_oleh", "dibuat", "tgl_diperbarui"]
TAHAP = ["Lead", "Dihubungi", "Penawaran", "Negosiasi", "Menang", "Kalah"]
TERTUTUP = ("Menang", "Kalah")


def ws_deal(sh):
    """Tab 'Deal'; dibuat otomatis (hanya header) jika belum ada."""
    try:
        return sh.worksheet("Deal")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("Deal", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def tambah_deal(ws, rec):
    """rec: id_pelanggan, nama_customer, nama_deal, tahap, nilai, tgl_closing_perkiraan, dibuat_oleh."""
    if not str(rec.get("nama_deal", "")).strip():
        raise ValueError("Nama peluang wajib diisi.")
    if rec.get("tahap") not in TAHAP:
        raise ValueError("Tahap tidak valid.")
    try:
        nilai = int(rec.get("nilai", 0))
    except (TypeError, ValueError):
        raise ValueError("Nilai harus berupa angka.")
    if nilai < 0:
        raise ValueError("Nilai tidak boleh negatif.")
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor, "nilai": nilai,
           "dibuat": sekarang().isoformat(timespec="seconds"),
           "tgl_diperbarui": hari_ini().isoformat()}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor


def ubah_deal(ws, id_deal, isi):
    """Ubah tahap / nilai / perkiraan closing / nama. tgl_diperbarui ikut diisi otomatis."""
    boleh = {"tahap", "nilai", "tgl_closing_perkiraan", "nama_deal"}
    if set(isi) - boleh:
        raise ValueError("Kolom tidak boleh diubah: " + ", ".join(sorted(set(isi) - boleh)))
    if "tahap" in isi and isi["tahap"] not in TAHAP:
        raise ValueError("Tahap tidak valid.")
    edit_kolom(ws, [str(id_deal)], {**isi, "tgl_diperbarui": hari_ini().isoformat()})
