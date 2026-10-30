"""Nomor surat keluar: membaca dan menulis register 'NOMOR SURAT KELUAR.xlsx' di Google Drive (satu sheet per tahun, mis. '2026'),
memberi nomor urut berikutnya, dan mencatat riwayat surat yang dibuat di tab 'SuratKeluar' pada Google Sheet CRM.
Format nomor: (nomor 3 digit)/JTI-AC/(kode)/(bulan romawi)/(2 digit tahun), mis. 049/JTI-AC/PNW/X/26."""
import io
import json
import re
from datetime import date, datetime

import gspread

import drive_io
from sheets_io import pastikan_kolom

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SHEET_NATIVE = "application/vnd.google-apps.spreadsheet"
ROMAWI = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
KODE_PENAWARAN = "PNW"        # kode di nomor surat
KETERANGAN_PENAWARAN = "SPH"  # isi kolom Keterangan di register untuk surat penawaran harga (sesuai kebiasaan di register)
KOLOM_LOG = ["nomor", "tanggal", "customer", "perihal", "kode", "baris_register", "isi", "dibuat_oleh", "dibuat_pada"]


class RegisterError(Exception):
    pass


def format_nomor(n, kode, tgl):
    return f"{int(n):03d}/JTI-AC/{kode}/{ROMAWI[tgl.month - 1]}/{tgl.year % 100:02d}"


def id_berkas(teks):
    """ID berkas dari ID polos atau alamat Drive/Sheets (.../d/<ID>/...)."""
    t = str(teks).strip()
    m = re.search(r"/d/([A-Za-z0-9_-]+)", t) or re.search(r"[?&]id=([A-Za-z0-9_-]+)", t)
    return m.group(1) if m else t


def _angka(x):
    try:
        return int(float(str(x).strip().replace(",", ".")))
    except (TypeError, ValueError):
        return None


def _tgl(x):
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    return None


def _kosong(x):
    return x is None or str(x).strip() == ""


def cari_slot(ws, tahun):
    """Baris dan nomor berikutnya di sheet satu tahun. Mengembalikan {'nomor', 'baris', 'terakhir': [...]}.
    Nomor berikutnya = nomor baris terakhir yang bertanggal `tahun` + 1; barisnya tepat di bawahnya (harus kosong di kolom
    Tanggal sampai PIC). Sisa data tahun lama di bawah tidak disentuh."""
    awal = None
    for r in range(1, min(ws.max_row, 40) + 1):
        if "nomor" in str(ws.cell(r, 2).value or "").lower():
            awal = r + 1
            break
    if awal is None:
        raise RegisterError(f"Sheet '{ws.title}' tidak punya baris judul 'Nomor Surat' di kolom B.")
    terpakai = []
    for r in range(awal, ws.max_row + 1):
        t = _tgl(ws.cell(r, 3).value)
        if t is not None and t.year == tahun and not _kosong(ws.cell(r, 4).value):
            terpakai.append((r, _angka(ws.cell(r, 2).value), t, str(ws.cell(r, 4).value).strip(),
                             str(ws.cell(r, 5).value or "").strip(), str(ws.cell(r, 6).value or "").strip()))
    if terpakai:
        r_akhir, no_akhir, _, _, _, _ = terpakai[-1]
        if no_akhir is None:
            raise RegisterError(f"Nomor di baris {r_akhir} sheet '{ws.title}' bukan angka, nomor berikutnya tidak bisa ditentukan.")
        baris, nomor = r_akhir + 1, no_akhir + 1
    else:
        baris, nomor = awal, 1
    if any(not _kosong(ws.cell(baris, c).value) for c in range(3, 7)):
        raise RegisterError(f"Baris {baris} sheet '{ws.title}' sudah terisi (bukan baris kosong berikutnya). Periksa register.")
    return {"nomor": nomor, "baris": baris,
            "terakhir": [{"baris": r, "nomor": n, "tanggal": t.isoformat(), "customer": c, "keterangan": k, "pic": p}
                         for r, n, t, c, k, p in terpakai[-10:]]}


def _muat(sesi, file_id, tahun):
    import openpyxl
    meta = drive_io._periksa(drive_io._kirim(sesi, "GET", f"{drive_io.API}/files/{file_id}", params={
        "fields": "id,name,mimeType,modifiedTime,version", "supportsAllDrives": "true"}), "Membuka register nomor surat").json()
    if meta.get("mimeType") == SHEET_NATIVE:
        raise RegisterError("Register berupa Google Sheets asli, sedangkan fitur ini membaca berkas Excel (.xlsx) di Drive.")
    if meta.get("mimeType") != XLSX:
        raise RegisterError(f"Berkas register bertipe {meta.get('mimeType')}, bukan .xlsx.")
    wb = openpyxl.load_workbook(io.BytesIO(drive_io.unduh_file(sesi, file_id)))
    if str(tahun) not in wb.sheetnames:
        raise RegisterError(f"Register belum punya sheet '{tahun}'. Tambahkan sheet tahun itu di berkas register (salin dari sheet tahun lalu).")
    return meta, wb, wb[str(tahun)]


def intip(sesi, file_id, tahun):
    """Nomor dan baris berikutnya tanpa menulis apa pun."""
    meta, wb, ws = _muat(sesi, file_id, tahun)
    return cari_slot(ws, tahun)


def _timpa(sesi, file_id, data):
    r = drive_io._periksa(drive_io._kirim(
        sesi, "PATCH", f"{drive_io.UNGGAH}/{file_id}",
        params={"uploadType": "resumable", "supportsAllDrives": "true", "fields": "id"},
        headers={"X-Upload-Content-Type": XLSX, "X-Upload-Content-Length": str(len(data))}, json={}), "Menyiapkan penyimpanan register")
    lokasi = r.headers.get("Location")
    if not lokasi:
        raise RegisterError("Google Drive tidak memberi alamat unggahan.")
    drive_io._periksa(drive_io._kirim(sesi, "PUT", lokasi, data=data, headers={"Content-Type": XLSX}), "Menyimpan register")


def ambil_nomor(sesi, file_id, tgl, kode, customer, keterangan, pic, percobaan=3):
    """Ambil nomor berikutnya dan tulis barisnya di register (sheet tahun `tgl`). Bila berkas diubah orang lain selama proses,
    diulang dari awal (sampai `percobaan` kali) supaya nomor tidak kembar. Mengembalikan (nomor_teks, n, baris)."""
    for _ in range(percobaan):
        meta, wb, ws = _muat(sesi, file_id, tgl.year)
        slot = cari_slot(ws, tgl.year)
        n, baris = slot["nomor"], slot["baris"]
        ws.cell(baris, 2).value = n
        ws.cell(baris, 3).value = datetime(tgl.year, tgl.month, tgl.day)
        ws.cell(baris, 4).value = customer
        ws.cell(baris, 5).value = keterangan
        ws.cell(baris, 6).value = pic
        buf = io.BytesIO()
        wb.save(buf)
        sekarang_meta = drive_io._periksa(drive_io._kirim(sesi, "GET", f"{drive_io.API}/files/{file_id}", params={
            "fields": "modifiedTime", "supportsAllDrives": "true"}), "Memeriksa register").json()
        if sekarang_meta.get("modifiedTime") != meta.get("modifiedTime"):
            continue   # ada yang mengubah berkas sejak dibaca: baca ulang
        _timpa(sesi, file_id, buf.getvalue())
        return format_nomor(n, kode, tgl), n, baris
    raise RegisterError("Register sedang diubah orang lain berulang kali. Coba lagi beberapa saat lagi.")


# ---------- riwayat surat di Google Sheet CRM ----------

def ws_surat(sh):
    try:
        ws = sh.worksheet("SuratKeluar")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("SuratKeluar", rows=500, cols=len(KOLOM_LOG))
        ws.update(range_name="A1", values=[KOLOM_LOG], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM_LOG)
    return ws


def simpan_riwayat(ws, nomor, tgl, customer, perihal, kode, baris, isi, oleh, waktu):
    header = ws.row_values(1)
    rec = {"nomor": nomor, "tanggal": tgl.isoformat(), "customer": customer, "perihal": perihal, "kode": kode,
           "baris_register": str(baris), "isi": json.dumps(isi, ensure_ascii=False, default=str), "dibuat_oleh": oleh, "dibuat_pada": waktu}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")


def baca_riwayat(ws):
    return [r for r in ws.get_all_records(numericise_ignore=["all"]) if str(r.get("nomor", "")).strip()]
