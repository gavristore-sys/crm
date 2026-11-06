#!/usr/bin/env python3
"""Salin SEMUA tab dari database lama (SUMBER_URL) ke database baru (TUJUAN_URL), lalu bandingkan isinya.
Database lama hanya DIBACA. Tab di database baru dibuat ulang (dihapus lalu diisi) bila mode 'salin'.
    SUMBER_URL=... TUJUAN_URL=... python salin_pg.py [--cek]
"""
from __future__ import annotations
import os, sys
from pgsheet import PgSheet


def baca_tab(sh, ws):
    with sh._tx() as cur:
        kols, rows = ws._semua(cur, mentah=False)
    return [k[0] for k in kols], [k[2] for k in kols], rows


def main():
    cek = "--cek" in sys.argv
    src = PgSheet(os.environ["SUMBER_URL"], schema=os.environ.get("SKEMA_SUMBER", "crm"))
    dst = PgSheet(os.environ["TUJUAN_URL"], schema=os.environ.get("SKEMA_TUJUAN", "crm"))
    gagal = 0
    for ws in src.worksheets():
        header, tipe, rows = baca_tab(src, ws)
        if not cek:
            dst.impor_tab(ws.title, header, tipe, rows, ulang=True)
        try:
            h2, t2, r2 = baca_tab(dst, dst.worksheet(ws.title))
        except Exception as e:
            print(f"BEDA  {ws.title}: tidak ada di tujuan ({type(e).__name__})"); gagal += 1; continue
        ok = (h2 == header and t2 == tipe and r2 == rows)
        print(("OK    " if ok else "BEDA  ") + f"{ws.title}: {len(rows)} baris")
        gagal += 0 if ok else 1
    n_src, n_dst = len(src.worksheets()), len(dst.worksheets())
    print(f"Tab sumber {n_src}, tujuan {n_dst}")
    if gagal or n_src != n_dst:
        print("ADA PERBEDAAN"); sys.exit(1)
    print("SEMUA SAMA")


if __name__ == "__main__":
    main()
