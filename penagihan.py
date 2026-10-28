"""Siklus penagihan dari tabel internal: surat jalan (DBT002) -> permohonan kwitansi (DBT002_mhn) -> kwitansi (DBT003)
-> tanda terima (DBT005) dan pembayaran (DBT004). Keempat tabel selain surat jalan disimpan di tab Sheet masing-masing
sebagai salinan (tiap impor menggantikan isinya), hanya kolom yang dijelaskan pemilik sistem dan hanya data sejak
tahun yang dipilih. Tanpa Streamlit di sini, agar mudah diuji."""
from datetime import date, timedelta

import gspread
from crm_data import kunci_nama
from suratjalan import _sama_customer, _teks, angka, batal, kg_hitung, real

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
             "n_mkt": "", "kg_tagih": 0.0, "kwt_rinci": [], "bongkar": False, "permohonan": False, "kwitansi": False, "tanda_terima": False,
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
        ada_kp = {_s(k["no_kwt"]) for k in kp}
        r["kg_tagih"] = sum(angka(m.get("qty_keu")) for m in ms if not ada_kp or _s(m.get("no_kwt")) in ada_kp)
        r["kwt_rinci"] = [(_s(k["no_kwt"]), angka(k.get("nil_kwt")), bayar.get(_s(k["no_kwt"]), 0.0)) for k in kp]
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


def tagihan_per_po(siklus):
    """{id PO: {kg_tagih, nilai_kwt, terbayar, sisa_tagih}} dari surat jalan yang sudah ditautkan ke PO.
    Satu kwitansi yang memuat beberapa surat jalan hanya dihitung sekali."""
    hasil, dilihat = {}, {}
    for r in siklus:
        i = r["id_po_dok"]
        if not i:
            continue
        h = hasil.setdefault(i, {"kg_tagih": 0.0, "nilai_kwt": 0.0, "terbayar": 0.0, "sisa_tagih": 0.0})
        h["kg_tagih"] += r["kg_tagih"]
        sudah = dilihat.setdefault(i, set())
        for no, nilai, bayar in r["kwt_rinci"]:
            if no not in sudah:
                sudah.add(no)
                h["nilai_kwt"] += nilai
                h["terbayar"] += bayar
    for h in hasil.values():
        h["sisa_tagih"] = h["nilai_kwt"] - h["terbayar"]
    return hasil


# ---------- bukti pembayaran (menu Dokumen) vs pembukuan pembayaran (DBT004) ----------

COCOK, BEDA, BELUM = "Sudah dibukukan", "Nilai berbeda", "Belum dibukukan"


def _peta_nama(peta_kcus):
    """k_cus -> nama (kunci); bila kode customer tidak ada, dicoba lewat 4 digit pertama (kode induk) asalkan hanya satu nama."""
    per4 = {}
    for k, n in peta_kcus.items():
        per4.setdefault(str(k)[:4], set()).add(n)
    def cari(k):
        k = _s(k)
        if k in peta_kcus:
            return peta_kcus[k]
        n = per4.get(k[:4], set())
        return next(iter(n)) if len(n) == 1 else ""
    return cari


def cocokkan_bukti(bukti, byr, peta_kcus, hari_sebelum=3, hari_sesudah=7):
    """Cocokkan Bukti Pembayaran (menu Dokumen) dengan pembayaran di DBT004.
    peta_kcus: {k_cus: kunci_nama customer}. Pembayaran dianggap milik customer yang sama bila nama customer cocok;
    tanggal pembayaran (tgl_rk) harus dalam rentang [tanggal bukti - hari_sebelum, tanggal bukti + hari_sesudah].
    Cocok bila total_byr (satu tanggal, atau seluruh rentang) sama dengan nilai bukti, atau nilai + biaya admin,
    dengan toleransi Rp1.000. Mengembalikan (hasil per bukti, pembayaran tanpa bukti)."""
    nama_dari = _peta_nama(peta_kcus)
    rows = []
    for i, b in enumerate(byr):
        d = _tgl(b.get("tgl_rk"))
        if _s(b.get("btl_byr")) or not d:
            continue
        rows.append({"i": i, "kunci": nama_dari(b.get("k_cus")), "tgl": d, "total": angka(b.get("total_byr")),
                     "no_kwt": _s(b.get("no_kwt"))})
    terpakai, hasil = set(), []
    for bk in bukti:
        kunci = kunci_nama(bk.get("nama_customer", ""))
        t0 = _tgl(bk.get("tanggal_dokumen"))
        nilai = angka(bk.get("nilai"))
        admin = angka(bk.get("biaya_admin"))
        r = {"id": _s(bk.get("id")), "customer": _s(bk.get("nama_customer")), "tanggal": _s(bk.get("tanggal_dokumen")),
             "nilai": nilai, "no_referensi": _s(bk.get("no_referensi")), "status": BELUM, "tgl_rk": "", "total_byr": 0.0,
             "selisih": None, "kwitansi": ""}
        if not t0 or not kunci:
            hasil.append(r)
            continue
        cand = [x for x in rows if _sama_customer(kunci, x["kunci"])
                and t0 - timedelta(days=hari_sebelum) <= x["tgl"] <= t0 + timedelta(days=hari_sesudah)]
        if cand:
            per_tgl = {}
            for x in cand:
                per_tgl.setdefault(x["tgl"], []).append(x)
            # urut: tanggal terdekat dengan tanggal bukti dulu, lalu seluruh rentang
            opsi = [(sum(y["total"] for y in v), v) for _, v in sorted(per_tgl.items(), key=lambda kv: abs((kv[0] - t0).days))]
            opsi.append((sum(x["total"] for x in cand), cand))
            target = [t for t in (nilai, nilai + admin) if t > 0]
            tol = max(1000.0, nilai * 0.0005)
            cocok = next(((tot, v) for tot, v in opsi if any(abs(tot - t) <= tol for t in target)), None)
            tot, v = cocok or min(opsi, key=lambda o: abs(o[0] - nilai))
            ref_nilai = min(target, key=lambda t: abs(tot - t)) if target else nilai
            r.update(status=COCOK if cocok else BEDA, total_byr=tot, selisih=tot - ref_nilai,
                     tgl_rk=", ".join(sorted({x["tgl"].isoformat() for x in v})),
                     kwitansi=", ".join(sorted({x["no_kwt"] for x in v if x["no_kwt"]})))
            if cocok:
                terpakai.update(x["i"] for x in v)
        hasil.append(r)
    sisa = {}
    for x in rows:
        if x["i"] not in terpakai:
            g = sisa.setdefault((x["kunci"], x["tgl"]), {"customer": x["kunci"], "tgl_rk": x["tgl"].isoformat(), "total_byr": 0.0, "kwitansi": set()})
            g["total_byr"] += x["total"]
            g["kwitansi"].add(x["no_kwt"])
    tanpa = [{**g, "kwitansi": ", ".join(sorted(k for k in g["kwitansi"] if k))} for g in sisa.values()]
    return hasil, sorted(tanpa, key=lambda g: g["tgl_rk"], reverse=True)


# ---------- piutang dan uang muka ----------

BUCKET = ["Belum ada tanda terima", "0-30 hari", "31-60 hari", "61-90 hari", ">90 hari"]


def _bucket(umur):
    if umur is None:
        return BUCKET[0]
    return BUCKET[1] if umur <= 30 else BUCKET[2] if umur <= 60 else BUCKET[3] if umur <= 90 else BUCKET[4]


def bangun_piutang(kwt, byr, ttk, nama_kcus, jt_kcus, hari_ini, toleransi_rp=1000.0):
    """Piutang dan uang muka dari kwitansi.
    Piutang = kwitansi 'P' (normal dan realisasi uang muka) yang tidak batal: sisa = nil_kwt - total_byr tidak batal.
    Umur dihitung dari tanggal tanda terima (diterima customer); belum ada tanda terima = bucket tersendiri.
    Jatuh tempo = tanggal tanda terima + jt_tempo customer (jt_kcus: {k_cus: hari}); tanpa jt_tempo tidak dihitung.
    Uang muka = kwitansi 'U': yang sudah direalisasi = jumlah nil_kwt kwitansi realisasinya (no_kwt <> nokwt_um).
    Mengembalikan (piutang, uang_muka): list of dict."""
    bayar = {}
    for b in byr:
        if not _s(b.get("btl_byr")):
            n = _s(b.get("no_kwt"))
            bayar[n] = bayar.get(n, 0.0) + angka(b.get("total_byr"))
    tgl_tt = {}
    for t in ttk:
        d = _tgl(t.get("tgl_ttk"))
        n = _s(t.get("no_kwt"))
        if d and (n not in tgl_tt or d > tgl_tt[n]):
            tgl_tt[n] = d
    aktif = [k for k in kwt if not _s(k.get("id_batal"))]
    realisasi = {}
    piutang = []
    for k in aktif:
        no, um = _s(k.get("no_kwt")), _s(k.get("nokwt_um"))
        if _s(k.get("type_kwt")).upper() == "U":
            continue
        kc = _s(k.get("k_cus"))
        nilai, terbayar = angka(k.get("nil_kwt")), bayar.get(no, 0.0)
        jenis = "Normal" if no == um else "Realisasi uang muka"
        if no != um:
            realisasi.setdefault(um, []).append(nilai)
        t_ttk = tgl_tt.get(no)
        umur = max((hari_ini - t_ttk).days, 0) if t_ttk else None
        jt = jt_kcus.get(kc)
        tempo = t_ttk + timedelta(days=int(jt)) if (t_ttk and jt is not None) else None
        sisa = nilai - terbayar
        piutang.append({"no_kwt": no, "jenis": jenis, "k_cus": kc, "customer": nama_kcus.get(kc) or kc,
                        "tgl_kwt": _s(k.get("tgl_kwt")), "tgl_ttk": t_ttk.isoformat() if t_ttk else "",
                        "nilai": nilai, "terbayar": terbayar, "sisa": sisa, "lunas": sisa <= toleransi_rp,
                        "umur": umur, "bucket": _bucket(umur), "jatuh_tempo": tempo.isoformat() if tempo else "",
                        "lewat": max((hari_ini - tempo).days, 0) if tempo else None})
    uang_muka = []
    for k in aktif:
        if _s(k.get("type_kwt")).upper() != "U":
            continue
        no, kc = _s(k.get("no_kwt")), _s(k.get("k_cus"))
        nilai = angka(k.get("nil_kwt"))
        real = realisasi.get(no, [])
        sudah = sum(real)
        d = _tgl(k.get("tgl_kwt"))
        sisa = nilai - sudah
        uang_muka.append({"no_kwt": no, "k_cus": kc, "customer": nama_kcus.get(kc) or kc, "tgl_kwt": _s(k.get("tgl_kwt")),
                          "nilai": nilai, "direalisasi": sudah, "sisa": sisa, "jumlah_realisasi": len(real),
                          "status": "Belum ada realisasi" if not real else ("Sebagian" if sisa > toleransi_rp else "Penuh"),
                          "umur": max((hari_ini - d).days, 0) if d else None})
    return piutang, uang_muka


def ringkas_umur_piutang(piutang):
    """Satu baris per customer: sisa piutang per bucket umur, total, jumlah kwitansi, dan sisa yang lewat jatuh tempo.
    Hanya kwitansi yang belum lunas."""
    per = {}
    for p in piutang:
        if p["lunas"]:
            continue
        g = per.setdefault(p["customer"], {"customer": p["customer"], "kwitansi": 0, "total": 0.0, "lewat_tempo": 0.0,
                                           "terlama": None, **{b: 0.0 for b in BUCKET}})
        g["kwitansi"] += 1
        g["total"] += p["sisa"]
        g[p["bucket"]] += p["sisa"]
        if p["lewat"]:
            g["lewat_tempo"] += p["sisa"]
        if p["umur"] is not None and (g["terlama"] is None or p["umur"] > g["terlama"]):
            g["terlama"] = p["umur"]
    return sorted(per.values(), key=lambda g: g["total"], reverse=True)
