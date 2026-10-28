"""Siklus penagihan dari tabel internal: surat jalan (DBT002) -> permohonan kwitansi (DBT002_mhn) -> kwitansi (DBT003)
-> tanda terima (DBT005) dan pembayaran (DBT004). Keempat tabel selain surat jalan disimpan di tab Sheet masing-masing
sebagai salinan (tiap impor menggantikan isinya), hanya kolom yang dijelaskan pemilik sistem dan hanya data sejak
tahun yang dipilih. Tanpa Streamlit di sini, agar mudah diuji."""
from datetime import date

import gspread
from suratjalan import _teks, angka, batal, kg_hitung, real

TAHUN_AWAL = 2026   # data yang dianalisis: tahun ini dan sesudahnya

# nama tab -> kolom DBF yang disimpan (huruf kecil), ciri kolom untuk mengenali berkas, kolom tanggal untuk penyaring tahun
TABEL = {
    "Permohonan": {"kolom": ["nourut", "tgl_mohon", "no_spb", "ref_no", "qty_keu", "n_mkt", "no_kwt"],
                   "ciri": {"NOURUT", "NO_SPB", "REF_NO"}, "tgl": "tgl_mohon", "nama": "Permohonan kwitansi (DBT002_mhn)"},
    "Kwitansi": {"kolom": ["no_kwt", "tgl_kwt", "k_cus", "nil_kwt", "id_batal", "type_kwt", "nokwt_um"],
                 "ciri": {"NOKWT_UM", "TYPE_KWT", "NIL_KWT"}, "tgl": "tgl_kwt", "nama": "Kwitansi (DBT003)"},
    "Pembayaran": {"kolom": ["no_kwt", "k_cus", "tgl_rk", "nil_bayar", "adm_bank", "total_byr", "btl_byr"],
                   "ciri": {"TOTAL_BYR", "ADM_BANK"}, "tgl": "tgl_rk", "nama": "Pembayaran (DBT004)"},
    "TandaTerima": {"kolom": ["no_ttk", "tgl_ttk", "no_kwt"],
                    "ciri": {"NO_TTK", "TGL_TTK"}, "tgl": "tgl_ttk", "nama": "Tanda terima kwitansi (DBT005)"},
}
CIRI_SJ = {"NO_DO", "NO_MOBIL"}


def jenis_berkas(nama_kolom):
    """'SuratJalan', salah satu kunci TABEL, atau None, dikenali dari nama kolom di berkas DBF (bukan nama berkasnya)."""
    n = {str(x).upper() for x in nama_kolom}
    if CIRI_SJ <= n:
        return "SuratJalan"
    for jenis, t in TABEL.items():
        if t["ciri"] <= n:
            return jenis
    return None


def siapkan(jenis, baris_dbf, tahun=TAHUN_AWAL):
    """Baris hasil dbf.baca_dbf -> (recs teks, dilewati). Baris tanpa tanggal acuan atau sebelum `tahun` dilewati."""
    t = TABEL[jenis]
    recs, lewat = [], 0
    for b in baris_dbf:
        d = b.get(t["tgl"])
        if not isinstance(d, date) or d.year < tahun:
            lewat += 1
            continue
        recs.append({k: _teks(b.get(k)) for k in t["kolom"]})
    return recs, lewat


def ws_tabel(sh, jenis):
    """Tab untuk salah satu tabel TABEL; dibuat otomatis jika belum ada."""
    kolom = TABEL[jenis]["kolom"]
    try:
        return sh.worksheet(jenis)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(jenis, rows=500, cols=len(kolom))
        ws.update(range_name="A1", values=[kolom], value_input_option="RAW")
        return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"])


def ganti_isi(ws, jenis, recs):
    """Gantikan seluruh isi tab dengan `recs` (salinan dari sistem internal, tidak ada kolom milik CRM di sini)."""
    kolom = TABEL[jenis]["kolom"]
    nilai = [kolom] + [[r.get(k, "") for k in kolom] for r in recs]
    ws.clear()
    ws.resize(rows=max(len(nilai) + 20, 100), cols=len(kolom))
    ws.update(range_name="A1", values=nilai, value_input_option="RAW")
    return len(recs)


# ---------- siklus penagihan ----------

TAHAP = ["Bongkar", "Permohonan kwitansi", "Kwitansi", "Tanda terima", "Pembayaran"]
SELESAI, TANPA_KWT = "Selesai", "Tanpa kwitansi"


def _tgl(x):
    try:
        return date.fromisoformat(str(x).strip()[:10])
    except ValueError:
        return None


def _s(x):
    return str(x or "").strip()


def bangun_siklus(sj_list, mhn, kwt, byr, ttk, hari_ini, toleransi_rp=1000.0):
    """Satu baris per surat jalan (yang tidak batal): tahap mana yang sudah/belum, tahap yang sedang ditunggu, dan berapa
    hari tertahan. Tahap: bongkar (flag_real), permohonan (no_spb = no_do), kwitansi (no_kwt pada permohonan ada dan tidak
    batal), tanda terima (no_kwt ada di tanda terima), pembayaran (total_byr tidak batal >= nil_kwt).
    Bila surat jalan punya kwitansi 'P' dan 'U', yang dipakai kwitansi 'P' (pengiriman/realisasi)."""
    mh = {}
    for m in mhn:
        mh.setdefault(_s(m.get("no_spb")), []).append(m)
    kw = {_s(k.get("no_kwt")): k for k in kwt if not _s(k.get("id_batal"))}
    tt = {}
    for t in ttk:
        tt.setdefault(_s(t.get("no_kwt")), []).append(_tgl(t.get("tgl_ttk")))
    bayar, tgl_bayar = {}, {}
    for b in byr:
        if _s(b.get("btl_byr")):
            continue
        n = _s(b.get("no_kwt"))
        bayar[n] = bayar.get(n, 0.0) + angka(b.get("total_byr"))
        d = _tgl(b.get("tgl_rk"))
        if d and (n not in tgl_bayar or d > tgl_bayar[n]):
            tgl_bayar[n] = d
    hasil = []
    for s in sj_list:
        if batal(s):
            continue
        no = _s(s.get("no_do"))
        r = {"no_do": no, "n_cus": _s(s.get("n_cus")), "njobsite": _s(s.get("njobsite")), "tgl_do": _s(s.get("tgl_do")),
             "kg": kg_hitung(s), "id_po_dok": _s(s.get("id_po_dok")), "no_kwt": "", "nilai_kwt": 0.0, "terbayar": 0.0,
             "n_mkt": "", "bongkar": False, "permohonan": False, "kwitansi": False, "tanda_terima": False,
             "bayar": "Belum", "menunggu": "", "hari": None, "tgl_ref": ""}
        if _s(s.get("tdk_kwt")).upper() == "Y":
            r["menunggu"] = TANPA_KWT
            r["bayar"] = "-"
            hasil.append(r)
            continue
        ms = mh.get(no, [])
        kwts = {}
        for m in ms:
            k = kw.get(_s(m.get("no_kwt")))
            if k:
                kwts[_s(k["no_kwt"])] = k
        kp = [k for k in kwts.values() if _s(k.get("type_kwt")).upper() != "U"] or list(kwts.values())
        r["n_mkt"] = next((_s(m.get("n_mkt")) for m in ms if _s(m.get("n_mkt"))), "")
        r["bongkar"] = real(s)
        r["permohonan"] = bool(ms)
        r["kwitansi"] = bool(kp)
        r["tanda_terima"] = bool(kp) and all(_s(k["no_kwt"]) in tt for k in kp)
        r["no_kwt"] = ", ".join(_s(k["no_kwt"]) for k in kp)
        r["nilai_kwt"] = sum(angka(k.get("nil_kwt")) for k in kp)
        r["terbayar"] = sum(bayar.get(_s(k["no_kwt"]), 0.0) for k in kp)
        lunas = r["nilai_kwt"] > 0 and r["terbayar"] >= r["nilai_kwt"] - toleransi_rp
        r["bayar"] = "Lunas" if lunas else ("Sebagian" if r["terbayar"] > 0 else "Belum")
        t_bongkar = _tgl(s.get("tgl_terima")) or _tgl(s.get("tgl_do"))
        t_mohon = min((d for d in (_tgl(m.get("tgl_mohon")) for m in ms) if d), default=None)
        t_kwt = max((d for d in (_tgl(k.get("tgl_kwt")) for k in kp) if d), default=None)
        t_ttk = max((d for k in kp for d in tt.get(_s(k["no_kwt"]), []) if d), default=None)
        if not r["bongkar"]:
            r["menunggu"], ref = TAHAP[0], _tgl(s.get("tgl_do"))
        elif not r["permohonan"]:
            r["menunggu"], ref = TAHAP[1], t_bongkar
        elif not r["kwitansi"]:
            r["menunggu"], ref = TAHAP[2], t_mohon
        elif not r["tanda_terima"]:
            r["menunggu"], ref = TAHAP[3], t_kwt
        elif not lunas:
            r["menunggu"], ref = TAHAP[4], t_ttk or t_kwt
        else:
            r["menunggu"], ref = SELESAI, None
        if ref:
            r["tgl_ref"] = ref.isoformat()
            r["hari"] = max((hari_ini - ref).days, 0)
        hasil.append(r)
    return hasil


def hitung_tahap(siklus):
    """{tahap menunggu: jumlah} termasuk 'Selesai' dan 'Tanpa kwitansi'."""
    c = {t: 0 for t in TAHAP + [SELESAI, TANPA_KWT]}
    for r in siklus:
        c[r["menunggu"]] = c.get(r["menunggu"], 0) + 1
    return c
