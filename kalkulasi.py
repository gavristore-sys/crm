"""Kalkulasi harga jual aspal curah per customer (laba kotor dan laba operasi per ton), mengikuti sheet 'Kalkulasi CILACAP'.
Tanpa Streamlit agar mudah diuji. Sumber data: Google Sheet "Kalkulasi CILACAP" (sheet harga aspal, biaya, kasjalanbaru); pengaturan lain dan riwayat di tab ParamBiaya dan KalkulasiHarga."""
import io
import json
import re
from datetime import date, datetime, timedelta, timezone

import gspread
from sheets_io import pastikan_kolom

WIB = timezone(timedelta(hours=7))
KOLOM_PARAM = ["kode", "nilai", "keterangan"]
KOLOM_RIWAYAT = ["id", "tanggal", "customer", "harga_incl_ppn", "laba_operasi_persen", "isi", "dibuat_oleh", "dibuat_pada"]
BAND = {"15-16": "rit_1516", "17-18": "rit_1718", "19-20": "rit_1920"}
BAND_LABEL = {"rit_1516": "15-16 ton", "rit_1718": "17-18 ton", "rit_1920": "19-20 ton"}

# nilai bawaan parameter (sama dengan sheet 'biaya' dan rumus di sheet customer)
PARAM_BAWAAN = [
    ("ppn", 0.11, "PPN (penjualan = harga include PPN / (1 + PPN))"),
    ("sewa_terminal", 200000, "Sewa terminal per ton (Rp 2 miliar per tahun / 10.000 ton)"),
    ("retribusi", 14000, "Retribusi keamanan per ton"),
    ("kendaraan", 74000, "Kendaraan per ton"),
    ("bongkar_kapal", 39000, "Bongkar kapal per ton"),
    ("rc", 35000, "R/C per ton"),
    ("oc", 15000, "O/C per ton"),
    ("karyawan", 31000, "Biaya karyawan (overhead) per ton"),
    ("operasional", 40000, "Biaya operasional (overhead) per ton"),
    ("bunga_bulanan", 0.0075, "Bunga modal kerja per bulan (dari HPP aspal)"),
    ("muatan_ton", 18, "Muatan per rit (ton) pembagi ongkos angkut"),
    ("tambahan_angkut", 30000, "Tambahan angkutan per ton"),
]


def sekarang():
    return datetime.now(WIB)


def angka(x, bawaan=0.0):
    s = str(x if x is not None else "").strip().replace("Rp", "").replace(" ", "")
    if not s:
        return bawaan
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1 or (s.count(".") == 1 and len(s.split(".")[1]) == 3 and len(s.split(".")[0]) <= 3):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return bawaan


def param_dict(baris, dari_sheet=None):
    """{kode: angka}: nilai bawaan, diganti tab ParamBiaya, lalu biaya per ton dari sheet 'biaya' di berkas kalkulasi
    (sheet sumber yang diperbarui kantor menang atas pengaturan di aplikasi)."""
    p = {k: v for k, v, _ in PARAM_BAWAAN}
    for r in baris:
        k = str(r.get("kode", "")).strip()
        if k in p:
            p[k] = angka(r.get("nilai"), p[k])
    p.update(dari_sheet or {})
    return p


def angkutan_per_ton(ongkos_rit, p):
    """Ongkos per rit / muatan + tambahan, sama dengan rumus (kas jalan / 18) + 30000 di sheet."""
    muatan = p.get("muatan_ton") or 18
    return ongkos_rit / muatan + p.get("tambahan_angkut", 0)


def hitung(harga_incl, usd, kurs, bulan_bayar, angkutan, p, provisi=0.0, bea_masuk=0.0, biaya_ops_langsung=0.0):
    """Laba per ton. Mengembalikan {'baris': [(kelompok, uraian, nilai, persen)], 'penjualan', 'hpp_aspal', 'laba_kotor', 'laba_operasi', ...}.
    Rumus sama dengan sheet: penjualan = incl / (1+PPN); HPP aspal = USD x kurs; bunga = HPP aspal x bunga bulanan x bulan bayar."""
    penjualan = harga_incl / (1 + p["ppn"]) if harga_incl else 0.0
    hpp = usd * kurs
    tetap = [("Sewa terminal", p["sewa_terminal"]), ("Retribusi keamanan", p["retribusi"]), ("Kendaraan", p["kendaraan"]),
             ("Bongkar kapal", p["bongkar_kapal"])]
    lain = [("Bea masuk", bea_masuk), ("Angkutan job site", angkutan), ("Biaya operasional", biaya_ops_langsung),
            ("R/C", p["rc"]), ("O/C", p["oc"])]
    sub_hpp = hpp + sum(v for _, v in tetap) + sum(v for _, v in lain)
    laba_kotor = penjualan - sub_hpp
    provisi_rp = hpp * provisi
    bunga = hpp * p["bunga_bulanan"] * bulan_bayar
    sub_lain = provisi_rp + bunga
    overhead = p["karyawan"] + p["operasional"]
    total_biaya = sub_lain + overhead
    laba_op = laba_kotor - total_biaya

    def pct(v):
        return v / penjualan if penjualan else 0.0
    baris = [("Pendapatan", "Penjualan (tanpa PPN)", penjualan, pct(penjualan)),
             ("HPP, angkutan & inklaring", "HPP aspal", hpp, pct(hpp))]
    baris += [("HPP, angkutan & inklaring", n, v, pct(v)) for n, v in tetap]
    baris += [("HPP, angkutan & inklaring", n, v, pct(v)) for n, v in lain]
    baris += [("HPP, angkutan & inklaring", "SUB TOTAL", sub_hpp, pct(sub_hpp)),
              ("", "LABA KOTOR", laba_kotor, pct(laba_kotor)),
              ("Biaya lain-lain", "Provisi bank", provisi_rp, pct(provisi_rp)),
              ("Biaya lain-lain", "Bunga modal kerja", bunga, pct(bunga)),
              ("Biaya overhead", "Biaya karyawan", p["karyawan"], pct(p["karyawan"])),
              ("Biaya overhead", "Biaya operasional", p["operasional"], pct(p["operasional"])),
              ("", "TOTAL BIAYA", total_biaya, pct(total_biaya)),
              ("", "LABA OPERASI", laba_op, pct(laba_op))]
    return {"baris": baris, "penjualan": penjualan, "hpp_aspal": hpp, "sub_hpp": sub_hpp, "laba_kotor": laba_kotor,
            "bunga": bunga, "total_biaya": total_biaya, "laba_operasi": laba_op, "persen_laba_operasi": pct(laba_op),
            "biaya_tetap_total": sub_hpp - hpp + total_biaya - bunga - provisi_rp}


def harga_minimum(target_persen, usd, kurs, bulan_bayar, angkutan, p, provisi=0.0, bea_masuk=0.0, biaya_ops_langsung=0.0):
    """Harga include PPN per ton agar laba operasi = target_persen dari penjualan (target 0 = impas)."""
    nol = hitung(0, usd, kurs, bulan_bayar, angkutan, p, provisi, bea_masuk, biaya_ops_langsung)
    biaya = nol["sub_hpp"] + nol["total_biaya"]
    if target_persen >= 1:
        return None
    return biaya / (1 - target_persen) * (1 + p["ppn"])


# ---------- sumber data: Google Sheet "Kalkulasi CILACAP" (diperbarui kantor di sheet itu) ----------

SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"
RENTANG = {"harga": "'harga aspal'!A1:H300", "biaya": "'biaya'!A1:G6", "kas": "'kasjalanbaru'!A1:R1000"}


def _sel(baris, r, c):
    """Isi sel (r, c) berbasis 1 dari list-of-list nilai Sheets, atau None."""
    try:
        v = baris[r - 1][c - 1]
    except IndexError:
        return None
    return None if v == "" else v


def _tanggal(v):
    """Serial tanggal Sheets/Excel (angka) atau teks YYYY-MM-DD -> 'YYYY-MM-DD', atau None."""
    if isinstance(v, (int, float)) and 20000 < v < 80000:
        return (date(1899, 12, 30) + timedelta(days=int(v))).isoformat()
    if isinstance(v, (datetime, date)):
        return (v.date() if isinstance(v, datetime) else v).isoformat()
    t = str(v or "").strip()[:10]
    return t if re.match(r"\d{4}-\d{2}-\d{2}$", t) else None


def parse_harga(baris):
    """Sheet 'harga aspal': A tgl masuk, B USD per ton, C kurs, G stok cabang, H keterangan (baris 2 dst)."""
    hasil = []
    for r in range(2, len(baris) + 1):
        tgl, usd, kurs = _tanggal(_sel(baris, r, 1)), _sel(baris, r, 2), _sel(baris, r, 3)
        if not tgl or not isinstance(usd, (int, float)) or not isinstance(kurs, (int, float)):
            continue
        hasil.append({"tgl_masuk": tgl, "usd": float(usd), "kurs": float(kurs), "stok_cabang": str(_sel(baris, r, 7) or "").strip(),
                      "keterangan": str(_sel(baris, r, 8) or "").strip(), "dipakai": str(_sel(baris, r, 6) or "").strip()})
    return hasil


def parse_biaya(baris):
    """Sheet 'biaya': judul di baris 2 (B..G), nilai per ton di baris 3."""
    peta = {"sewa terminal": "sewa_terminal", "retribusi keamanan": "retribusi", "kendaraan": "kendaraan",
            "bongkar kapal": "bongkar_kapal", "biaya karyawan": "karyawan", "biaya ops": "operasional"}
    hasil = {}
    for c in range(2, 8):
        k = peta.get(str(_sel(baris, 2, c) or "").strip().lower())
        v = _sel(baris, 3, c)
        if k and isinstance(v, (int, float)):
            hasil[k] = float(v)
    return hasil


def parse_kas(baris):
    """Sheet 'kasjalanbaru': baris customer (A nomor, B customer, C AMP, D jarak) lalu tiga baris muatan (E = 15-16, 17-18, 19-20 ton);
    ongkos per rit = kolom R (pembulatan kas jalan + transport)."""
    ongkos, kini = [], None
    for r in range(6, len(baris) + 1):
        no, nama, amp, jarak = (_sel(baris, r, c) for c in (1, 2, 3, 4))
        band = re.sub(r"[\s\u2013\u2014]+", "-", str(_sel(baris, r, 5) or "").strip())
        rit = _sel(baris, r, 18)
        if isinstance(no, (int, float)) and nama:
            kini = {"customer": str(nama).strip(), "amp": str(amp or "").strip(), "jarak_km": jarak if jarak is not None else "",
                    "rit_1516": "", "rit_1718": "", "rit_1920": ""}
            ongkos.append(kini)
        if kini is not None and band in BAND and isinstance(rit, (int, float)):
            kini[BAND[band]] = float(rit)
    return ongkos, str(_sel(baris, 3, 1) or "")


def baca_sumber(sesi, file_id):
    """Baca tiga sheet sumber lewat Google Sheets API (satu permintaan). Mengembalikan
    {'harga': [...], 'param': {...}, 'ongkos': [...], 'judul_kas': str}."""
    import drive_io
    params = [("ranges", v) for v in RENTANG.values()] + [("valueRenderOption", "UNFORMATTED_VALUE"),
                                                          ("dateTimeRenderOption", "SERIAL_NUMBER")]
    r = drive_io._kirim(sesi, "GET", f"{SHEETS}/{file_id}/values:batchGet", params=params)
    if r.status_code == 403 and "has not been used" in r.text:
        raise ValueError("Google Sheets API belum aktif di project Google Cloud yang dipakai aplikasi. Aktifkan di console.cloud.google.com "
                         "(APIs & Services, Google Sheets API), lalu coba lagi.")
    if r.status_code == 400 and "Unable to parse range" in r.text:
        raise ValueError("Sheet 'harga aspal', 'biaya', atau 'kasjalanbaru' tidak ditemukan di berkas kalkulasi (nama sheet harus tetap sama).")
    drive_io._periksa(r, "Membaca sheet kalkulasi")
    v = {k: (x.get("values") or []) for k, x in zip(RENTANG, r.json().get("valueRanges", []))}
    ongkos, judul = parse_kas(v.get("kas", []))
    return {"harga": parse_harga(v.get("harga", [])), "param": parse_biaya(v.get("biaya", [])), "ongkos": ongkos, "judul_kas": judul}


# ---------- Google Sheet ----------

def _ws(sh, nama, kolom, baris=500):
    try:
        ws = sh.worksheet(nama)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(nama, rows=baris, cols=len(kolom))
        ws.update(range_name="A1", values=[kolom], value_input_option="RAW")
        return ws
    pastikan_kolom(ws, kolom)
    return ws


def ws_param(sh):
    ws = _ws(sh, "ParamBiaya", KOLOM_PARAM, 60)
    if len(ws.get_all_values()) <= 1:
        ws.append_rows([[k, v, ket] for k, v, ket in PARAM_BAWAAN], value_input_option="RAW")
    return ws


def ws_riwayat(sh):
    return _ws(sh, "KalkulasiHarga", KOLOM_RIWAYAT, 500)


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def harga_terbaru(baris, stok=None):
    """Baris stok masuk dengan tanggal terbaru (opsional hanya satu stok cabang)."""
    ada = [r for r in baris if str(r.get("tgl_masuk", ""))[:4].isdigit() and (not stok or str(r.get("stok_cabang", "")).strip() == stok)]
    return max(ada, key=lambda r: str(r["tgl_masuk"])) if ada else None


def simpan_param(ws, nilai):
    """nilai: {kode: angka}; memperbarui baris yang ada."""
    semua = ws.get_all_values()
    header = semua[0]
    kc, kn = header.index("kode"), header.index("nilai")
    for i, r in enumerate(semua[1:], start=2):
        k = r[kc] if len(r) > kc else ""
        if k in nilai:
            ws.update_cell(i, kn + 1, nilai[k])


def simpan_riwayat(ws, tgl, customer, harga_incl, persen, isi, oleh):
    ada = baca(ws)
    nomor = max([int(r["id"]) for r in ada if str(r.get("id", "")).isdigit()] + [0]) + 1
    ws.append_row([nomor, tgl.isoformat(), customer, harga_incl, round(persen, 2), json.dumps(isi, ensure_ascii=False, default=str), oleh,
                   sekarang().isoformat(timespec="seconds")], value_input_option="RAW")
    return nomor


def ubah_riwayat(ws, nomor, customer, harga_incl, persen, isi, oleh, waktu):
    """Perbarui satu baris riwayat (tanggal & pembuat asli tetap)."""
    semua = ws.get_all_values()
    for i, r in enumerate(semua[1:], start=2):
        if str(r[0]).strip() == str(nomor):
            isi = {**isi, "diubah_oleh": oleh, "diubah_pada": waktu}
            ws.update(range_name=f"C{i}:F{i}", values=[[customer, harga_incl, round(persen, 2), json.dumps(isi, ensure_ascii=False, default=str)]],
                      value_input_option="RAW")
            return True
    return False


def simpan_atau_ubah(ws, edit_id, tgl, customer, harga_incl, persen, isi, oleh, waktu):
    """Mode ubah: perbarui baris itu. Baru: simpan; bila isinya persis sama dengan yang sudah ada, tidak dibuat ganda."""
    if edit_id:
        if ubah_riwayat(ws, edit_id, customer, harga_incl, persen, isi, oleh, waktu):
            return edit_id
        raise ValueError("Baris riwayat tidak ditemukan (mungkin sudah dihapus dari sheet).")
    kini = json.dumps(isi, ensure_ascii=False, default=str, sort_keys=True)
    for r in baca(ws):
        try:
            lama = {a: b for a, b in json.loads(r["isi"]).items() if a not in ("diubah_oleh", "diubah_pada")}
        except ValueError:
            continue
        if str(r.get("customer")) == customer and json.dumps(lama, ensure_ascii=False, default=str, sort_keys=True) == kini:
            return r["id"]
    return simpan_riwayat(ws, tgl, customer, harga_incl, persen, isi, oleh)


def hapus_riwayat(ws, nomor):
    """Hapus satu baris riwayat berdasarkan id; True bila ditemukan."""
    for i, r in enumerate(ws.get_all_values()[1:], start=2):
        if str(r[0]).strip() == str(nomor):
            ws.delete_rows(i)
            return True
    return False


from kalkulasi_db import *  # noqa: E402,F401,F403  (harga aspal, biaya, kas jalan otomatis di database CRM)
