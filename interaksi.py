"""Riwayat interaksi (telepon, WhatsApp, kunjungan, ...) di tab 'Interaksi' pada Google Sheet yang sama.
Tanpa Streamlit di sini, agar mudah diuji."""
from datetime import date, datetime, timezone

import gspread
from sheets_io import edit_kolom, pastikan_kolom

KOLOM = ["id", "tanggal", "id_pelanggan", "nama_customer", "jenis", "nama_pic", "jabatan_pic", "lokasi",
         "ringkasan", "hasil", "dicatat_oleh", "dibuat", "diubah_oleh", "diubah_pada"]
JENIS = ["Telepon", "WhatsApp", "Email", "Kunjungan", "Rapat", "Lainnya"]


def _sekarang():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def info_kontak(nama_pic, jabatan_pic, lokasi):
    """Teks ringkas, mis. 'PIC: Budi (Manajer) · Lokasi: Kantor Bekasi'. Kosong jika semuanya kosong."""
    nama, jabatan, tempat = str(nama_pic).strip(), str(jabatan_pic).strip(), str(lokasi).strip()
    bagian = []
    if nama:
        bagian.append(f"PIC: {nama}" + (f" ({jabatan})" if jabatan else ""))
    elif jabatan:
        bagian.append(f"Jabatan PIC: {jabatan}")
    if tempat:
        bagian.append(f"Lokasi: {tempat}")
    return " · ".join(bagian)


def ws_interaksi(sh):
    """Tab 'Interaksi'; dibuat otomatis jika belum ada. Sheet lama otomatis diberi kolom baru."""
    try:
        ws = sh.worksheet("Interaksi")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("Interaksi", rows=1000, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def tambah_interaksi(ws, rec):
    """rec: tanggal (YYYY-MM-DD), id_pelanggan, nama_customer, jenis, ringkasan, hasil, dicatat_oleh,
    serta (opsional) nama_pic, jabatan_pic, lokasi."""
    if not str(rec.get("ringkasan", "")).strip():
        raise ValueError("Ringkasan wajib diisi.")
    if rec.get("jenis") not in JENIS:
        raise ValueError("Jenis interaksi tidak valid.")
    header = ws.row_values(1)
    ids = ws.col_values(header.index("id") + 1)[1:]
    nomor = max((int(i) for i in ids if str(i).isdigit()), default=0) + 1
    rec = {**rec, "id": nomor, "dibuat": _sekarang()}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return nomor


def ubah_interaksi(ws, id_interaksi, isi, oleh):
    """Ubah tanggal / jenis / PIC / jabatan / lokasi / ringkasan / hasil. Siapa dan kapan mengubah dicatat."""
    boleh = {"tanggal", "jenis", "nama_pic", "jabatan_pic", "lokasi", "ringkasan", "hasil"}
    if set(isi) - boleh:
        raise ValueError("Kolom tidak boleh diubah: " + ", ".join(sorted(set(isi) - boleh)))
    if "ringkasan" in isi and not str(isi["ringkasan"]).strip():
        raise ValueError("Ringkasan wajib diisi.")
    if "jenis" in isi and isi["jenis"] not in JENIS:
        raise ValueError("Jenis interaksi tidak valid.")
    if "tanggal" in isi:
        try:
            date.fromisoformat(str(isi["tanggal"]))
        except ValueError:
            raise ValueError("Tanggal tidak valid.")
    edit_kolom(ws, [str(id_interaksi)], {**isi, "diubah_oleh": oleh, "diubah_pada": _sekarang()})
