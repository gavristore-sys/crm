"""Rencana volume / cash in per unit (selain Cilacap) yang diinput langsung di aplikasi, tab 'RencanaUnit'.
Per baris: satu customer pada satu bulan, unit, produk, dan jenis (Volume kg / CashIn Rp), dengan rencana mingguan M1-M4
dan nama marketing penanggung jawab. Tanpa Streamlit di sini, agar mudah diuji."""
from datetime import datetime, timedelta, timezone

from crm_data import kunci_nama
from sheets_io import pastikan_kolom

KOLOM = ["bulan", "unit", "produk", "jenis", "kunci", "customer", "marketing", "m1", "m2", "m3", "m4", "diubah_oleh", "diubah_pada"]
JENIS = ("Volume", "CashIn")
MINGGU = {1: (1, 7), 2: (8, 14), 3: (15, 21), 4: (22, 31)}
WIB = timezone(timedelta(hours=7))


def ws_rencana(sh):
    """Tab 'RencanaUnit'; dibuat otomatis jika belum ada."""
    try:
        ws = sh.worksheet("RencanaUnit")
    except Exception as e:   # noqa: BLE001  (WorksheetNotFound dari gspread / PgSheet)
        if "NotFound" not in type(e).__name__:
            raise
        ws = sh.add_worksheet("RencanaUnit", rows=500, cols=len(KOLOM))
        ws.update(range_name="A1", values=[KOLOM], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, KOLOM)
    return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def angka(v):
    try:
        return float(str(v).replace(",", ".")) if str(v).strip() not in ("", "None", "nan") else 0.0
    except ValueError:
        return 0.0


def ambil(baris, bulan, unit, produk, jenis):
    """Baris tersimpan untuk satu bulan/unit/produk/jenis -> [{customer, marketing, m1..m4}]."""
    hasil = []
    for r in baris:
        if (str(r.get("bulan")), str(r.get("unit")), str(r.get("produk")), str(r.get("jenis"))) != (bulan, unit, produk, jenis):
            continue
        hasil.append({"customer": str(r.get("customer", "")), "marketing": str(r.get("marketing", "")),
                      **{f"m{i}": angka(r.get(f"m{i}")) for i in MINGGU}})
    return hasil


def ke_data(rows):
    """Baris tersimpan -> format rencana seperti rencana.parse_tab (satu elemen per customer per minggu yang terisi)."""
    out = []
    for r in rows:
        if not str(r.get("customer", "")).strip():
            continue
        for m, (dari, sampai) in MINGGU.items():
            v = angka(r.get(f"m{m}"))
            if v > 0:
                out.append({"customer": str(r["customer"]).strip(), "minggu": m, "dari": dari, "sampai": sampai,
                            "rencana": v, "realisasi_sheet": 0.0, "saldo": 0.0, "jenis": ""})
    return out


def peta_marketing(rows):
    """{kunci_nama(customer): marketing} dari baris tersimpan."""
    return {kunci_nama(r["customer"]): str(r.get("marketing", "")).strip() for r in rows if str(r.get("customer", "")).strip()}


def simpan(ws, bulan, unit, produk, jenis, rows, oleh):
    """Upsert per (bulan, unit, produk, jenis, kunci). Customer yang dihapus dari editor diisi 0 (baris tetap ada).
    Mengembalikan jumlah baris yang ditulis."""
    if jenis not in JENIS:
        raise ValueError("Jenis harus Volume atau CashIn.")
    nilai = ws.get_all_values()
    header = nilai[0] if nilai else KOLOM
    ix = {k: header.index(k) for k in KOLOM}
    ada = {}
    for i, r in enumerate(nilai):
        if i == 0 or len(r) <= ix["kunci"]:
            continue
        ada[(r[ix["bulan"]], r[ix["unit"]], r[ix["produk"]], r[ix["jenis"]], r[ix["kunci"]])] = i + 1
    baru_rows = {}
    for r in rows:
        nama = " ".join(str(r.get("customer", "")).split())
        if nama:
            baru_rows[kunci_nama(nama)] = {**r, "customer": nama}
    for k, b in ada.items():          # baris lama yang tidak ada lagi -> nol
        if k[:4] == (bulan, unit, produk, jenis) and k[4] not in baru_rows:
            baru_rows[k[4]] = {"customer": nilai[b - 1][ix["customer"]], "marketing": "", "m1": 0, "m2": 0, "m3": 0, "m4": 0}
    waktu = datetime.now(WIB).isoformat(timespec="seconds")
    tambah, n = [], 0
    for kunci, r in baru_rows.items():
        rec = {"bulan": bulan, "unit": unit, "produk": produk, "jenis": jenis, "kunci": kunci, "customer": r["customer"],
               "marketing": str(r.get("marketing", "") or "").strip(), **{f"m{i}": angka(r.get(f"m{i}")) for i in MINGGU},
               "diubah_oleh": oleh, "diubah_pada": waktu}
        baris = ada.get((bulan, unit, produk, jenis, kunci))
        if baris:
            lama = nilai[baris - 1]
            if all(str(lama[ix[k]] if len(lama) > ix[k] else "") == str(rec[k]) for k in ("customer", "marketing")) and \
               all(angka(lama[ix[k]] if len(lama) > ix[k] else 0) == rec[k] for k in ("m1", "m2", "m3", "m4")):
                continue
            for k in KOLOM:
                if k not in ("bulan", "unit", "produk", "jenis", "kunci"):
                    ws.update_cell(baris, ix[k] + 1, rec[k])
        else:
            if not any(angka(rec[f"m{i}"]) for i in MINGGU):
                continue
            tambah.append([rec.get(k, "") for k in header])
        n += 1
    if tambah:
        ws.append_rows(tambah, value_input_option="RAW")
    return n
