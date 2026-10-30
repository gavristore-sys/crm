"""Laporan bulanan stok keluar per tanggal: qty kirim, qty bongkar, selisih kirim-bongkar, dan qty keuangan (qty_keu pada permohonan kwitansi)."""
import calendar
from datetime import date

from crm_data import kunci_nama
from suratjalan import angka, batal, kg_bongkar, kg_kirim, real


def _s(x):
    return str(x or "").strip()


def qty_keu_per_sj(mhn, kwt):
    """{no_do: qty_keu} dari permohonan kwitansi (no_spb = no_do). Bila satu surat jalan punya permohonan kwitansi 'U' dan 'P',
    yang dihitung hanya yang bukan 'U' (dan bukan kwitansi batal) supaya tidak terhitung dua kali."""
    tipe = {_s(k.get("no_kwt")): (_s(k.get("type_kwt")).upper(), bool(_s(k.get("id_batal")))) for k in kwt}
    per = {}
    for m in mhn:
        per.setdefault(_s(m.get("no_spb")), []).append(m)
    hasil = {}
    for no, ms in per.items():
        pilih = [m for m in ms if tipe.get(_s(m.get("no_kwt")), ("", False)) [0] != "U" and not tipe.get(_s(m.get("no_kwt")), ("", False))[1]]
        hasil[no] = sum(angka(m.get("qty_keu")) for m in (pilih or ms[:1]))
    return hasil


def susun_laporan(sj_list, mhn, kwt, tahun, bulan, customer=None):
    """(harian, detail). harian: satu baris per tanggal bulan itu (termasuk yang kosong). detail: satu baris per surat jalan.
    Surat jalan batal tidak dihitung; tanggal = tgl_do. Qty bongkar dan selisih hanya dari surat jalan yang sudah dibongkar
    (flag_real = Y dan ada qty bongkar); yang belum dibongkar dihitung terpisah."""
    keu = qty_keu_per_sj(mhn, kwt)
    awal = f"{tahun:04d}-{bulan:02d}"
    detail = []
    for s in sj_list:
        t = _s(s.get("tgl_do"))[:10]
        if t[:7] != awal or batal(s):
            continue
        if customer and kunci_nama(s.get("n_cus", "")) != customer:
            continue
        kirim, bongkar = kg_kirim(s), kg_bongkar(s)
        sudah = real(s) and bongkar > 0
        no = _s(s.get("no_do"))
        detail.append({"tanggal": t, "no_do": no, "customer": _s(s.get("n_cus")), "mobil": _s(s.get("no_mobil")), "barang": _s(s.get("n_brg")),
                       "kirim": kirim, "bongkar": bongkar if sudah else None, "selisih": (kirim - bongkar) if sudah else None,
                       "keu": keu.get(no), "sudah_bongkar": sudah})
    detail.sort(key=lambda r: (r["tanggal"], r["no_do"]))
    harian = []
    for h in range(1, calendar.monthrange(tahun, bulan)[1] + 1):
        t = date(tahun, bulan, h).isoformat()
        ds = [r for r in detail if r["tanggal"] == t]
        sb = [r for r in ds if r["sudah_bongkar"]]
        harian.append({"tanggal": t, "jumlah_sj": len(ds), "kirim": sum(r["kirim"] for r in ds),
                       "bongkar": sum(r["bongkar"] for r in sb), "selisih": sum(r["selisih"] for r in sb),
                       "kirim_belum_bongkar": sum(r["kirim"] for r in ds if not r["sudah_bongkar"]),
                       "keu": sum(r["keu"] or 0.0 for r in ds),
                       "sj_belum_bongkar": sum(1 for r in ds if not r["sudah_bongkar"]),
                       "sj_tanpa_keu": sum(1 for r in ds if not r["keu"])})
    return harian, detail
