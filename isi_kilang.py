"""Data Isi Kilang & AMU Pertamina Cilacap: dibaca dari Google Sheet (satu tab = satu SO, dipecah per nota).

Semua tab yang punya baris judul kolom 'No mobil' + 'volume' dibaca (tab REKAP dan sejenisnya dilewati).
Kolom 'Stok Masuk ke' baru ada mulai tab November 2026, jadi tidak wajib untuk tab lama.
- 'Vol SO': baris pertama (tanpa mobil) = nota awal, judul nota = teks baris paling atas tab; baris Vol SO berikutnya
  = tambahan nota, menjadi nota tersendiri (keterangannya jadi judul), rit di bawahnya milik nota itu.
- 'volume': kg per rit (format Indonesia '18.210'); 'isi tgl': tanggal isi (tab lama tanpa kolom ini memakai tanggal di judul tab).
- Tab lama tanpa kolom Vol SO: volume SO diambil dari baris Total. Sisa dihitung ulang per nota.
"""
import re

import stok_harian as skh

BULAN = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "mei": 5, "jun": 6, "juni": 6, "jul": 7, "juli": 7, "agu": 8, "agt": 8,
         "agustus": 8, "sep": 9, "sept": 9, "september": 9, "okt": 10, "oktober": 10, "nov": 11, "november": 11,
         "des": 12, "desember": 12, "januari": 1, "februari": 2, "maret": 3, "april": 4}
_PLAT = re.compile(r"^[A-Z]{1,2}\s*\d{1,4}\s*[A-Z]{0,3}$")


def _tanggal_dari_teks(teks):
    """Tanggal pertama dalam teks: '... 11-12-2024' atau '9 des 2024'/'08 Juli 2025' -> ISO; kalau tidak ada ''."""
    t = str(teks or "")
    m = re.search(r"\d{1,2}[-/.]\d{1,2}[-/.]\d{4}", t)
    if m:
        return skh.tanggal_iso(m.group(0))
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", t)
    if m and m.group(2).lower() in BULAN:
        import datetime
        try:
            return datetime.date(int(m.group(3)), BULAN[m.group(2).lower()], int(m.group(1))).isoformat()
        except ValueError:
            return ""
    return ""


def parse_tab(judul_tab, nilai):
    """Satu tab -> daftar nota (nota awal + tiap tambahan nota); [] kalau bukan tab pengisian."""
    nilai = [list(r) for r in nilai]
    ih = next((i for i, r in enumerate(nilai)
               if {"no mobil", "volume"} <= {str(c).strip().lower() for c in r}), None)
    if ih is None:
        return []
    judul_baris = next((str(c).strip() for r in nilai[:ih] for c in r if str(c).strip()), "")
    kol = {str(c).strip().lower(): j for j, c in enumerate(nilai[ih]) if str(c).strip()}
    jm, jv = kol["no mobil"], kol["volume"]
    jso, jsup = kol.get("vol so", -1), kol.get("supir", -1)
    jtgl, jun = kol.get("isi tgl", -1), kol.get("unit", -1)
    jmasuk = kol.get("stok masuk ke", -1)
    jlok = kol.get("lokasi isi", -1)   # Kilang / AMU; kolom ini baru ada mulai input dari web (kosong di data lama)
    jtuj = kol.get("tujuan", -1)
    tgl_bawaan = _tanggal_dari_teks(judul_baris) or _tanggal_dari_teks(judul_tab)

    def ambil(r, j):
        return str(r[j]).strip() if 0 <= j < len(r) else ""

    segs = []   # satu segmen = satu nota: nota awal, lalu tiap baris 'tambahan nota ...'

    def seg_baru(judul, so):
        segs.append({"judul": judul, "so": so, "baris": []})
        return segs[-1]

    cur = None
    for r in nilai[ih + 1:]:
        if r and str(r[0]).strip().lower().startswith("total"):
            continue
        mobil = ambil(r, jm).upper()
        kg = skh.angka_id(ambil(r, jv))
        so = skh.angka_id(ambil(r, jso)) if jso >= 0 else 0.0
        if so > 0 and kg > 0 and not _PLAT.match(mobil):
            continue   # baris total tanpa label (Vol SO + total volume), bukan nota baru
        if so > 0:
            if cur is None:
                cur = seg_baru(judul_baris or judul_tab, so)
            else:
                ket = " ".join(str(c).strip() for j, c in enumerate(r)
                               if str(c).strip() and j not in (0, jso) and not re.fullmatch(r"[\d.,\-\s]+", str(c).strip()))
                cur = seg_baru(ket or "Tambahan nota", so)
        if mobil and _PLAT.match(mobil) and kg > 0:
            if cur is None:
                cur = seg_baru(judul_baris or judul_tab, 0.0)
            cur["baris"].append({
                "tanggal": skh.tanggal_iso(ambil(r, jtgl)) or tgl_bawaan,
                "mobil": mobil, "supir": ambil(r, jsup).title(), "kg": kg,
                "unit": ambil(r, jun), "stok_masuk": ambil(r, jmasuk), "tujuan": ambil(r, jtuj),
                "lokasi": ambil(r, jlok),
            })
    if not segs:
        return []
    if len(segs) == 1 and segs[0]["so"] == 0:   # tab lama: volume SO ada di baris Total (kolom ke-3)
        for r in nilai[ih + 1:]:
            if r and str(r[0]).strip().lower().startswith("total") and len(r) > 2 and skh.angka_id(r[2]) > 0:
                segs[0]["so"] = skh.angka_id(r[2])
                break
    hasil = []
    for i, g in enumerate(segs):
        saldo = g["so"]
        for b in g["baris"]:
            saldo -= b["kg"]
            b["sisa"] = saldo
        total_isi = sum(b["kg"] for b in g["baris"])
        tgls = sorted(b["tanggal"] for b in g["baris"] if b["tanggal"])
        hasil.append({"id": f"{judul_tab}#{i}", "tab": judul_tab, "judul": g["judul"], "tambahan": i > 0,
                      "total_so": g["so"], "total_isi": total_isi, "selisih": g["so"] - total_isi, "baris": g["baris"],
                      "mulai": tgls[0] if tgls else "", "selesai": tgls[-1] if tgls else ""})
    return hasil


def baca_semua(sesi, file_id):
    """Semua tab pengisian dari Google Sheet, urutan tab seperti di Sheet."""
    import drive_io
    from urllib.parse import quote
    base = f"https://sheets.googleapis.com/v4/spreadsheets/{file_id}"
    r = drive_io._periksa(drive_io._kirim(sesi, "GET", base, params={"fields": "sheets.properties.title"}), "Membaca daftar tab kilang")
    hasil = []
    for s in r.json().get("sheets", []):
        judul = s["properties"]["title"]
        rr = drive_io._periksa(drive_io._kirim(
            sesi, "GET", f"{base}/values/{quote(chr(39) + judul.replace(chr(39), chr(39) * 2) + chr(39), safe='')}",
            params={"valueRenderOption": "FORMATTED_VALUE"}), f"Membaca tab {judul}")
        hasil += parse_tab(judul, rr.json().get("values", []))
    return hasil


def per_bulan(daftar):
    """{'2026-11': {'kg', 'rit'}} dari semua baris semua tab."""
    out = {}
    for t in daftar:
        for b in t["baris"]:
            if b["tanggal"]:
                d = out.setdefault(b["tanggal"][:7], {"kg": 0.0, "rit": 0})
                d["kg"] += b["kg"]
                d["rit"] += 1
    return dict(sorted(out.items()))


# ---------- tulis ke Google Sheet (input dari web) ----------
# Baris ditulis persis seperti kebiasaan di Sheet: No = baris atas + 1, Sisa = Sisa atas - volume
# (atau Vol SO nota bila baris atasnya baris SO/tambahan), tanggal berupa nilai tanggal Sheet.
import datetime
import re as _re

SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"


def serial_tanggal(tgl):
    """datetime.date / 'YYYY-MM-DD' -> nomor seri tanggal Google Sheets."""
    if isinstance(tgl, str):
        tgl = datetime.date.fromisoformat(tgl)
    return (tgl - datetime.date(1899, 12, 30)).days


def _sel(nilai, i, j):
    """Sel nilai[i][j] (0-based) sebagai teks, '' bila tidak ada."""
    return str(nilai[i][j]).strip() if i < len(nilai) and j < len(nilai[i]) else ""


def _letak(nilai):
    """(indeks baris judul 0-based, indeks baris terakhir yang berisi data kolom B..I) atau (None, None)."""
    ih = next((i for i, r in enumerate(nilai) if {"no mobil", "volume"} <= {str(c).strip().lower() for c in r}), None)
    if ih is None:
        return None, None
    akhir = ih
    for i in range(ih + 1, len(nilai)):
        if any(_sel(nilai, i, j) for j in range(1, 10)):
            akhir = i
    return ih, akhir


def rencana_rit(nilai, mobil, supir, kg, unit, tgl, masuk, lokasi=""):
    """(nomor baris Sheet 1-based, [A..J]) untuk satu rit baru di bawah data terakhir tab; J = lokasi isi (Kilang/AMU)."""
    ih, akhir = _letak(nilai)
    if ih is None:
        raise ValueError("Baris judul kolom (No mobil, volume) tidak ditemukan di tab ini.")
    if akhir == ih:
        raise ValueError("Tab ini belum punya baris Vol SO. Isi volume SO dulu (tambah nota).")
    r = akhir + 2   # nomor baris baru (1-based)
    p = akhir + 1   # nomor baris atas (1-based)
    atas_so = skh.angka_id(_sel(nilai, akhir, 2)) > 0 and not _sel(nilai, akhir, 1)
    if atas_so:
        no = f"=A{p - 1}+1" if p - 1 > ih + 1 and _sel(nilai, akhir - 1, 0) else 1
        sisa = f"=C{p}-E{r}"
    else:
        no, sisa = f"=A{p}+1", f"=G{p}-E{r}"
    return r, [no, str(mobil).strip().upper(), "", str(supir).strip(), float(kg), str(unit).strip(), sisa, serial_tanggal(tgl), str(masuk).strip(), str(lokasi).strip()]


def rencana_tambahan(nilai, kg, keterangan):
    """Baris 'tambahan nota': Vol SO di kolom C dan keterangan di kolom D."""
    ih, akhir = _letak(nilai)
    if ih is None:
        raise ValueError("Baris judul kolom (No mobil, volume) tidak ditemukan di tab ini.")
    return akhir + 2, ["", "", float(kg), str(keterangan).strip(), "", "", "", "", "", ""]


def rit_sudah_ada(nilai, mobil, kg, tgl):
    """True bila baris dengan mobil, volume, dan tanggal yang sama sudah ada (cegah klik ganda)."""
    ih, _ = _letak(nilai)
    if ih is None:
        return False
    sasaran = (str(mobil).strip().upper().replace(" ", ""), round(float(kg)), skh.tanggal_iso(tgl) if isinstance(tgl, str) else tgl.isoformat())
    for i in range(ih + 1, len(nilai)):
        if (_sel(nilai, i, 1).upper().replace(" ", ""), round(skh.angka_id(_sel(nilai, i, 4))), skh.tanggal_iso(_sel(nilai, i, 7))) == sasaran:
            return True
    return False


def _q(teks):
    from urllib.parse import quote
    return quote("'" + str(teks).replace("'", "''") + "'", safe="")


def daftar_tab(sesi, file_id):
    """[(judul, sheetId)] urutan tab di Sheet."""
    import drive_io
    r = drive_io._periksa(drive_io._kirim(sesi, "GET", f"{SHEETS}/{file_id}", params={"fields": "sheets.properties(title,sheetId)"}),
                          "Membaca daftar tab kilang")
    return [(x["properties"]["title"], x["properties"]["sheetId"]) for x in r.json().get("sheets", [])]


def baca_tab(sesi, file_id, tab):
    import drive_io
    r = drive_io._periksa(drive_io._kirim(sesi, "GET", f"{SHEETS}/{file_id}/values/{_q(tab)}",
                                          params={"valueRenderOption": "FORMATTED_VALUE"}), f"Membaca tab {tab}")
    return r.json().get("values", [])


def _format_baris(sesi, file_id, sheet_id, baris):
    """Format angka/tanggal untuk baris yang baru ditulis (baris di bawah area berformat tidak otomatis berformat)."""
    import drive_io

    def rng(c1, c2):
        return {"sheetId": sheet_id, "startRowIndex": baris - 1, "endRowIndex": baris, "startColumnIndex": c1, "endColumnIndex": c2}
    req = [{"repeatCell": {"range": rng(c1, c2), "cell": {"userEnteredFormat": {"numberFormat": nf}}, "fields": "userEnteredFormat.numberFormat"}}
           for c1, c2, nf in ((2, 3, {"type": "NUMBER", "pattern": "#,##0"}), (4, 5, {"type": "NUMBER", "pattern": "#,##0"}),
                              (6, 7, {"type": "NUMBER", "pattern": "#,##0"}), (7, 8, {"type": "DATE", "pattern": "dd-mm-yyyy"}))]
    drive_io._periksa(drive_io._kirim(sesi, "POST", f"{SHEETS}/{file_id}:batchUpdate", json={"requests": req}), "Memformat baris")


def tulis_baris(sesi, file_id, tab, sheet_id, baris, nilai):
    """Tulis satu baris A..J (USER_ENTERED supaya rumus berlaku) lalu rapikan formatnya."""
    import drive_io
    drive_io._periksa(drive_io._kirim(sesi, "PUT", f"{SHEETS}/{file_id}/values/{_q(tab)}!A{baris}:J{baris}",
                                      params={"valueInputOption": "USER_ENTERED"}, json={"values": [nilai]}),
                      "Menulis ke Google Sheet (pastikan akun aplikasi berstatus Editor di Sheet ini)")
    try:
        _format_baris(sesi, file_id, sheet_id, baris)
    except Exception:
        pass   # format hanya kosmetik


def pastikan_kolom_lokasi(sesi, file_id, tab, nilai):
    """Tab lama belum punya kolom J 'Lokasi isi': tulis judulnya di baris judul kolom."""
    import drive_io
    ih, _ = _letak(nilai)
    if ih is None or any(str(c).strip().lower() == "lokasi isi" for c in nilai[ih]):
        return
    drive_io._periksa(drive_io._kirim(sesi, "PUT", f"{SHEETS}/{file_id}/values/{_q(tab)}!J{ih + 1}",
                                      params={"valueInputOption": "USER_ENTERED"}, json={"values": [["Lokasi isi"]]}),
                      "Menambah kolom Lokasi isi")


def judul_nota(tgl, no_nota, kg):
    return f"mulai Isi kilang cilacap {tgl.strftime('%d-%m-%Y')} , no nota {str(no_nota).strip()} ({int(round(kg)):,} Kg)"


def buat_tab(sesi, file_id, nama, judul, kg_so):
    """Tab baru berisi judul, baris judul kolom, dan baris Vol SO; mengembalikan sheetId."""
    import drive_io
    r = drive_io._periksa(drive_io._kirim(sesi, "POST", f"{SHEETS}/{file_id}:batchUpdate",
                                          json={"requests": [{"addSheet": {"properties": {"title": nama}}}]}),
                          "Membuat tab baru (pastikan akun aplikasi berstatus Editor di Sheet ini)")
    sid = r.json()["replies"][0]["addSheet"]["properties"]["sheetId"]
    isi = [[judul], ["No", "No mobil", "Vol SO", "supir", "volume", "unit", "Sisa", "isi tgl", "Stok Masuk ke", "Lokasi isi"], ["", "", float(kg_so)]]
    drive_io._periksa(drive_io._kirim(sesi, "PUT", f"{SHEETS}/{file_id}/values/{_q(nama)}!A1:J3",
                                      params={"valueInputOption": "USER_ENTERED"}, json={"values": isi}), "Mengisi tab baru")
    req = [{"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 1, "endRowIndex": 2, "startColumnIndex": 0, "endColumnIndex": 10},
                           "cell": {"userEnteredFormat": {"backgroundColor": {"red": 1, "green": 1, "blue": 0}, "textFormat": {"bold": True},
                                                          "horizontalAlignment": "CENTER"}},
                           "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)"}},
           {"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 1},
                           "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}}, "fields": "userEnteredFormat.textFormat"}},
           {"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 2, "endRowIndex": 3, "startColumnIndex": 2, "endColumnIndex": 3},
                           "cell": {"userEnteredFormat": {"numberFormat": {"type": "NUMBER", "pattern": "#,##0"}}}, "fields": "userEnteredFormat.numberFormat"}}]
    try:
        drive_io._periksa(drive_io._kirim(sesi, "POST", f"{SHEETS}/{file_id}:batchUpdate", json={"requests": req}), "Memformat tab baru")
    except Exception:
        pass
    return sid
