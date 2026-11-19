"""Data Isi Kilang & AMU Pertamina Cilacap: dibaca dari Google Sheet (satu tab = satu nota/SO pengisian).

Format tab bervariasi antar tahun, jadi kolom dicari dari judul kolom (baris yang memuat 'No mobil' dan 'volume'):
- 'Vol SO'            : volume SO awal (baris tanpa mobil) atau tambahan (baris keterangan 'tambah nota ...').
- 'volume'            : kg per rit (format Indonesia '18.210').
- 'isi tgl'           : tanggal isi; kalau kosong (tab lama) dipakai tanggal di judul tab / judul baris atas.
- 'Stok Masuk ke' / 'unit' / 'Tujuan': tujuan penempatan stok / asal unit / tujuan kirim.
Tab tanpa baris judul seperti itu (mis. 'REKAP') dilewati. Sisa dihitung ulang berurutan seperti di sheet.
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
    """Satu tab -> dict {tab, judul, so, tambahan, baris, ...} atau None kalau bukan tab pengisian."""
    nilai = [list(r) for r in nilai]
    ih = next((i for i, r in enumerate(nilai)
               if {"no mobil", "volume"} <= {str(c).strip().lower() for c in r}), None)
    if ih is None:
        return None
    judul_baris = next((str(c).strip() for r in nilai[:ih] for c in r if str(c).strip()), "")
    kol = {str(c).strip().lower(): j for j, c in enumerate(nilai[ih]) if str(c).strip()}
    jm, jv = kol["no mobil"], kol["volume"]
    jso, jsup = kol.get("vol so", -1), kol.get("supir", -1)
    jtgl, jun = kol.get("isi tgl", -1), kol.get("unit", -1)
    jmasuk = kol.get("stok masuk ke", -1)
    jtuj = kol.get("tujuan", -1)
    tgl_bawaan = _tanggal_dari_teks(judul_baris) or _tanggal_dari_teks(judul_tab)

    def ambil(r, j):
        return str(r[j]).strip() if 0 <= j < len(r) else ""

    baris, so_awal, tambahan, saldo = [], 0.0, [], 0.0
    ada_so = False
    for r in nilai[ih + 1:]:
        if str(r[0]).strip().lower().startswith("total") if r else False:
            continue
        mobil = ambil(r, jm).upper()
        kg = skh.angka_id(ambil(r, jv))
        so = skh.angka_id(ambil(r, jso)) if jso >= 0 else 0.0
        if so > 0 and kg > 0 and not _PLAT.match(mobil):
            continue   # baris total tanpa label (Vol SO + total volume), bukan SO tambahan
        if so > 0:
            if not ada_so:
                so_awal, ada_so = so, True
            else:
                ket = " ".join(str(c).strip() for j, c in enumerate(r)
                               if str(c).strip() and j not in (0, jso) and not re.fullmatch(r"[\d.,\-\s]+", str(c).strip()))
                tambahan.append({"kg": so, "ket": ket})
            saldo += so
        if mobil and _PLAT.match(mobil) and kg > 0:
            saldo -= kg
            masuk = ambil(r, jmasuk)
            baris.append({
                "tanggal": skh.tanggal_iso(ambil(r, jtgl)) or tgl_bawaan,
                "mobil": mobil, "supir": ambil(r, jsup).title(), "kg": kg,
                "unit": ambil(r, jun), "stok_masuk": masuk, "tujuan": ambil(r, jtuj), "sisa": saldo,
            })
    if not baris:
        return None
    if not ada_so:   # tab lama: volume SO ada di baris Total (kolom ke-3)
        for r in nilai[ih + 1:]:
            if r and str(r[0]).strip().lower().startswith("total") and len(r) > 2 and skh.angka_id(r[2]) > 0:
                so_awal, saldo = skh.angka_id(r[2]), skh.angka_id(r[2])
                for b in baris:
                    saldo -= b["kg"]
                    b["sisa"] = saldo
                break
    total_so = so_awal + sum(t["kg"] for t in tambahan)
    total_isi = sum(b["kg"] for b in baris)
    tgls = sorted(b["tanggal"] for b in baris if b["tanggal"])
    return {"tab": judul_tab, "judul": judul_baris or judul_tab, "so_awal": so_awal, "tambahan": tambahan,
            "total_so": total_so, "total_isi": total_isi, "selisih": total_so - total_isi, "baris": baris,
            "mulai": tgls[0] if tgls else "", "selesai": tgls[-1] if tgls else ""}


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
        p = parse_tab(judul, rr.json().get("values", []))
        if p:
            hasil.append(p)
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
