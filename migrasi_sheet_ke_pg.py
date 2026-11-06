#!/usr/bin/env python3
"""Migrasi semua tab Google Sheet CRM -> PostgreSQL (Supabase), lalu validasi.

Cara pakai (lokal atau lewat GitHub Actions):
    export DATABASE_URL="postgresql://postgres.xxxx:SANDI@aws-0-xx.pooler.supabase.com:5432/postgres?sslmode=require"
    export SHEET_ID="1_aeJghN2WUezcUUlkGuM4y3yNFOZ_8-FoxgjM4kSEyY"
    export GCP_SERVICE_ACCOUNT='{...json kunci service account...}'      # atau: --kunci kunci.json
    python migrasi_sheet_ke_pg.py                 # migrasi semua tab (tab yang sudah ada di Postgres dilewati)
    python migrasi_sheet_ke_pg.py --ulang         # hapus lalu buat ulang tab-tab yang dimigrasi
    python migrasi_sheet_ke_pg.py --tab Kontak --tab Tugas --ulang
    python migrasi_sheet_ke_pg.py --cek           # hanya bandingkan Sheet vs Postgres, tidak mengubah apa pun

Skrip ini TIDAK mengubah Google Sheet (hanya membaca).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from decimal import Decimal

from pgsheet import PgSheet, WorksheetNotFound


def _angka(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def baca_sumber(ws):
    """Isi tab apa adanya (angka tetap angka). Kembalikan (header, tipe, baris)."""
    try:
        v = ws.get_all_values(value_render_option="UNFORMATTED_VALUE", date_time_render_option="FORMATTED_STRING")
    except TypeError:
        v = ws.get_all_values(value_render_option="UNFORMATTED_VALUE")
    if not v:
        return [], [], []
    header = list(v[0])
    while header and str(header[-1]).strip() == "":
        header.pop()
    lebar = len(header)
    # data di kolom tanpa header -> beri nama kolom_N
    for r in v[1:]:
        for j in range(lebar, len(r)):
            if r[j] not in ("", None):
                lebar = max(lebar, j + 1)
    header = header + [f"kolom_{j+1}" for j in range(len(header), lebar)]
    baris = [list(r[:lebar]) + [""] * (lebar - len(r)) for r in v[1:]]
    while baris and all(x in ("", None) for x in baris[-1]):
        baris.pop()
    tipe = []
    for j in range(lebar):
        isi = [r[j] for r in baris if r[j] not in ("", None)]
        tipe.append("numeric" if isi and all(_angka(x) for x in isi) else "text")
    return header, tipe, baris


def _sama(a, b) -> bool:
    if a in ("", None) and b in ("", None):
        return True
    if _angka(a) or isinstance(a, Decimal):
        try:
            return Decimal(str(a)) == Decimal(str(b))
        except Exception:
            return False
    return str(a) == str(b)


def bandingkan(header, baris, ws_pg):
    """Banding sel demi sel; kembalikan daftar selisih (maks 10) dan jumlahnya."""
    v = ws_pg.get_all_values(value_render_option="UNFORMATTED_VALUE")
    selisih, n = [], 0
    if [str(h) for h in header] != [str(h) for h in (v[0] if v else [])]:
        selisih.append(f"header beda: {header[:6]}... vs {(v[0] if v else [])[:6]}...")
        n += 1
    data = v[1:] if v else []
    if len(data) != len(baris):
        selisih.append(f"jumlah baris beda: sumber {len(baris)} vs pg {len(data)}")
        n += 1
    for i, (a, b) in enumerate(zip(baris, data), start=2):
        for j, (x, y) in enumerate(zip(a, b), start=1):
            if not _sama(x, y):
                n += 1
                if len(selisih) < 10:
                    selisih.append(f"baris {i} kolom {j} ({header[j-1]}): sumber={x!r} pg={y!r}")
    return selisih, n


def migrasi(sumber, pg: PgSheet, tabs=None, ulang=False, cek_saja=False, cetak=print):
    laporan, gagal = [], 0
    ada = {w.title for w in pg.worksheets()}
    for ws in sumber.worksheets():
        if tabs and ws.title not in tabs:
            continue
        header, tipe, baris = baca_sumber(ws)
        if not header:
            cetak(f"- {ws.title}: kosong, dilewati")
            continue
        if not cek_saja:
            if ws.title in ada and not ulang:
                cetak(f"- {ws.title}: sudah ada di Postgres, dilewati (pakai --ulang untuk menimpa)")
                continue
            pg.impor_tab(ws.title, header, tipe, baris, ulang=ulang)
        try:
            pgws = pg.worksheet(ws.title)
        except WorksheetNotFound:
            cetak(f"- {ws.title}: BELUM ada di Postgres")
            gagal += 1
            continue
        selisih, n = bandingkan(header, baris, pgws)
        status = "OK" if n == 0 else f"SELISIH {n}"
        angka = [header[j] for j, t in enumerate(tipe) if t == "numeric"]
        cetak(f"- {ws.title}: {len(baris)} baris, {len(header)} kolom ({len(angka)} numerik) -> {status}")
        for s in selisih:
            cetak("    " + s)
        gagal += 1 if n else 0
        laporan.append((ws.title, len(baris), n))
    return laporan, gagal


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tab", action="append", help="nama tab (boleh diulang); default semua")
    ap.add_argument("--ulang", action="store_true", help="hapus & buat ulang tab yang dimigrasi")
    ap.add_argument("--cek", action="store_true", help="hanya bandingkan, jangan tulis")
    ap.add_argument("--kunci", help="file JSON kunci service account (jika tidak pakai GCP_SERVICE_ACCOUNT)")
    ap.add_argument("--schema", default=os.environ.get("PG_SCHEMA", "crm"))
    a = ap.parse_args()
    import gspread
    if a.kunci:
        gc = gspread.service_account(filename=a.kunci)
    else:
        gc = gspread.service_account_from_dict(json.loads(os.environ["GCP_SERVICE_ACCOUNT"]))
    sumber = gc.open_by_key(os.environ["SHEET_ID"])
    pg = PgSheet(os.environ["DATABASE_URL"], schema=a.schema)
    _, gagal = migrasi(sumber, pg, tabs=set(a.tab) if a.tab else None, ulang=a.ulang, cek_saja=a.cek)
    print("\nSELESAI" + (" - ada selisih, periksa di atas" if gagal else " - semua tab cocok"))
    sys.exit(1 if gagal else 0)


if __name__ == "__main__":
    main()
