"""Nomor surat keluar: membaca dan menulis register 'NOMOR SURAT KELUAR.xlsx' di Google Drive (satu sheet per tahun, mis. '2026'),
memberi nomor urut berikutnya, dan mencatat riwayat surat yang dibuat di tab 'SuratKeluar' pada Google Sheet CRM.
Format nomor: (nomor 3 digit)/JTI-AC/(kode)/(bulan romawi)/(2 digit tahun), mis. 049/JTI-AC/PNW/X/26."""
import io
import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import quote

import gspread

import drive_io
from sheets_io import pastikan_kolom

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SHEET_NATIVE = "application/vnd.google-apps.spreadsheet"
ROMAWI = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
KODE_PENAWARAN = "PNW"        # kode di nomor surat
KETERANGAN_PENAWARAN = "PNW"  # isi kolom Keterangan di register untuk surat penawaran harga (kode Penawaran di tabel kode register)
KOLOM_LOG = ["nomor", "tanggal", "customer", "perihal", "kode", "baris_register", "isi", "dibuat_oleh", "dibuat_pada", "diubah_oleh", "diubah_pada"]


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


SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"
_EPOCH = date(1899, 12, 30)


class _Sel:
    def __init__(self, v):
        self.value = v


class _Grid:
    """Isi satu sheet Google Sheets (list of list) dengan antarmuka mirip worksheet openpyxl: title, max_row, cell(r, c).value.
    Tanggal (kolom C) yang berupa nomor seri diubah menjadi datetime."""

    def __init__(self, title, values):
        self.title, self.v, self.max_row = title, values, len(values)

    def cell(self, r, c):
        baris = self.v[r - 1] if 0 < r <= len(self.v) else []
        v = baris[c - 1] if 0 < c <= len(baris) else None
        if c == 3 and isinstance(v, (int, float)) and not isinstance(v, bool) and 20000 < v < 80000:
            d = _EPOCH + timedelta(days=int(v))
            v = datetime(d.year, d.month, d.day)
        return _Sel(v)


def _q(teks):
    return quote(teks, safe="")


def _meta(sesi, file_id):
    return drive_io._periksa(drive_io._kirim(sesi, "GET", f"{drive_io.API}/files/{file_id}", params={
        "fields": "id,name,mimeType,modifiedTime,version", "supportsAllDrives": "true"}), "Membuka register nomor surat").json()


def _muat_native(sesi, file_id, tahun):
    """(sheetId, _Grid) sheet tahun pada Google Sheets asli."""
    j = drive_io._periksa(drive_io._kirim(sesi, "GET", f"{SHEETS}/{file_id}", params={"fields": "sheets.properties(sheetId,title)"}),
                          "Membaca daftar sheet register").json()
    props = {p["properties"]["title"]: p["properties"]["sheetId"] for p in j.get("sheets", [])}
    if str(tahun) not in props:
        raise RegisterError(f"Register belum punya sheet '{tahun}'. Tambahkan sheet tahun itu di register (salin dari sheet tahun lalu).")
    v = drive_io._periksa(drive_io._kirim(sesi, "GET", f"{SHEETS}/{file_id}/values/{_q(chr(39) + str(tahun) + chr(39))}", params={
        "valueRenderOption": "UNFORMATTED_VALUE", "dateTimeRenderOption": "SERIAL_NUMBER"}), f"Membaca sheet {tahun}").json()
    return props[str(tahun)], _Grid(str(tahun), v.get("values", []))


def _tulis_native(sesi, file_id, sheet_id, tahun, baris, nilai):
    rentang = f"'{tahun}'!B{baris}:F{baris}"
    drive_io._periksa(drive_io._kirim(sesi, "PUT", f"{SHEETS}/{file_id}/values/{_q(rentang)}", params={"valueInputOption": "RAW"},
                                      json={"values": [nilai]}), "Menulis nomor di register")
    drive_io._periksa(drive_io._kirim(sesi, "POST", f"{SHEETS}/{file_id}:batchUpdate", json={"requests": [{"repeatCell": {
        "range": {"sheetId": sheet_id, "startRowIndex": baris - 1, "endRowIndex": baris, "startColumnIndex": 2, "endColumnIndex": 3},
        "cell": {"userEnteredFormat": {"numberFormat": {"type": "DATE", "pattern": "dd/mm/yy"}}},
        "fields": "userEnteredFormat.numberFormat"}}]}), "Mengatur format tanggal")


def _ambil_native(sesi, file_id, tgl, kode, customer, keterangan, pic, percobaan):
    for _ in range(percobaan):
        sheet_id, grid = _muat_native(sesi, file_id, tgl.year)
        slot = cari_slot(grid, tgl.year)
        n, baris = slot["nomor"], slot["baris"]
        _tulis_native(sesi, file_id, sheet_id, tgl.year, baris,
                      [n, (tgl - _EPOCH).days, customer, keterangan, pic])
        # pemeriksaan ganda: bila orang lain menulis nomor yang sama pada saat bersamaan, yang barisnya lebih bawah mundur dan mengulang
        _, grid2 = _muat_native(sesi, file_id, tgl.year)
        kembar = [r for r in range(1, grid2.max_row + 1) if _angka(grid2.cell(r, 2).value) == n
                  and _tgl(grid2.cell(r, 3).value) is not None and _tgl(grid2.cell(r, 3).value).year == tgl.year
                  and not _kosong(grid2.cell(r, 4).value)]
        if len(kembar) > 1 and baris != min(kembar):
            drive_io._periksa(drive_io._kirim(sesi, "POST", f"{SHEETS}/{file_id}/values/{_q(chr(39) + str(tgl.year) + chr(39) + '!B' + str(baris) + ':F' + str(baris))}:clear",
                                              json={}), "Membatalkan nomor kembar")
            continue
        return format_nomor(n, kode, tgl), n, baris
    raise RegisterError("Register sedang diubah orang lain berulang kali. Coba lagi beberapa saat lagi.")


def _muat(sesi, file_id, tahun):
    import openpyxl
    meta = _meta(sesi, file_id)
    if meta.get("mimeType") != XLSX:
        raise RegisterError(f"Berkas register bertipe {meta.get('mimeType')}, bukan .xlsx.")
    wb = openpyxl.load_workbook(io.BytesIO(drive_io.unduh_file(sesi, file_id)))
    if str(tahun) not in wb.sheetnames:
        raise RegisterError(f"Register belum punya sheet '{tahun}'. Tambahkan sheet tahun itu di berkas register (salin dari sheet tahun lalu).")
    return meta, wb, wb[str(tahun)]


def intip(sesi, file_id, tahun):
    """Nomor dan baris berikutnya tanpa menulis apa pun."""
    if _meta(sesi, file_id).get("mimeType") == SHEET_NATIVE:
        return cari_slot(_muat_native(sesi, file_id, tahun)[1], tahun)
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
    diulang dari awal (sampai `percobaan` kali) supaya nomor tidak kembar. Mengembalikan (nomor_teks, n, baris).
    Mendukung Google Sheets asli (lewat Sheets API) maupun berkas .xlsx di Drive."""
    if _meta(sesi, file_id).get("mimeType") == SHEET_NATIVE:
        return _ambil_native(sesi, file_id, tgl, kode, customer, keterangan, pic, percobaan)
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


# ---------- daftar tanda tangan digital (tab 'TandaTangan' di Google Sheet CRM) ----------

KOLOM_TTD = ["id", "nama", "jabatan", "gambar", "dibuat_oleh", "dibuat_pada"]
BATAS_SEL = 45000      # batas satu sel Google Sheets 50.000 karakter


def kecilkan_gambar(data, lebar_maks=420):
    """Gambar tanda tangan (PNG/JPG, latar putih/transparan) -> PNG kecil berlatar transparan, base64 (muat di satu sel)."""
    import base64
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    # putih/hampir putih dijadikan transparan agar tanda tangan tidak menutupi tulisan di bawahnya
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            if a and r > 235 and g > 235 and b > 235:
                px[x, y] = (255, 255, 255, 0)
    kotak = im.getbbox()
    if kotak:
        im = im.crop(kotak)
    lebar = lebar_maks
    while True:
        k = im.copy()
        if k.width > lebar:
            k = k.resize((lebar, max(1, int(k.height * lebar / k.width))), Image.LANCZOS)
        buf = io.BytesIO()
        k.save(buf, "PNG", optimize=True)
        teks = base64.b64encode(buf.getvalue()).decode()
        if len(teks) <= BATAS_SEL or lebar <= 120:
            if len(teks) > BATAS_SEL:
                raise RegisterError("Gambar tanda tangan terlalu rumit untuk disimpan. Pakai gambar yang lebih sederhana.")
            return teks
        lebar = int(lebar * 0.8)


def ws_ttd(sh):
    try:
        ws = sh.worksheet("TandaTangan")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("TandaTangan", rows=100, cols=len(KOLOM_TTD))
        ws.update(range_name="A1", values=[KOLOM_TTD], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM_TTD)
    return ws


def baca_ttd(ws):
    return [r for r in ws.get_all_records(numericise_ignore=["all"]) if str(r.get("id", "")).strip()]


def simpan_ttd(ws, nama, jabatan, gambar_b64, oleh, waktu):
    ada = baca_ttd(ws)
    baru = max([int(r["id"]) for r in ada if str(r["id"]).isdigit()] + [0]) + 1
    header = ws.row_values(1)
    rec = {"id": str(baru), "nama": nama, "jabatan": jabatan, "gambar": gambar_b64, "dibuat_oleh": oleh, "dibuat_pada": waktu}
    ws.append_row([rec.get(k, "") for k in header], value_input_option="RAW")
    return baru


def hapus_ttd(ws, id_ttd):
    sel = ws.find(str(id_ttd), in_column=1)
    if sel:
        ws.delete_rows(sel.row)


# ---------- ubah surat yang sudah dibuat ----------

def ubah_riwayat(ws, nomor, customer, perihal, isi, oleh, waktu):
    """Perbarui baris riwayat bernomor `nomor` (nomor dan tanggal surat tidak berubah)."""
    sel = ws.find(nomor, in_column=1)
    if not sel:
        raise RegisterError(f"Surat {nomor} tidak ditemukan di riwayat aplikasi.")
    header = ws.row_values(1)
    nilai = {"customer": customer, "perihal": perihal, "isi": json.dumps(isi, ensure_ascii=False, default=str),
             "diubah_oleh": oleh, "diubah_pada": waktu}
    for k, v in nilai.items():
        if k in header:
            ws.update_cell(sel.row, header.index(k) + 1, v)


def ubah_customer_register(sesi, file_id, tahun, baris, nomor_urut, customer):
    """Ganti nama customer (kolom D) pada baris register bila baris itu masih bernomor `nomor_urut`.
    True bila ditulis; False bila register bukan Google Sheet asli atau barisnya sudah berbeda (tidak diubah)."""
    meta = _meta(sesi, file_id)
    if meta.get("mimeType") != SHEET_NATIVE:
        return False
    rentang = f"'{tahun}'!B{baris}:D{baris}"
    r = drive_io._periksa(drive_io._kirim(sesi, "GET", f"{SHEETS}/{file_id}/values/{_q(rentang)}",
                                           params={"valueRenderOption": "UNFORMATTED_VALUE"}), "Membaca baris register").json()
    nilai = (r.get("values") or [[]])[0]
    if not nilai or _angka(nilai[0]) != int(nomor_urut):
        return False
    sel_d = f"'{tahun}'!D{baris}"
    drive_io._periksa(drive_io._kirim(sesi, "PUT", f"{SHEETS}/{file_id}/values/{_q(sel_d)}", params={"valueInputOption": "RAW"},
                                      json={"values": [[customer]]}), "Mengubah customer di register")
    return True


# ---------- sinkron: surat di riwayat aplikasi yang belum ada di register ----------

def rencana_sinkron(ws, tahun, entri):
    """ws: sheet register (openpyxl atau _Grid). entri: [{'n', 'tgl'(date), 'customer', 'ket', 'pic'}].
    Mengembalikan (tulis, lewati): tulis = [(baris, entri)] untuk baris yang kosong (kolom Tanggal sampai PIC) dan bernomor sama;
    lewati = [(entri, alasan)]. Baris yang sudah terisi tidak pernah ditimpa."""
    awal = None
    for r in range(1, min(ws.max_row, 40) + 1):
        if "nomor" in str(ws.cell(r, 2).value or "").lower():
            awal = r + 1
            break
    if awal is None:
        raise RegisterError(f"Sheet '{ws.title}' tidak punya baris judul 'Nomor Surat' di kolom B.")
    r_akhir = awal - 1
    isi = {}
    for r in range(awal, ws.max_row + 1):
        t = _tgl(ws.cell(r, 3).value)
        if t is not None and t.year == tahun and not _kosong(ws.cell(r, 4).value):
            r_akhir = r
            isi[_angka(ws.cell(r, 2).value)] = str(ws.cell(r, 4).value).strip()
    tulis, lewati = [], []
    for e in sorted(entri, key=lambda x: x["n"]):
        if e["n"] in isi:
            lewati.append((e, "sudah ada di register" + ("" if isi[e["n"]].lower() == e["customer"].lower() else f" (atas nama {isi[e['n']]})")))
            continue
        baris = next((r for r in range(r_akhir + 1, ws.max_row + 1) if _angka(ws.cell(r, 2).value) == e["n"]
                      and all(_kosong(ws.cell(r, c).value) for c in range(3, 7))), None)
        if baris is None:
            lewati.append((e, "baris bernomor itu tidak ada atau tidak kosong di register"))
        else:
            tulis.append((baris, e))
    return tulis, lewati


def sinkron_register(sesi, file_id, tahun, entri, tulis_nyata=True):
    """Tulis surat riwayat yang belum ada di register tahun `tahun`. Mengembalikan (tulis, lewati) seperti rencana_sinkron.
    tulis_nyata=False hanya menghitung rencana (pratinjau)."""
    if _meta(sesi, file_id).get("mimeType") == SHEET_NATIVE:
        sheet_id, grid = _muat_native(sesi, file_id, tahun)
        tulis, lewati = rencana_sinkron(grid, tahun, entri)
        if tulis_nyata:
            for baris, e in tulis:
                _tulis_native(sesi, file_id, sheet_id, tahun, baris, [e["n"], (e["tgl"] - _EPOCH).days, e["customer"], e["ket"], e["pic"]])
        return tulis, lewati
    meta, wb, ws = _muat(sesi, file_id, tahun)
    tulis, lewati = rencana_sinkron(ws, tahun, entri)
    if tulis and tulis_nyata:
        for baris, e in tulis:
            ws.cell(baris, 3).value = datetime(e["tgl"].year, e["tgl"].month, e["tgl"].day)
            ws.cell(baris, 4).value = e["customer"]
            ws.cell(baris, 5).value = e["ket"]
            ws.cell(baris, 6).value = e["pic"]
        buf = io.BytesIO()
        wb.save(buf)
        if _meta(sesi, file_id).get("modifiedTime") != meta.get("modifiedTime"):
            raise RegisterError("Register diubah orang lain selama proses. Coba lagi.")
        _timpa(sesi, file_id, buf.getvalue())
    return tulis, lewati
