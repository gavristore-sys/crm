"""Membaca berkas DBF sistem internal dari beberapa folder bulan sekaligus lalu menggabungkannya menjadi satu paket impor.
Tanpa Streamlit dan tanpa Drive di sini, agar mudah diuji."""
import re

from dbf import baca_dbf, info_dbf
from penagihan import TABEL, jenis_berkas, siapkan
from suratjalan import SUMBER_DBF, dari_dbf

POLA_NAMA = re.compile(r"^dbt00[2-5](_mhn)?\.dbf$", re.I)   # dbt002, dbt002_mhn, dbt003, dbt004, dbt005


def nama_dbt(nama):
    return bool(POLA_NAMA.match(str(nama).strip()))


def baca_berkas(raw, tahun):
    """Satu berkas DBF -> (jenis, recs, jumlah_record, dilewati). Jenis dikenali dari nama kolom. ValueError bila tidak dikenali."""
    info = info_dbf(raw)
    jenis = jenis_berkas([c["nama"] for c in info["kolom"]])
    if jenis is None:
        raise ValueError("jenis berkas tidak dikenali (bukan DBT002, DBT002_mhn, DBT003, DBT004, atau DBT005)")
    if jenis == "SuratJalan":
        baris, _ = baca_dbf(raw, kolom=SUMBER_DBF)
        recs = [r for r in dari_dbf(baris) if r["tgl_do"][:4].isdigit() and int(r["tgl_do"][:4]) >= tahun]
        return jenis, recs, info["jumlah_record"], len(baris) - len(recs)
    baris, _ = baca_dbf(raw, kolom=TABEL[jenis]["kolom"])
    recs, lewat = siapkan(jenis, baris, tahun)
    return jenis, recs, info["jumlah_record"], lewat


def gabung_folder(hasil_baca):
    """hasil_baca: [(jalur_folder, nama_berkas, jenis, recs)] terurut dari folder terlama ke terbaru.
    Baris yang kuncinya sama: yang dari folder lebih baru dipakai. Pembayaran (banyak baris per kwitansi):
    semua baris dari semua folder digabung, baris yang persis sama hanya dihitung sekali.
    Mengembalikan {jenis: recs}."""
    paket = {}
    for jalur, nama, jenis, recs in hasil_baca:
        if jenis == "SuratJalan":
            d = paket.setdefault(jenis, {})
            for r in recs:
                d[r["no_do"]] = r
        elif TABEL[jenis].get("kelompok"):
            d = paket.setdefault(jenis, {})
            for r in recs:
                d[tuple(sorted(r.items()))] = r
        else:
            d = paket.setdefault(jenis, {})
            for r in recs:
                d[tuple(str(r.get(k, "")).strip() for k in TABEL[jenis]["kunci"])] = r
    return {j: list(d.values()) for j, d in paket.items()}
