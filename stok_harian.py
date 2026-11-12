"""Laporan stok harian Cilacap (REKAPITULASI STOK HARIAN DAN PENGIRIMAN ASPAL), per bulan, dalam kg.

Sumber baris:
- Penjualan (pengeluaran)  : qty kirim semua surat jalan tidak batal, per tanggal DO.
- JTI Cirebon (penerimaan)  : bagian dari surat jalan di atas yang mobilnya bukan kendaraan unit Cilacap dan bukan plat AA
                              (plat AA = customer ambil sendiri / loco). Tercatat juga di penjualan, jadi tidak mengubah saldo.
- By Kilang Pertamina       : sheet Google 'Data Isi Kilang & AMU', baris dengan kolom 'Stok Masuk ke' = Cilacap, tanggal 'isi tgl'.
- Lainnya                   : input manual (tab StokManual).
Saldo akhir = saldo awal + penerimaan - pengeluaran, berantai dari baris 'Saldo awal' terakhir.
"""
import calendar
import datetime
import re

KOLOM_MANUAL = ["tanggal", "jenis", "qty", "keterangan", "oleh"]
SALDO_AWAL = "Saldo awal"
# jenis input manual -> (baris laporan, arah)  arah: +1 penerimaan, -1 pengeluaran
JENIS_MANUAL = {
    "By Kapal": ("By Kapal", 1),
    "Pinjam Stok Aspindo": ("Pinjam Stok Aspindo", 1),
    "AMU": ("AMU", 1),
    "Gain Kapal": ("Gain Kapal", 1),
    "Pengembalian Stok Aspindo": ("Pengembalian Stok Aspindo", -1),
    "Keluar JTI Cirebon": ("JTI Cirebon", -1),
    "Keluar GBU Cirebon": ("GBU Cirebon", -1),
}
BARIS_TERIMA = ["By Kapal", "By Kilang Pertamina", "JTI Cirebon", "Pinjam Stok Aspindo", "AMU", "Gain Kapal"]
BARIS_KELUAR = ["Penjualan (Kontraktor)", "Pengembalian Stok Aspindo", "JTI Cirebon", "GBU Cirebon"]


def ws_manual(sh):
    from kalkulasi import _ws
    return _ws(sh, "StokManual", KOLOM_MANUAL, 300)


def baca_manual(sh):
    baris = ws_manual(sh).get_all_records(numericise_ignore=["all"])
    return [{k: ("" if r.get(k) is None else str(r.get(k))).strip() for k in KOLOM_MANUAL}
            for r in baris if str(r.get("tanggal", "")).strip()]


# ---------- parsing ----------

def angka_id(v):
    """Angka gaya Indonesia: '18.210' -> 18210, '1.234,5' -> 1234.5, 18210 -> 18210. Gagal -> 0."""
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s or s in ("-", ".", ","):
        return 0.0
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def tanggal_iso(v):
    """'10-11-2026' / '2026-11-10' / '10/11/2026' -> '2026-11-10'; selain itu ''."""
    s = str(v or "").strip()[:10]
    m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
    if m:
        try:
            return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return ""
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        try:
            return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            return ""
    return ""


def parse_tab_kilang(nilai):
    """Baris isi kilang dari satu tab: [{tanggal, tujuan, kg, mobil}].
    Hanya tab yang punya kolom 'Stok Masuk ke' (tab lama memakai kolom 'unit' yang artinya lain, diabaikan)."""
    for i, baris in enumerate(nilai):
        low = [str(c).strip().lower() for c in baris]
        if "stok masuk ke" in low and "volume" in low:
            iv, it, ik = low.index("volume"), (low.index("isi tgl") if "isi tgl" in low else -1), low.index("stok masuk ke")
            imb = low.index("no mobil") if "no mobil" in low else -1
            hasil = []
            for r in nilai[i + 1:]:
                get = lambda j: r[j] if 0 <= j < len(r) else ""
                kg, tgl = angka_id(get(iv)), tanggal_iso(get(it))
                tujuan = str(get(ik)).strip().lower()
                if kg <= 0 or not tgl or not tujuan:
                    continue
                hasil.append({"tanggal": tgl, "tujuan": "Cilacap" if "cilacap" in tujuan else ("Cirebon" if "cirebon" in tujuan else tujuan.title()),
                              "kg": kg, "mobil": str(get(imb)).strip()})
            return hasil
    return []


def id_sheet(teks):
    t = str(teks).strip()
    m = re.search(r"/d/([A-Za-z0-9_-]+)", t)
    return m.group(1) if m else t


def baca_kilang(sesi, file_id):
    """Semua baris isi kilang dari semua tab Google Sheet (yang punya kolom 'Stok Masuk ke')."""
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
        hasil += parse_tab_kilang(rr.json().get("values", []))
    return hasil


# ---------- aturan kendaraan ----------

def norm_plat(p):
    return re.sub(r"\s+", "", str(p or "")).upper()


def plat_aa(p):
    return bool(re.match(r"^AA\d", norm_plat(p)))


def plat_cilacap(kendaraan):
    """Set plat (tanpa spasi) kendaraan yang unitnya Cilacap."""
    return {norm_plat(k.get("no_pol")) for k in kendaraan if "CILACAP" in str(k.get("unit", "")).upper() and str(k.get("no_pol", "")).strip()}


def dari_cirebon(no_mobil, set_cilacap):
    """Surat jalan yang mobilnya dianggap milik JTI Cirebon: bukan armada Cilacap dan bukan plat AA."""
    p = norm_plat(no_mobil)
    return bool(p) and p not in set_cilacap and not plat_aa(p)


# ---------- penyusunan ----------

def kumpulkan_gerakan(sj_list, kendaraan, kilang, manual):
    """Semua gerakan stok: [(tanggal_iso, baris, arah, kg)]. arah +1 terima, -1 keluar. Saldo awal tidak termasuk."""
    cil = plat_cilacap(kendaraan)
    g = []
    for s in sj_list:
        tgl = tanggal_iso(s.get("tgl_do"))
        kg = angka_id(s.get("qbersih_m"))
        if str(s.get("tglbatal", "")).strip() or not tgl or kg <= 0:
            continue
        g.append((tgl, "Penjualan (Kontraktor)", -1, kg))
        if dari_cirebon(s.get("no_mobil"), cil):
            g.append((tgl, "JTI Cirebon", 1, kg))
    for k in kilang:
        if k["tujuan"] == "Cilacap":
            g.append((k["tanggal"], "By Kilang Pertamina", 1, k["kg"]))
    for m in manual:
        j = m.get("jenis")
        tgl = tanggal_iso(m.get("tanggal"))
        kg = angka_id(m.get("qty"))
        if j in JENIS_MANUAL and tgl and kg:
            baris, arah = JENIS_MANUAL[j]
            g.append((tgl, baris, arah, kg))
    return g


def saldo_awal_bulan(gerakan, manual, tahun, bulan):
    """(saldo awal bulan, tanggal seed atau None). Seed = 'Saldo awal' manual terakhir yang tanggalnya <= tanggal 1 bulan itu."""
    awal = datetime.date(tahun, bulan, 1).isoformat()
    seeds = sorted((tanggal_iso(m["tanggal"]), angka_id(m["qty"])) for m in manual
                   if m.get("jenis") == SALDO_AWAL and tanggal_iso(m.get("tanggal")) and tanggal_iso(m["tanggal"]) <= awal)
    if not seeds:
        return 0.0, None
    tgl_seed, nilai = seeds[-1]
    net = sum(arah * kg for t, _, arah, kg in gerakan if tgl_seed <= t < awal)
    return nilai + net, tgl_seed


def susun_bulan(sj_list, kendaraan, kilang, manual, tahun, bulan):
    """Laporan satu bulan: dict(hari, terima, keluar, saldo_awal, saldo, seed). terima/keluar = {baris: {hari: kg}}."""
    g = kumpulkan_gerakan(sj_list, kendaraan, kilang, manual)
    n = calendar.monthrange(tahun, bulan)[1]
    awal, seed = saldo_awal_bulan(g, manual, tahun, bulan)
    terima = {b: {} for b in BARIS_TERIMA}
    keluar = {b: {} for b in BARIS_KELUAR}
    for t, baris, arah, kg in g:
        if t[:7] != f"{tahun:04d}-{bulan:02d}":
            continue
        d = int(t[8:10])
        tab = terima if arah > 0 else keluar
        tab[baris][d] = tab[baris].get(d, 0) + kg
    saldo, s = {}, awal
    for d in range(1, n + 1):
        s += sum(v.get(d, 0) for v in terima.values()) - sum(v.get(d, 0) for v in keluar.values())
        saldo[d] = s
    return {"hari": list(range(1, n + 1)), "terima": terima, "keluar": keluar, "saldo_awal": awal, "saldo": saldo, "seed": seed}


def jumlah(v, dari, sampai):
    return sum(x for d, x in v.items() if dari <= d <= sampai)


def ke_tabel(lap):
    """Matriks tampilan: header + baris. Kolom: uraian, tgl 1..n, JUMLAH 1-15, JUMLAH 16-akhir, JUMLAH bulan."""
    n = len(lap["hari"])
    kepala = ["Uraian"] + [str(d) for d in lap["hari"]] + ["Jumlah 1-15", f"Jumlah 16-{n}", "Jumlah bulan"]

    def baris(label, v):
        return [label] + [v.get(d, 0) or None for d in lap["hari"]] + [jumlah(v, 1, 15), jumlah(v, 16, n), jumlah(v, 1, n)]

    def total(vs):
        t = {}
        for v in vs:
            for d, x in v.items():
                t[d] = t.get(d, 0) + x
        return t
    awal_h = {d: (lap["saldo_awal"] if d == 1 else lap["saldo"][d - 1]) for d in lap["hari"]}
    rows = [["SALDO AWAL"] + [awal_h[d] for d in lap["hari"]] + [None, None, lap["saldo_awal"]], ["PENERIMAAN"] + [None] * (len(kepala) - 1)]
    rows += [baris(b, lap["terima"][b]) for b in BARIS_TERIMA]
    tt = total(lap["terima"].values())
    rows.append(baris("JUMLAH PENERIMAAN", tt))
    rows.append(["TOTAL STOK BARANG"] + [awal_h[d] + tt.get(d, 0) for d in lap["hari"]] + [None, None, None])
    rows.append(["PENGELUARAN"] + [None] * (len(kepala) - 1))
    rows += [baris(b, lap["keluar"][b]) for b in BARIS_KELUAR]
    tk = total(lap["keluar"].values())
    rows.append(baris("JUMLAH PENGELUARAN", tk))
    rows.append(["SALDO AKHIR"] + [lap["saldo"][d] for d in lap["hari"]] + [None, None, lap["saldo"][n]])
    return kepala, rows


def gaya_baris(i, label):
    """(kelompok, tebal) untuk baris ke-i hasil ke_tabel: awal / terima / keluar / saldo."""
    kel = "awal" if i in (0, 9) else "terima" if i <= 8 else "keluar" if i <= 15 else "saldo"
    tebal = kel in ("awal", "saldo") or str(label).startswith(("JUMLAH", "PENERIMAAN", "PENGELUARAN", "TOTAL"))
    return kel, tebal


WARNA = {"awal": ("rgba(128,128,128,0.18)", "808080"), "terima": ("rgba(46,160,67,0.18)", "C6EFCE"),
         "keluar": ("rgba(235,87,87,0.18)", "FFC7CE"), "saldo": ("rgba(30,110,230,0.22)", "BDD7EE")}


def ke_excel(lap, judul):
    """Byte .xlsx laporan satu bulan."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    kepala, rows = ke_tabel(lap)
    wb = Workbook()
    ws = wb.active
    ws.title = "Stok harian"
    ws.append([f"REKAPITULASI STOK HARIAN DAN PENGIRIMAN ASPAL - {judul} (kg)"])
    ws["A1"].font = Font(bold=True, size=12)
    ws.append(kepala)
    for c in ws[2]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDDDDD")
    for i, r in enumerate(rows):
        ws.append(r)
        kel, tebal = gaya_baris(i, r[0])
        for c in ws[ws.max_row]:
            c.fill = PatternFill("solid", fgColor=WARNA[kel][1])
            if tebal:
                c.font = Font(bold=True)
    for row in ws.iter_rows(min_row=3):
        for c in row[1:]:
            c.number_format = '#,##0;[Red]-#,##0'
    ws.column_dimensions["A"].width = 38
    ws.freeze_panes = "B3"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
