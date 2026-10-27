"""Pembaca berkas DBF (dBase/FoxPro) murni Python, tanpa Streamlit dan tanpa pustaka tambahan.
Mendukung tipe C, N, F, D, T, L, I, B, Y; kolom memo (M, G, P) dilewati. Record bertanda hapus ('*') dilewati."""
import struct
from datetime import date, datetime, timedelta


def _kolom(data):
    """Daftar (nama, tipe, panjang, desimal, offset) dari deskriptor kolom di header."""
    ukuran_header = struct.unpack("<H", data[8:10])[0]
    hasil, pos, offset = [], 32, 1  # byte pertama record = penanda hapus
    while pos < ukuran_header - 1 and data[pos] != 0x0D:
        nama = data[pos:pos + 11].split(b"\x00")[0].decode("ascii", "replace").strip()
        tipe = chr(data[pos + 11])
        panjang, desimal = data[pos + 16], data[pos + 17]
        hasil.append((nama, tipe, panjang, desimal, offset))
        offset += panjang
        pos += 32
    return hasil, ukuran_header


def info_dbf(data):
    """Ringkasan header: jumlah record, panjang record, dan daftar kolom."""
    jumlah, ukuran_header, panjang_rec = struct.unpack("<IHH", data[4:12])
    kolom, _ = _kolom(data)
    return {"jumlah_record": jumlah, "panjang_record": panjang_rec,
            "kolom": [{"nama": n, "tipe": t, "panjang": p, "desimal": d} for n, t, p, d, _ in kolom]}


def _nilai(mentah, tipe, desimal, enc):
    if tipe == "C":
        return mentah.decode(enc, "replace").rstrip("\x00 ").strip()
    if tipe in ("N", "F"):
        s = mentah.decode("ascii", "replace").strip().strip("\x00")
        if not s or set(s) <= {"*"}:
            return None
        try:
            return float(s) if (desimal or "." in s) else int(s)
        except ValueError:
            return None
    if tipe == "D":
        s = mentah.decode("ascii", "replace").strip()
        if len(s) != 8 or not s.isdigit() or s == "00000000":
            return None
        try:
            return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        except ValueError:
            return None
    if tipe == "T":
        if len(mentah) != 8:
            return None
        hari, milidetik = struct.unpack("<ii", mentah)
        if hari <= 0:
            return None
        try:
            return datetime(1, 1, 1) + timedelta(days=hari - 1721426, milliseconds=milidetik)
        except OverflowError:
            return None
    if tipe == "L":
        c = mentah[:1].decode("ascii", "replace").upper()
        return True if c in "YT" else False if c in "NF" else None
    if tipe == "I":
        return struct.unpack("<i", mentah[:4])[0]
    if tipe == "B":
        return struct.unpack("<d", mentah[:8])[0]
    if tipe == "Y":
        return struct.unpack("<q", mentah[:8])[0] / 10000
    return None


def baca_dbf(data, encoding="cp1252", kolom=None):
    """Kembalikan (baris, info). `kolom` (nama huruf kecil) membatasi kolom yang diambil;
    kolom lain tidak dibaca sama sekali. Nama kolom pada hasil memakai huruf kecil."""
    info = info_dbf(data)
    daftar, ukuran_header = _kolom(data)
    pilih = {k.lower() for k in kolom} if kolom else None
    dipakai = [c for c in daftar if c[1] not in ("M", "G", "P") and (pilih is None or c[0].lower() in pilih)]
    rlen = info["panjang_record"]
    baris = []
    for i in range(info["jumlah_record"]):
        awal = ukuran_header + i * rlen
        rec = data[awal:awal + rlen]
        if len(rec) < rlen or rec[:1] == b"*":
            continue
        baris.append({n.lower(): _nilai(rec[o:o + p], t, d, encoding) for n, t, p, d, o in dipakai})
    return baris, info
