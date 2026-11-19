"""Data Isi Kilang & AMU Pertamina Cilacap: dibaca dari Google Sheet (satu tab = satu SO pengisian).

Hanya format tab November 2026 yang dibaca (tab lain, mis. REKAP atau tab lama tanpa kolom 'Stok Masuk ke', dilewati):
- baris judul kolom: No, No mobil, Vol SO, supir, volume, unit, Sisa, isi tgl, Stok Masuk ke
- baris pertama setelah judul dengan Vol SO (tanpa mobil) = nota awal; judul nota = teks di baris paling atas tab
- baris lain dengan Vol SO = tambahan nota, menjadi nota tersendiri (keterangannya jadi judul), rit di bawahnya milik nota itu
- volume per rit dalam kg (format Indonesia '18.210'); Sisa dihitung ulang per nota dari Vol SO.
"""
import re

import stok_harian as skh

_PLAT = re.compile(r"^[A-Z]{1,2}\s*\d{1,4}\s*[A-Z]{0,3}$")


def parse_tab(judul_tab, nilai):
    """Satu tab -> daftar nota (nota awal + tiap tambahan nota); [] kalau bukan tab pengisian."""
    nilai = [list(r) for r in nilai]
    ih = next((i for i, r in enumerate(nilai)
               if {"no mobil", "volume", "stok masuk ke"} <= {str(c).strip().lower() for c in r}), None)
    if ih is None:
        return []
    judul_baris = next((str(c).strip() for r in nilai[:ih] for c in r if str(c).strip()), "")
    kol = {str(c).strip().lower(): j for j, c in enumerate(nilai[ih]) if str(c).strip()}
    jm, jv = kol["no mobil"], kol["volume"]
    jso, jsup = kol.get("vol so", -1), kol.get("supir", -1)
    jtgl, jun = kol.get("isi tgl", -1), kol.get("unit", -1)
    jmasuk = kol.get("stok masuk ke", -1)
    jtuj = kol.get("tujuan", -1)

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
                "tanggal": skh.tanggal_iso(ambil(r, jtgl)),
                "mobil": mobil, "supir": ambil(r, jsup).title(), "kg": kg,
                "unit": ambil(r, jun), "stok_masuk": ambil(r, jmasuk), "tujuan": ambil(r, jtuj),
            })
    if not any(g["baris"] for g in segs):
        return []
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
