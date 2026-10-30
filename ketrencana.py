"""Keterangan pencapaian rencana vs realisasi (per bulan, per jenis Volume/CashIn, per customer) di tab 'KetRencana'
pada Google Sheet CRM (tanpa Streamlit, agar mudah diuji)."""
from datetime import datetime, timedelta, timezone

import gspread
from sheets_io import pastikan_kolom

KOLOM = ["bulan", "jenis", "kunci", "customer", "keterangan", "diubah_oleh", "diubah_pada"]
JENIS = ("Volume", "CashIn")
WIB = timezone(timedelta(hours=7))


def ws_ket(sh):
    """Tab 'KetRencana'; dibuat otomatis jika belum ada."""
    try:
        ws = sh.worksheet("KetRencana")
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet("KetRencana", rows=500, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def peta(baris, bulan, jenis):
    """{kunci_customer: keterangan} untuk satu bulan dan jenis."""
    return {str(r["kunci"]): str(r["keterangan"]) for r in baris if str(r["bulan"]) == bulan and str(r["jenis"]) == jenis}


def simpan(ws, bulan, jenis, perubahan, oleh):
    """perubahan: [(kunci, customer, keterangan)]. Baris yang sudah ada diperbarui, yang belum ada ditambahkan.
    Keterangan dikosongkan = baris tetap ada dengan isi kosong. Mengembalikan jumlah baris yang ditulis."""
    if jenis not in JENIS:
        raise ValueError("Jenis harus Volume atau CashIn.")
    nilai = ws.get_all_values()
    header = nilai[0] if nilai else KOLOM
    ix = {k: header.index(k) for k in KOLOM}
    ada = {(r[ix["bulan"]], r[ix["jenis"]], r[ix["kunci"]]): i + 1 for i, r in enumerate(nilai) if i > 0 and len(r) > ix["kunci"]}
    waktu = datetime.now(WIB).isoformat(timespec="seconds")
    baru, n = [], 0
    for kunci, customer, teks in perubahan:
        teks = " ".join(str(teks or "").split())[:500]
        baris = ada.get((bulan, jenis, kunci))
        if baris:
            for k, v in (("keterangan", teks), ("diubah_oleh", oleh), ("diubah_pada", waktu), ("customer", customer)):
                ws.update_cell(baris, ix[k] + 1, v)
        else:
            rec = {"bulan": bulan, "jenis": jenis, "kunci": kunci, "customer": customer, "keterangan": teks,
                   "diubah_oleh": oleh, "diubah_pada": waktu}
            baru.append([rec.get(k, "") for k in header])
        n += 1
    if baru:
        ws.append_rows(baru, value_input_option="RAW")
    return n
