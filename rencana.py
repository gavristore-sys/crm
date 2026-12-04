"""Rencana volume dan cash in bulanan (spreadsheet di Google Drive) dibandingkan dengan realisasi dari data internal
(surat jalan dan pembayaran). Tanpa Streamlit di sini, agar mudah diuji.

Bentuk spreadsheet rencana: satu file per bulan ('Oktober 26', 'Rencana Januari 26', ...), tab 'Vol (<Bulan> <Tahun>)' untuk volume (kg)
dan 'Cash in (<Tahun>)' untuk pembayaran (Rp). Tiap tab punya baris judul minggu ('M1 (1-10)', ...) dengan kolom Rencana di kolom
judul itu dan Realisasi di kolom sebelahnya; satu baris per customer (kolom A nomor, kolom B nama)."""
import difflib
import re
import datetime
from datetime import date

from crm_data import kunci_nama
from suratjalan import angka, batal, kg_kirim

BULAN = ["januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus", "september", "oktober", "november", "desember"]
SINGKAT = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "agu": 8, "ags": 8, "sep": 9, "okt": 10, "nov": 11, "des": 12}
POLA_MINGGU = re.compile(r"M\s*(\d)\s*\(\s*(\d+)\s*-\s*(\d+)\s*\)", re.I)


def bulan_dari_judul(judul):
    """'Oktober 26' / 'Rencana Januari 26' -> (2026, 10); 'Rencana 2026' atau yang tidak dikenal -> None."""
    t = str(judul).lower()
    bulan = next((i + 1 for i, b in enumerate(BULAN) if re.search(rf"\b{b}\b", t)), None)
    if bulan is None:
        bulan = next((n for k, n in SINGKAT.items() if re.search(rf"\b{k}[a-z]*\b", t)), None)
    m = re.search(r"\b(20)?(\d{2})\b", t)
    if bulan is None or not m:
        return None
    return 2000 + int(m.group(2)), bulan


def angka_sel(v):
    """Nilai sel -> float; '-', kosong, atau teks lain -> 0. Teks '18.000' (titik ribuan) dibaca 18000."""
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").strip()
    if not s or set(s) <= {"-", " "}:
        return 0.0
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):
        return float(s.replace(".", "").replace(",", "."))
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return 0.0


def _nomor(v):
    try:
        return int(float(str(v).strip()))
    except ValueError:
        return None


def parse_tab(nilai, jenis):
    """nilai: baris-baris sel sebuah tab (list of list). jenis 'Vol' atau 'CashIn'.
    Mengembalikan list {customer, minggu, dari, sampai, rencana, realisasi_sheet, saldo} satu per customer per minggu."""
    kolom_minggu = {}      # kolom rencana -> (minggu, dari, sampai)
    awal = None
    for i, baris in enumerate(nilai):
        ketemu = {}
        for j, c in enumerate(baris):
            m = POLA_MINGGU.search(str(c))
            if m:
                ketemu[j] = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if ketemu:
            kolom_minggu, awal = ketemu, i + 1
            break
    if not kolom_minggu:
        return []
    kol_saldo = None
    for baris in nilai[:awal + 2]:
        for j, c in enumerate(baris):
            if "saldo" in str(c).lower():
                kol_saldo = j
    hasil = []
    for baris in nilai[awal:]:
        baris = list(baris) + [""] * 3
        nama = str(baris[1]).strip()
        # baris total ("TOTAL JTI CILACAP", "GRAND TOTAL ...") mengakhiri tabel; nama customer yang memuat kata Total
        # (mis. "PT Total Soyuren Indonesia") tidak boleh dianggap baris total
        if nama.upper().startswith(("TOTAL", "GRAND TOTAL")) or str(baris[0]).strip().upper().startswith(("TOTAL", "GRAND")):
            break
        if _nomor(baris[0]) is None or not nama or nama.upper().startswith("JTI"):
            continue
        saldo = angka_sel(baris[kol_saldo]) if kol_saldo is not None and kol_saldo < len(baris) else 0.0
        for j, (mg, dari, sampai) in sorted(kolom_minggu.items()):
            hasil.append({"customer": nama, "minggu": mg, "dari": dari, "sampai": sampai, "rencana": angka_sel(baris[j]),
                          "realisasi_sheet": angka_sel(baris[j + 1]) if j + 1 < len(baris) else 0.0, "saldo": saldo, "jenis": jenis})
    return hasil


# ---------- Google Sheets lewat sesi Drive (AuthorizedSession) ----------

def daftar_file_rencana(sesi, folder_id):
    """Spreadsheet di folder: [{id, name, bulan}] dengan bulan = (tahun, bulan) atau None."""
    import drive_io
    hasil = []
    for f in drive_io.daftar_anak(sesi, folder_id):
        if f["mimeType"] == "application/vnd.google-apps.spreadsheet":
            hasil.append({"id": f["id"], "name": f["name"], "bulan": bulan_dari_judul(f["name"])})
    return sorted(hasil, key=lambda x: (x["bulan"] or (0, 0)), reverse=True)


def _judul_tab(sesi, file_id):
    import drive_io
    r = drive_io._periksa(drive_io._kirim(sesi, "GET", f"https://sheets.googleapis.com/v4/spreadsheets/{file_id}",
                                          params={"fields": "sheets.properties.title"}), "Membaca daftar tab")
    return [s["properties"]["title"] for s in r.json().get("sheets", [])]


def _nilai_tab(sesi, file_id, judul):
    import drive_io
    r = drive_io._periksa(drive_io._kirim(
        sesi, "GET", f"https://sheets.googleapis.com/v4/spreadsheets/{file_id}/values/{_q(judul)}",
        params={"valueRenderOption": "UNFORMATTED_VALUE"}), f"Membaca tab {judul}")
    return r.json().get("values", [])


def _q(judul):
    from urllib.parse import quote
    return quote("'" + judul.replace("'", "''") + "'", safe="")


def pilih_tab(judul_tab, tahun, bulan):
    """(tab_vol, tab_cash) untuk bulan itu: 'Vol (...)' yang memuat nama bulan, dan 'Cash in (tahun)'."""
    nama = BULAN[bulan - 1]
    singkat = next((k for k, n in SINGKAT.items() if n == bulan), nama[:3])
    vol = next((t for t in judul_tab if t.lower().startswith("vol") and (nama in t.lower() or re.search(rf"\b{singkat}", t.lower()))
                and str(tahun) in t), None)
    cash = next((t for t in judul_tab if t.lower().startswith("cash in") and str(tahun) in t), None)
    if tahun <= 2025:      # tab Cash in 2025 diabaikan
        cash = None
    return vol, cash


def baca_rencana(sesi, file_id, tahun, bulan):
    """Rencana satu bulan dari satu file: {'Vol': [...], 'CashIn': [...], 'tab_vol', 'tab_cash'}."""
    judul = _judul_tab(sesi, file_id)
    vol, cash = pilih_tab(judul, tahun, bulan)
    return {"Vol": parse_tab(_nilai_tab(sesi, file_id, vol), "Vol") if vol else [],
            "CashIn": parse_tab(_nilai_tab(sesi, file_id, cash), "CashIn") if cash else [],
            "tab_vol": vol, "tab_cash": cash}


# ---------- Penyuntingan rencana dari web, disinkronkan ke spreadsheet ----------

def huruf_kolom(n):
    """Indeks kolom 0-based -> huruf A1 (0 -> A, 26 -> AA)."""
    h = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        h = chr(65 + r) + h
    return h


def posisi_tab(nilai):
    """Letak sel rencana di tab: ({kolom_rencana(0-based): (minggu, dari, sampai)}, [(nomor_baris_sheet(1-based), nama)]).
    Aturan baris sama dengan parse_tab (baris TOTAL mengakhiri tabel)."""
    kolom_minggu, awal = {}, None
    for i, baris in enumerate(nilai):
        ketemu = {}
        for j, c in enumerate(baris):
            m = POLA_MINGGU.search(str(c))
            if m:
                ketemu[j] = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if ketemu:
            kolom_minggu, awal = ketemu, i + 1
            break
    if not kolom_minggu:
        return {}, []
    baris_cus = []
    for i in range(awal, len(nilai)):
        baris = list(nilai[i]) + [""] * 3
        nama = str(baris[1]).strip()
        if nama.upper().startswith(("TOTAL", "GRAND TOTAL")) or str(baris[0]).strip().upper().startswith(("TOTAL", "GRAND")):
            break
        if _nomor(baris[0]) is None or not nama or nama.upper().startswith("JTI"):
            continue
        baris_cus.append((i + 1, nama))
    return kolom_minggu, baris_cus


def tulis_sel(sesi, file_id, judul_tab, perubahan):
    """perubahan: {(baris_sheet_1based, kolom_0based): angka}. Hanya sel itu yang ditulis (sel lain, rumus, dan format tidak disentuh)."""
    import drive_io
    if not perubahan:
        return 0
    data = [{"range": f"'{judul_tab.replace(chr(39), chr(39) * 2)}'!{huruf_kolom(k)}{b}", "values": [[v]]}
            for (b, k), v in sorted(perubahan.items())]
    drive_io._periksa(drive_io._kirim(
        sesi, "POST", f"https://sheets.googleapis.com/v4/spreadsheets/{file_id}/values:batchUpdate",
        json={"valueInputOption": "USER_ENTERED", "data": data}), "Menulis rencana ke spreadsheet")
    return len(data)


# ---------- pencocokan nama dan realisasi ----------

def inti_nama(s):
    """Nama customer tanpa badan usaha dan keterangan dalam kurung: 'CV Multi Daya (Ancol)' -> 'MULTI DAYA'."""
    t = re.sub(r"\([^)]*\)", " ", str(s))
    k = kunci_nama(t)
    return " ".join(x for x in k.split() if x not in {"PT", "CV", "UD", "PD"})


def cocokkan_nama(nama, kandidat):
    """Kunci customer aktual yang paling cocok dengan nama di rencana, atau None. kandidat: iterable kunci_nama aktual."""
    peta = {}
    for k in kandidat:
        peta.setdefault(inti_nama(k), k)
    n = inti_nama(nama)
    if n in peta:
        return peta[n]
    cocok = difflib.get_close_matches(n, list(peta), n=1, cutoff=0.88)
    return peta[cocok[0]] if cocok else None


def realisasi_volume(sj_list, tahun, bulan):
    """{kunci_customer: {hari: kg}} dari surat jalan bertanggal DO pada bulan itu (yang batal diabaikan); kg = tonase kirim (qbersih_m), bukan hasil bongkar."""
    hasil = {}
    for s in sj_list:
        t = str(s.get("tgl_do", ""))[:10]
        if len(t) != 10 or t[:7] != f"{tahun:04d}-{bulan:02d}" or batal(s):
            continue
        d = hasil.setdefault(kunci_nama(s.get("n_cus", "")), {})
        d[int(t[8:10])] = d.get(int(t[8:10]), 0.0) + kg_kirim(s)
    return hasil


BATAS_TUNAI_HARI = 1   # bayar paling lama 1 hari setelah tanggal kwitansi = pembelian tunai


def tanggal_kwitansi(kwt):
    """{no_kwt: tanggal kwitansi (date)} untuk menentukan pembelian tunai."""
    hasil = {}
    for k in kwt:
        t = str(k.get("tgl_kwt") or "").strip()[:10]
        try:
            hasil[str(k.get("no_kwt", "")).strip()] = datetime.date.fromisoformat(t)
        except ValueError:
            pass
    return hasil


def hari_ke_bayar(b, tgl_kwt):
    """Selisih hari tanggal bayar dikurangi tanggal kwitansi untuk satu baris pembayaran (None bila tidak diketahui)."""
    dk = tgl_kwt.get(str(b.get("no_kwt", "")).strip())
    t = (str(b.get("tgl_bayar") or "").strip() or str(b.get("tgl_rk") or "").strip())[:10]
    try:
        return (datetime.date.fromisoformat(t) - dk).days if dk else None
    except ValueError:
        return None


def realisasi_cashin(byr, nama_kcus, tahun, bulan, tgl_kwt=None, bagian="piutang", batas_hari=BATAS_TUNAI_HARI):
    """{kunci_customer: {hari: Rp}} dari pembayaran (tanggal bayar; tgl_rk bila kosong), pembayaran batal diabaikan.
    Pembelian tunai = pembayaran yang tanggal bayarnya paling lama `batas_hari` (1) hari setelah tanggal kwitansinya.
    bagian 'piutang' = di luar pembelian tunai (dibandingkan dengan rencana), 'tunai' = hanya pembelian tunai (terpisah)."""
    tgl_kwt = tgl_kwt or {}
    hasil = {}
    for b in byr:
        t = (str(b.get("tgl_bayar", "")).strip() or str(b.get("tgl_rk", "")).strip())[:10]
        if len(t) != 10 or t[:7] != f"{tahun:04d}-{bulan:02d}" or str(b.get("btl_byr") or "").strip():
            continue
        sel = hari_ke_bayar(b, tgl_kwt)
        if (sel is not None and sel <= batas_hari) != (bagian == "tunai"):
            continue
        k = kunci_nama(nama_kcus.get(str(b.get("k_cus", "")).strip()) or str(b.get("k_cus", "")))
        d = hasil.setdefault(k, {})
        d[int(t[8:10])] = d.get(int(t[8:10]), 0.0) + angka(b.get("total_byr"))
    return hasil


def susun(rencana, real, minggu_bawaan=None):
    """Gabungkan rencana (hasil parse_tab) dengan realisasi {kunci: {hari: nilai}}.
    Mengembalikan (baris, tanpa_rencana, tanpa_realisasi):
      baris: [{customer, kunci, minggu, dari, sampai, rencana, realisasi, saldo}] (nama rencana yang cocok ke customer aktual yang sama digabung)
      tanpa_rencana: customer yang punya realisasi tetapi tidak ada di rencana (muncul juga di baris dengan rencana 0)
      tanpa_realisasi: nama di rencana (rencana > 0) yang tidak cocok dengan customer aktual mana pun."""
    kunci_aktual = list(real)
    kunci_plan, urut = {}, []
    for r in rencana:
        if r["customer"] not in kunci_plan:
            kunci_plan[r["customer"]] = cocokkan_nama(r["customer"], kunci_aktual) or "~" + kunci_nama(r["customer"])
            urut.append(r["customer"])
    gabung, nama_tampil = {}, {}
    for r in rencana:
        k = kunci_plan[r["customer"]]
        nama_tampil.setdefault(k, r["customer"])
        g = gabung.setdefault((k, r["minggu"]), {"dari": r["dari"], "sampai": r["sampai"], "rencana": 0.0, "saldo": 0.0, "nama": set()})
        g["rencana"] += r["rencana"]
        if r["customer"] not in g["nama"]:
            g["saldo"] += r.get("saldo", 0.0)
            g["nama"].add(r["customer"])
    minggu_pola = {m: (v["dari"], v["sampai"]) for (_, m), v in gabung.items()}
    if not minggu_pola and minggu_bawaan:   # belum ada rencana sama sekali: realisasi tetap ditampilkan memakai pembagian minggu bawaan
        minggu_pola = dict(minggu_bawaan)
    baris = []
    for (k, m), g in sorted(gabung.items(), key=lambda x: (nama_tampil[x[0][0]].upper(), x[0][1])):
        hari = real.get(k, {})
        baris.append({"customer": nama_tampil[k], "kunci": k, "minggu": m, "dari": g["dari"], "sampai": g["sampai"],
                      "rencana": g["rencana"], "realisasi": sum(v for h, v in hari.items() if g["dari"] <= h <= g["sampai"]), "saldo": g["saldo"]})
    sudah = {k for (k, _) in gabung}
    tanpa_rencana = []
    for k, hari in real.items():
        if k in sudah or sum(hari.values()) <= 0:
            continue
        tanpa_rencana.append(k)
        for m, (dari, sampai) in sorted(minggu_pola.items()):
            baris.append({"customer": k.title(), "kunci": k, "minggu": m, "dari": dari, "sampai": sampai, "rencana": 0.0,
                          "realisasi": sum(v for h, v in hari.items() if dari <= h <= sampai), "saldo": 0.0})
    ada_real = {b["kunci"] for b in baris if b["realisasi"] > 0}
    tanpa_realisasi = sorted({nama_tampil[k] for (k, _), g in gabung.items() if k.startswith("~") and g["rencana"] > 0 and k not in ada_real})
    return baris, tanpa_rencana, tanpa_realisasi


def rencana_sampai(baris, hari_ini, tahun, bulan):
    """Total rencana yang sudah jatuh tempo: minggu yang sudah dimulai pada `hari_ini` (minggu berjalan ikut dihitung penuh)."""
    if (hari_ini.year, hari_ini.month) > (tahun, bulan):
        batas = 31
    elif (hari_ini.year, hari_ini.month) < (tahun, bulan):
        batas = 0
    else:
        batas = hari_ini.day
    return sum(b["rencana"] for b in baris if b["dari"] <= batas)
