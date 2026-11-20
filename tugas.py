"""Tugas follow-up di tab 'Tugas' pada Google Sheet yang sama (tanpa Streamlit, agar mudah diuji)."""
from datetime import date, datetime, timedelta, timezone

try:
    import gspread
except ImportError:   # PC uploader tanpa gspread: hanya sekarang() yang dipakai
    gspread = None
from sheets_io import edit_kolom, pastikan_kolom

KOLOM = ["id", "id_pelanggan", "nama_customer", "judul", "jatuh_tempo", "status",
         "ditugaskan_ke", "dibuat_oleh", "dibuat", "selesai_pada", "diubah_oleh", "diubah_pada", "lampiran", "kategori"]
KATEGORI_INTERNAL = ["Keuangan", "Manajemen", "HCM", "Umum", "Lainnya"]   # tugas tanpa customer
MAKS_LAMPIRAN = 5   # file pendukung per tugas
WIB = timezone(timedelta(hours=7))  # server Streamlit memakai UTC; tanggal tugas mengikuti WIB


def sekarang():
    return datetime.now(WIB)


def hari_ini():
    return sekarang().date()


def ws_tugas(sh):
    """Tab 'Tugas'; dibuat otomatis jika belum ada. Sheet lama otomatis diberi kolom baru."""
    try:
        ws = sh.worksheet("Tugas")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("Tugas", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def tambah_tugas(ws, rec):
    """rec: id_pelanggan, nama_customer, judul, jatuh_tempo (YYYY-MM-DD), ditugaskan_ke, dibuat_oleh, lampiran (opsional, JSON)."""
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


def ubah_tugas(ws, id_tugas, isi, oleh):
    """Ubah judul / jatuh tempo / penanggung jawab / status. Sertakan 'status' hanya jika berubah:
    ke 'selesai' mengisi selesai_pada, ke 'belum' mengosongkannya. Siapa dan kapan mengubah dicatat."""
    boleh = {"judul", "jatuh_tempo", "ditugaskan_ke", "status", "lampiran", "kategori"}
    if set(isi) - boleh:
        raise ValueError("Kolom tidak boleh diubah: " + ", ".join(sorted(set(isi) - boleh)))
    if "judul" in isi and not str(isi["judul"]).strip():
        raise ValueError("Judul tugas wajib diisi.")
    if "jatuh_tempo" in isi:
        try:
            date.fromisoformat(str(isi["jatuh_tempo"]))
        except ValueError:
            raise ValueError("Tanggal jatuh tempo tidak valid.")
    if "status" in isi and isi["status"] not in ("belum", "selesai"):
        raise ValueError("Status tidak valid.")
    nilai = dict(isi)
    if "status" in isi:
        nilai["selesai_pada"] = sekarang().isoformat(timespec="seconds") if isi["status"] == "selesai" else ""
    nilai.update({"diubah_oleh": oleh, "diubah_pada": sekarang().isoformat(timespec="seconds")})
    edit_kolom(ws, [str(id_tugas)], nilai)
