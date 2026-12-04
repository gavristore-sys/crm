"""Siklus penagihan dari tabel internal: surat jalan (DBT002) -> permohonan kwitansi (DBT002_mhn) -> kwitansi (DBT003)
-> tanda terima (DBT005) dan pembayaran (DBT004). Keempat tabel selain surat jalan disimpan di tab Sheet masing-masing
sebagai salinan (tiap impor menambah atau memperbarui barisnya per nomor, tidak menghapus data bulan lain), hanya kolom yang dijelaskan pemilik sistem dan hanya data sejak
tahun yang dipilih. Tanpa Streamlit di sini, agar mudah diuji."""
from datetime import date, timedelta

import re

from pgsheet import WorksheetNotFound   # tanpa modul gspread (PC uploader) tetap jalan
from crm_data import kunci_nama
from suratjalan import _sama_customer, _teks, angka, batal, kg_bongkar, kg_hitung, kg_kirim, real
from unit import PRODUK_BAWAAN, UNIT_BAWAAN, nama_tab, produk_dari, unit_dari

TAHUN_AWAL = 2019   # data yang diimpor ke Sheet: tahun ini dan sesudahnya
TAHUN_PIUTANG = TAHUN_AWAL   # kwitansi sebelum tahun ini tidak dihitung: DB tidak punya pembayaran lama, jadi kwitansi 2012-2018 tampak belum dibayar (dicoba 2000: saldo membengkak ~80 miliar)

# nama tab -> kolom DBF yang disimpan (huruf kecil), ciri kolom untuk mengenali berkas, kolom tanggal untuk penyaring tahun
TABEL = {
    "Permohonan": {"kolom": ["nourut", "tgl_mohon", "no_spb", "ref_no", "qty_keu", "n_mkt", "no_kwt"],
                   "kunci": ["no_spb", "nourut"], "angka": ["qty_keu"], "ciri": {"NOURUT", "NO_SPB", "REF_NO"}, "tgl": "tgl_mohon", "nama": "Permohonan kwitansi (DBT002_mhn)"},
    "Kwitansi": {"kolom": ["no_kwt", "tgl_kwt", "k_cus", "nil_kwt", "id_batal", "type_kwt", "nokwt_um"],
                 "kunci": ["no_kwt"], "angka": ["nil_kwt"], "ciri": {"NOKWT_UM", "TYPE_KWT", "NIL_KWT"}, "tgl": "tgl_kwt", "nama": "Kwitansi (DBT003)"},
    "Pembayaran": {"kolom": ["no_kwt", "k_cus", "tgl_rk", "tgl_bayar", "nil_bayar", "adm_bank", "total_byr", "btl_byr"],
                   "kunci": ["no_kwt"], "kelompok": True, "angka": ["nil_bayar", "adm_bank", "total_byr"], "ciri": {"TOTAL_BYR", "ADM_BANK"}, "tgl": "tgl_rk", "nama": "Pembayaran (DBT004)"},
    "TandaTerima": {"kolom": ["no_ttk", "tgl_ttk", "no_kwt"],
                    "kunci": ["no_ttk", "no_kwt"], "ciri": {"NO_TTK", "TGL_TTK"}, "tgl": "tgl_ttk", "nama": "Tanda terima kwitansi (DBT005)"},
    # Master customer (DBM001): limit kredit per customer. Satu salinan per folder bulan, jadi limit bisa ditelusuri per bulan.
    "LimitCus": {"kolom": ["bulan", "k_cus", "n_cus", "limit", "kcus_jti", "u_muka"], "sumber": ["k_cus", "n_cus", "limit", "kcus_jti", "u_muka"],
                 "kunci": ["bulan", "k_cus"], "angka": ["limit", "u_muka"], "ciri": {"K_CUS", "N_CUS", "LIMIT", "LMT_KCB", "KCUS_JTI"}, "tgl": "bulan",
                 "nama": "Master customer / limit kredit (DBM001)"},
    # PO customer (tb_po) dan SPM / surat perintah muat (tb_do): sumber n_mkt paling awal, sebelum permohonan kwitansi. Letaknya satu folder dengan DBM001/DBT002.
    "PO": {"kolom": ["id_po", "no_po", "tgl_po", "k_cus", "n_cus", "n_mkt", "status_po"],
           "kunci": ["id_po"], "ciri": {"ID_PO", "JNS_PO", "NO_PO"}, "tgl": "tgl_po", "nama": "PO customer (tb_po)"},
    "SPM": {"kolom": ["id_do", "id_po", "no_do", "tgl_do", "k_cus", "n_cus", "n_mkt", "status_do", "no_spb"],
            "kunci": ["id_do"], "ciri": {"ID_DO", "URUT_DO", "ID_PO"}, "tgl": "tgl_do", "nama": "SPM / surat perintah muat (tb_do)"},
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


_POLA_BULAN = re.compile(r"(?<!\d)(20\d{2})[-_ ]?(0[1-9]|1[0-2])(?!\d)")


def bulan_dari_jalur(jalur):
    """'JTC/202510' -> '202510' (pola tahun+bulan terakhir pada jalur folder), atau ''."""
    m = _POLA_BULAN.findall(str(jalur))
    return f"{m[-1][0]}{m[-1][1]}" if m else ""


def siapkan_limit(baris_dbf, bulan, tahun=TAHUN_AWAL):
    """Baris DBM001 (k_cus, n_cus, limit) -> (recs, dilewati). `bulan` 'YYYYMM' dari nama folder; sebelum `tahun` dilewati."""
    if not bulan or int(bulan[:4]) < tahun:
        return [], len(baris_dbf)
    recs, lewat = [], 0
    for b in baris_dbf:
        k = _teks(b.get("k_cus")) or _teks(b.get("kcus_jti"))
        if not k:
            lewat += 1
            continue
        recs.append({"bulan": bulan, "k_cus": k, "n_cus": _teks(b.get("n_cus")), "limit": _teks(b.get("limit")) or "0",
                     "kcus_jti": _teks(b.get("kcus_jti")), "u_muka": _teks(b.get("u_muka")) or "0"})   # u_muka = saldo pembayaran di muka   # kode customer global: sama di semua unit dan produk (untuk konsolidasi)
    return recs, lewat


def adalah_induk(k_cus):
    """Kode customer DBM001 = 4 digit customer + 6 digit jobsite. Digit ke-5 sampai 10 nol semua (atau tidak ada) = customer induk;
    ada angka = jobsite milik customer itu."""
    k = re.sub(r"\s", "", _s(k_cus))
    return not k[4:10].strip("0")


def limit_pada(baris, sd, kolom="limit", agregat=max, induk_dulu=True):
    """(limit {kunci_nama customer: limit}, bulan_dipakai) dari salinan DBM001 di tab LimitCus: salinan bulan terakhir yang
    <= bulan `sd`; bila belum ada yang sedini itu, salinan paling awal. Beberapa kode customer dengan nama sama: diambil yang terbesar.
    `induk_dulu=True` (bawaan, untuk limit dan u_muka): nilai diambil dari baris customer induk saja (jobsite hanya bila tidak ada induk)."""
    per_bulan = {}
    for r in baris:
        b = re.sub(r"\D", "", _s(r.get("bulan")))[:6]
        if len(b) == 6:
            per_bulan.setdefault(b, []).append(r)
    if not per_bulan:
        return {}, ""
    target = f"{sd.year:04d}{sd.month:02d}"
    ada = sorted(per_bulan)
    pakai = max((b for b in ada if b <= target), default=ada[0])
    hasil, induk, jobsite = {}, {}, {}
    for r in per_bulan[pakai]:
        k = kunci_nama(_s(r.get("n_cus")))
        if induk_dulu:   # induk dan jobsite sering sama-sama memuat nilainya: pakai baris induk, jobsite hanya bila induk tidak ada
            tujuan = induk if adalah_induk(r.get("k_cus")) else jobsite
            tujuan[k] = max(tujuan.get(k, 0.0), angka(r.get(kolom)))
        else:
            hasil[k] = agregat(hasil.get(k, 0.0), angka(r.get(kolom)))
    if induk_dulu:
        hasil = {**jobsite, **induk}
    return hasil, pakai


def ws_tabel(sh, jenis, unit=UNIT_BAWAAN, produk=PRODUK_BAWAAN):
    """Tabel salah satu jenis TABEL untuk sebuah unit dan produk. Di database: satu tabel per jenis untuk semua unit (kolom unit dan produk);
    yang dikembalikan pandangan khusus unit+produk itu. Tanpa database (Google Sheet lama): tab per unit/produk. Dibuat bila belum ada."""
    u, pr = unit_dari(unit), produk_dari(produk)
    kolom = TABEL[jenis]["kolom"] + ["unit", "produk"]
    tab = jenis if hasattr(sh, "_tx") else nama_tab(jenis, u, pr)
    try:
        ws = sh.worksheet(tab)
    except WorksheetNotFound:
        ws = sh.add_worksheet(tab, rows=500, cols=len(kolom))
        ws.update(range_name="A1", values=[kolom], value_input_option="RAW")
    else:
        from sheets_io import pastikan_kolom
        pastikan_kolom(ws, kolom)
    if hasattr(sh, "_tx"):
        from pgsheet import PgWorksheetUnit
        return PgWorksheetUnit(ws.sh, ws.tabel, ws.title, u, pr)
    return ws


def baca(ws):
    return ws.get_all_records(numericise_ignore=["all"], value_render_option="UNFORMATTED_VALUE")


def _sel(jenis, kolom, v):
    """Kolom nominal/jumlah ditulis sebagai angka sungguhan; kolom lain (nomor, tanggal) tetap teks."""
    if kolom in TABEL[jenis].get("angka", []) and str(v).strip() != "":
        try:
            f = float(str(v).strip())
            return int(f) if f == int(f) else f
        except ValueError:
            return v
    return v


def ganti_isi(ws, jenis, recs):
    """Gantikan seluruh isi tab dengan recs (salinan dari sistem internal, tidak ada kolom milik CRM di sini).
    Di PostgreSQL: hapus + isi dalam SATU transaksi (kolom tidak dibuang), sehingga proses yang terputus tidak pernah
    meninggalkan tabel kosong atau setengah terisi."""
    kolom = TABEL[jenis]["kolom"]
    nilai = [kolom] + [[_sel(jenis, k, r.get(k, "")) for k in kolom] for r in recs]
    if hasattr(ws, "ganti_isi"):
        hdr = ws.row_values(1)
        if hdr:   # tulis menurut NAMA kolom di tabel (kolom baru bisa berada di urutan lain, mis. sesudah unit dan produk), bukan posisi
            hdr = [str(h).strip() for h in hdr]
            ws.ganti_isi([[_sel(jenis, h, r.get(h, "")) if h in kolom else "" for h in hdr] for r in recs])
        else:
            ws.ganti_isi(nilai)
        return len(recs)
    ws.clear()
    ws.resize(rows=max(len(nilai) + 20, 100), cols=len(kolom))
    ws.update(range_name="A1", values=nilai, value_input_option="RAW")
    return len(recs)


def gabung_isi(ws, jenis, recs):
    """Seperti gabung_isi_hapus tanpa penghapusan. Mengembalikan (baru, diperbarui, sama, total_baris_tab)."""
    return gabung_isi_hapus(ws, jenis, recs)[:4]


def gabung_isi_hapus(ws, jenis, recs, hapus=None):
    """Gabungkan recs ke isi tab tanpa menghapus baris lain: baris dengan kunci sama diperbarui, yang baru ditambahkan.
    hapus = himpunan kunci (tuple teks) yang sudah tidak ada di berkas sumber: barisnya dihapus dari tab.
    Pembayaran (satu kwitansi bisa banyak baris): semua baris lama sebuah no_kwt diganti oleh baris no_kwt itu di berkas baru.
    Mengembalikan (baru, diperbarui, sama, total_baris_tab, dihapus)."""
    t = TABEL[jenis]
    kolom, kunci = t["kolom"], t["kunci"]
    mentah = baca(ws)
    # kolom angka yang masih tersimpan sebagai teks (impor lama) ditulis ulang sebagai angka walau datanya tidak berubah
    perlu_angka = any(isinstance(r.get(k), str) and r.get(k).strip() != "" for r in mentah for k in t.get("angka", []))
    lama = [{k: _teks(r.get(k, "")) for k in kolom} for r in mentah]
    kunci_r = lambda r: tuple(r[k].strip() for k in kunci)
    n_hapus = 0
    if hapus:
        sebelum = len(lama)
        lama = [r for r in lama if kunci_r(r) not in hapus]
        n_hapus = sebelum - len(lama)
    if t.get("kelompok"):
        baru_k = {kunci_r(r) for r in recs}
        sisa = [r for r in lama if kunci_r(r) not in baru_k]
        ada = {}
        for r in lama:
            ada.setdefault(kunci_r(r), []).append(r)
        sama = sum(len(ada.get(k, [])) for k in baru_k if sorted(map(str, ada.get(k, []))) == sorted(
            str(r) for r in recs if kunci_r(r) == k))
        n_baru = sum(1 for k in baru_k if k not in ada)
        n_ubah = len(baru_k) - n_baru - sum(1 for k in baru_k if k in ada and sorted(map(str, ada[k])) == sorted(
            str(r) for r in recs if kunci_r(r) == k))
        hasil = sisa + [{k: r.get(k, "") for k in kolom} for r in recs]
    else:
        indeks = {kunci_r(r): i for i, r in enumerate(lama)}
        n_baru = n_ubah = sama = 0
        for r in recs:
            r = {k: r.get(k, "") for k in kolom}
            i = indeks.get(kunci_r(r))
            if i is None:
                indeks[kunci_r(r)] = len(lama)
                lama.append(r)
                n_baru += 1
            elif lama[i] == r:
                sama += 1
            else:
                lama[i] = r
                n_ubah += 1
        hasil = lama
    if n_baru or n_ubah or n_hapus or perlu_angka:
        ganti_isi(ws, jenis, hasil)
    return n_baru, n_ubah, sama, len(hasil), n_hapus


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


def marketing_surat_jalan(sj_list, spm, po):
    """{no_do surat jalan: n_mkt} dari SPM (tb_do), bila kosong dari PO (tb_po) induknya. Dipakai hanya bila surat jalan belum punya
    n_mkt dari permohonan kwitansi. Pencocokan SPM: id_do surat jalan = id_do SPM; bila id_do surat jalan kosong (SPM online),
    no_spb SPM = no_do surat jalan. SPM berstatus BATAL dilewati. Surat jalan tanpa SPM yang cocok tidak masuk hasil."""
    po_mkt = {_s(p.get("id_po")): _s(p.get("n_mkt")) for p in po if _s(p.get("n_mkt"))}
    aktif = [d for d in spm if _s(d.get("status_do")).upper() != "BATAL"]
    per_id = {_s(d.get("id_do")): d for d in aktif if _s(d.get("id_do"))}
    per_spb = {_s(d.get("no_spb")): d for d in aktif if _s(d.get("no_spb"))}
    hasil = {}
    for s in sj_list:
        no = _s(s.get("no_do"))
        d = per_id.get(_s(s.get("id_do"))) if _s(s.get("id_do")) else per_spb.get(no)
        if not d:
            continue
        mk = _s(d.get("n_mkt")) or po_mkt.get(_s(d.get("id_po")), "")
        if mk:
            hasil[no] = mk
    return hasil


def bangun_siklus(sj_list, mhn, kwt, byr, ttk, hari_ini, toleransi_rp=1000.0, mkt_sj=None):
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
             "kg": kg_hitung(s), "kg_kirim": kg_kirim(s), "kg_bongkar": kg_bongkar(s) if real(s) and kg_bongkar(s) > 0 else None,
             "id_po_dok": _s(s.get("id_po_dok")), "no_kwt": "", "nilai_kwt": 0.0, "terbayar": 0.0,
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
        r["n_mkt"] = next((_s(m.get("n_mkt")) for m in ms if _s(m.get("n_mkt"))), "")   # permohonan dulu; bila tidak ada, dari SPM/PO
        r["n_mkt_asal"] = "Permohonan" if r["n_mkt"] else ""
        if not r["n_mkt"] and (mkt_sj or {}).get(no):
            r["n_mkt"], r["n_mkt_asal"] = mkt_sj[no], "SPM/PO"
        r["bongkar"] = real(s)
        r["permohonan"] = bool(ms)
        r["kwitansi"] = bool(kp)
        r["tanda_terima"] = bool(kp) and all(_s(k["no_kwt"]) in tt for k in kp)
        r["no_kwt"] = ", ".join(_s(k["no_kwt"]) for k in kp)
        _d_sj = _tgl(s.get("tgl_do"))
        if not kp and _d_sj and (hari_ini - _d_sj).days > 60:
            continue  # SJ > 2 bulan tanpa kwitansi dianggap batal/tidak ditagih: dilewati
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

BELUM_TTK = "Belum ada tanda terima"
BUCKET = ["0-30 hari", "31-60 hari", "61-90 hari", "91-180 hari", "181-270 hari", "271-365 hari", ">365 hari"]
DASAR_KWITANSI, DASAR_TTK = "Tanggal kwitansi", "Tanggal tanda terima"


# Kwitansi yang dianggap sudah lunas oleh keuangan walau pembayarannya tidak ada/tidak cocok di data impor
# (mis. pembayaran utamanya tercatat di nomor kwitansi lain di sumber). {no_kwt: alasan}. Tidak ikut piutang.
LUNAS_MANUAL = {
    "KKJC2111036": "Pembayaran utama Rp128.505.000 tidak tercatat di nomor ini (tercatat di KKJC2111035); dinyatakan lunas oleh keuangan 06-11-2026",
    "KKAC2203005": "Rp147.190.000 PT Deltamarga Adyatama - PT Adrian Marga Karya KSO (JTI Cirebon Curah) tidak ada di Laporan Analisa Posisi Piutang per 24-11-2026",
}

# Saldo kwitansi lama yang dipaksa mengikuti laporan sistem (pembayaran lamanya tidak cocok dengan data impor). {no_kwt: saldo awal}.
SALDO_MANUAL = {"KKAC1209015": 213197468.0, "KGAC1808127": 32331403.0,
                "KJAP1712006": 111221000.0, "KJAP1712014": 121662000.0, "KJAP1712020": 137862000.0, "KJAP1712021": 84726000.0}   # KGAC1808127 (GBU, Tindodi): database 94.051.403, laporan sistem 32.331.403
#   # Tunas Sentosa: di database terbayar Rp138.133.732, di laporan sistem saldonya Rp213.197.468


# Piutang lama (sebelum TAHUN_AWAL) yang masih terbuka menurut laporan sistem. Pembayaran lama tidak ada di database, jadi kwitansi
# 2012-2018 tidak bisa dibaca dari data impor; dicatat di sini sebagai kwitansi terbuka. Hapus barisnya bila sudah lunas di sistem.
# k_cus diisi nama customer (kode customer tidak diketahui; nama dipakai sebagai tampilan). Sumber: Laporan Analisa Posisi Piutang per 24-11-2026.
_LAMA = [("PT TUNAS SENTOSA ABADI", "KKAC1209015", "2012-09-16", 213197468), ("PT TUNAS SENTOSA ABADI", "KKAC1209045", "2012-09-27", 273903300),
         ("PT TUNAS SENTOSA ABADI", "KKAC1210008", "2012-10-03", 284663500), ("PT TUNAS SENTOSA ABADI", "KKAC1303006", "2013-03-15", 1702109750),
         ("PT TUNAS SENTOSA ABADI", "KKAC1305046", "2013-05-31", 264370700), ("PT TUNAS SENTOSA ABADI", "KKAC1306002", "2013-06-03", 117516300),
         ("PT SINAR SAKETI PRATAMA", "KKAC1812111", "2018-12-15", 129000000), ("PT SINAR SAKETI PRATAMA", "KKAC1812119", "2018-12-17", 166500000),
         ("PT SINAR SAKETI PRATAMA", "KKAC1812126", "2018-12-18", 166500000), ("PT TINDODI KARYA LESTARI", "KKAC1808104", "2018-08-10", 108919481)]
# GBU Cirebon Curah: 12 kwitansi PT Tindodi Karya Lestari (Agu-Okt 2018) yang masih terbuka di laporan sistem (total Rp1.411.146.903; sama di laporan 30-09, 31-10, 24-11-2026).
_LAMA_GBU = [("PT TINDODI KARYA LESTARI", n, t, v) for n, t, v in [
    ("KGAC1808127", "2018-08-24", 32331403), ("KGAC1808147", "2018-08-28", 117047000), ("KGAC1808168", "2018-08-30", 115839500),
    ("KGAC1809050", "2018-09-07", 114873500), ("KGAC1809054", "2018-09-09", 119140000), ("KGAC1809088", "2018-09-16", 161000000),
    ("KGAC1809122", "2018-09-22", 117530000), ("KGAC1809133", "2018-09-24", 107145500), ("KGAC1810054", "2018-10-18", 133232000),
    ("KGAC1810064", "2018-10-19", 130416000), ("KGAC1810067", "2018-10-21", 131384000), ("KGAC1810070", "2018-10-21", 131208000)]]


# JTI Cirebon JAP: 4 kwitansi PT Nadzif Putra (Des 2017) yang masih terbuka di laporan sistem (total Rp455.471.000; sama di laporan 30-09, 31-10, 24-11-2026).
_LAMA_JAP = [("PT NADZIF PUTRA", n, t, v) for n, t, v in [
    ("KJAP1712006", "2017-12-13", 111221000), ("KJAP1712014", "2017-12-19", 121662000),
    ("KJAP1712020", "2017-12-21", 137862000), ("KJAP1712021", "2017-12-23", 84726000)]]


def _baris_lama(daftar):
    return [{"no_kwt": n, "tgl_kwt": t, "k_cus": c, "nil_kwt": str(v), "id_batal": "", "type_kwt": "P", "nokwt_um": n} for c, n, t, v in daftar]


PIUTANG_LAMA = {("JTI", "CURAH"): _baris_lama(_LAMA), ("GBU", "CURAH"): _baris_lama(_LAMA_GBU), ("JTI", "JAP"): _baris_lama(_LAMA_JAP)}
NO_PIUTANG_LAMA = {r["no_kwt"] for daftar in PIUTANG_LAMA.values() for r in daftar}


def tambah_piutang_lama(kwt, unit, produk):
    """Daftar kwitansi + piutang lama unit/produk itu (yang belum ada di `kwt`)."""
    ada = {_s(k.get("no_kwt")) for k in kwt}
    return list(kwt) + [dict(r) for r in PIUTANG_LAMA.get((unit, produk), []) if r["no_kwt"] not in ada]


def kwitansi_diabaikan(kwt, toleransi_rp=1000.0):
    """No kwitansi 'P' yang tidak dihitung sebagai piutang karena induk uang mukanya bermasalah:
      - uang muka induknya dibatalkan, atau
      - realisasi itu membuat jumlah realisasi melebihi nilai uang muka (realisasi urut nomor; yang melampaui diabaikan).
    Hanya yang menyangkut uang muka; kwitansi normal tidak disentuh."""
    um = {_s(k.get("no_kwt")): k for k in kwt if _s(k.get("type_kwt")).upper() == "U"}
    per_um = {}
    for k in kwt:
        n, induk = _s(k.get("no_kwt")), _s(k.get("nokwt_um"))
        if _s(k.get("type_kwt")).upper() == "U" or n == induk or _s(k.get("id_batal")) or induk not in um:
            continue
        per_um.setdefault(induk, []).append(k)
    hasil = set()
    for induk, daftar in per_um.items():
        u = um[induk]
        if _s(u.get("id_batal")):
            hasil.update(_s(k.get("no_kwt")) for k in daftar)
            continue
        batas, kum = angka(u.get("nil_kwt")), 0.0
        for k in sorted(daftar, key=lambda x: _s(x.get("no_kwt"))):
            nil = angka(k.get("nil_kwt"))
            if kum + nil > batas + toleransi_rp:
                hasil.add(_s(k.get("no_kwt")))
            else:
                kum += nil
    return hasil


def _bucket(umur):
    """Bucket umur piutang seperti laporan sistem internal. None = belum ada tanggal acuan (belum ada tanda terima)."""
    if umur is None:
        return BELUM_TTK
    for batas, nama in zip((30, 60, 90, 180, 270, 365), BUCKET):
        if umur <= batas:
            return nama
    return BUCKET[-1]


def bangun_piutang(kwt, byr, ttk, nama_kcus, jt_kcus, sd, toleransi_rp=1000.0, tahun_awal=TAHUN_PIUTANG):
    """Posisi piutang sampai tanggal `sd` (date), meniru laporan 'Analisa Posisi Piutang' sistem internal.
    Hanya kwitansi 'P' (normal dan realisasi uang muka) yang tidak batal dan bertanggal < sd (yang bertanggal persis sd tidak dihitung, sama seperti laporan sistem).
      Saldo awal     : kwitansi bertanggal sebelum bulan `sd`, nilainya dikurangi pembayaran (tgl_rk) sebelum bulan `sd`.
      Kwitansi dibuka: nilai kwitansi bertanggal dalam bulan `sd` (tanggal 1 sampai sd).
      Pembayaran     : pembayaran (tgl_bayar; tgl_rk bila kosong) dari tanggal 1 bulan `sd` sampai sd (kwitansi yang dibuka bulan ini: semua
                       pembayaran sampai sd). Total bayar = nil_bayar + adm_bank (total_byr); pembayaran batal diabaikan.
      Saldo akhir    = saldo awal + kwitansi dibuka - total bayar.
    Baris hanya untuk kwitansi yang saldo awal atau dibukanya tidak nol. Umur piutang = sd - tanggal kwitansi
    (bucket 0-30 ... >365). Kolom 'umur', 'bucket_ttk', 'jatuh_tempo', 'lewat' memakai tanggal tanda terima
    (jatuh tempo = tanggal tanda terima + jt_tempo customer, jt_kcus: {k_cus: hari}).
    Uang muka = kwitansi 'U': yang sudah direalisasi = jumlah nil_kwt kwitansi realisasinya (no_kwt <> nokwt_um).
    Mengembalikan (piutang, uang_muka): list of dict."""
    awal_bulan = sd.replace(day=1)
    bayar = {}
    for b in byr:
        d = _tgl(b.get("tgl_bayar")) or _tgl(b.get("tgl_rk"))   # laporan sistem memakai tanggal bayar; tgl_rk bila kosong
        if _s(b.get("btl_byr")) or not d or d > sd:
            continue
        bayar.setdefault(_s(b.get("no_kwt")), []).append((d, angka(b.get("nil_bayar")), angka(b.get("adm_bank")), angka(b.get("total_byr"))))
    tgl_tt = {}
    for t in ttk:
        d = _tgl(t.get("tgl_ttk"))
        n = _s(t.get("no_kwt"))
        if d and d <= sd and (n not in tgl_tt or d > tgl_tt[n]):
            tgl_tt[n] = d
    abaikan = kwitansi_diabaikan(kwt) | set(LUNAS_MANUAL)
    aktif = [k for k in kwt if (not _s(k.get("id_batal")) or _s(k.get("no_kwt")) in SALDO_MANUAL) and _s(k.get("no_kwt")) not in abaikan]
    # Kelebihan bayar (saldo awal negatif) pada sebuah kwitansi dikompensasikan ke kwitansi customer yang sama bernomor berurutan
    # (mis. dibayar Rp200 juta untuk dua kwitansi yang nilainya Rp160 juta: lebihnya mengurangi kwitansi di sebelahnya).
    mentah = {}
    for k in aktif:
        d_k = _tgl(k.get("tgl_kwt"))
        if _s(k.get("type_kwt")).upper() == "U" or not d_k or d_k >= awal_bulan:
            continue
        n_k = _s(k.get("no_kwt"))
        m_k = re.search(r"(\d{6,})", n_k)
        if m_k:
            mentah[n_k] = (_s(k.get("k_cus")), angka(k.get("nil_kwt")) - sum(x[3] for x in bayar.get(n_k, []) if x[0] < awal_bulan), int(m_k.group(1)))
    komp = {}
    for n_neg, (kc_n, a_n, b_n) in sorted(mentah.items()):
        lebih = -a_n
        if lebih <= 0.5:
            continue
        for n_pos, (kc_p, a_p, b_p) in sorted(mentah.items()):
            sisa_p = a_p - komp.get(n_pos, 0.0)
            if lebih > 0.5 and kc_p == kc_n and abs(b_p - b_n) == 1 and sisa_p > 0.5:
                ambil = min(lebih, sisa_p)
                komp[n_pos] = komp.get(n_pos, 0.0) + ambil
                lebih -= ambil
    realisasi = {}
    piutang = []
    for k in aktif:
        no, um = _s(k.get("no_kwt")), _s(k.get("nokwt_um"))
        d_kwt = _tgl(k.get("tgl_kwt"))
        if _s(k.get("type_kwt")).upper() == "U" or not d_kwt or d_kwt > sd:
            continue
        # Kwitansi yang bertanggal persis "sd" dan belum ada pembayarannya tidak dihitung laporan sistem; yang sudah dibayar (tunai) dihitung.
        if d_kwt == sd and not bayar.get(no):
            continue
        kc = _s(k.get("k_cus"))
        nilai = angka(k.get("nil_kwt"))
        if no != um:
            realisasi.setdefault(um, []).append(nilai)
        if d_kwt.year < tahun_awal and no not in NO_PIUTANG_LAMA:   # data lama tetap di Sheet, tetapi tidak ikut piutang (kecuali piutang lama yang dicatat)
            continue
        pay = bayar.get(no, [])
        sebelum = [x for x in pay if x[0] < awal_bulan]
        periode = [x for x in pay if x[0] >= awal_bulan] if d_kwt < awal_bulan else pay
        if d_kwt < awal_bulan:
            awal, dibuka = nilai - sum(x[3] for x in sebelum) - komp.get(no, 0.0), 0.0
            if no in SALDO_MANUAL:
                awal = SALDO_MANUAL[no]
        else:
            awal, dibuka = 0.0, nilai
        if awal <= 0.5 and dibuka <= 0.5:   # kwitansi yang sudah lunas sebelum bulan ini (atau saldonya minus) tidak ditampilkan
            continue
        nil_byr, adm, tot = sum(x[1] for x in periode), sum(x[2] for x in periode), sum(x[3] for x in periode)
        akhir = awal + dibuka - tot
        t_rk = max((x[0] for x in periode), default=None)
        t_ttk = tgl_tt.get(no)
        umur_ttk = max((sd - t_ttk).days, 0) if t_ttk else None
        jt = jt_kcus.get(kc)
        tempo = t_ttk + timedelta(days=int(jt)) if (t_ttk and jt is not None) else None
        lunas = akhir <= toleransi_rp
        umur_kwt = max((sd - d_kwt).days, 0)
        piutang.append({"no_kwt": no, "jenis": "Normal" if no == um else "Realisasi uang muka", "k_cus": kc,
                        "customer": nama_kcus.get(kc) or kc, "tgl_kwt": d_kwt.isoformat(),
                        "tgl_ttk": t_ttk.isoformat() if t_ttk else "", "nilai": nilai, "terbayar": sum(x[3] for x in pay),
                        "awal": awal, "dibuka": dibuka, "pembayaran": nil_byr, "adm": adm, "total_bayar": tot,
                        "sisa": akhir, "lunas": lunas, "tgl_bayar": t_rk.isoformat() if t_rk else "",
                        "umur_kwt": 0 if lunas else umur_kwt,
                        "umur_bayar": max((t_rk - d_kwt).days, 0) if t_rk else None,
                        "jt_hari": int(jt) if jt is not None else None,
                        "umur": umur_ttk, "bucket": _bucket(umur_kwt) if not lunas else "",
                        "bucket_ttk": _bucket(umur_ttk) if not lunas else "",
                        "jatuh_tempo": tempo.isoformat() if tempo else "",
                        "lewat": max((sd - tempo).days, 0) if tempo else None})
    uang_muka = []
    for k in aktif:
        if _s(k.get("type_kwt")).upper() != "U":
            continue
        d = _tgl(k.get("tgl_kwt"))
        if not d or d >= sd or d.year < tahun_awal:
            continue
        no, kc = _s(k.get("no_kwt")), _s(k.get("k_cus"))
        nilai = angka(k.get("nil_kwt"))
        real = realisasi.get(no, [])
        sudah = sum(real)
        sisa = nilai - sudah
        uang_muka.append({"no_kwt": no, "k_cus": kc, "customer": nama_kcus.get(kc) or kc, "tgl_kwt": d.isoformat(),
                          "nilai": nilai, "direalisasi": sudah, "sisa": sisa, "jumlah_realisasi": len(real),
                          "status": "Belum ada realisasi" if not real else ("Sebagian" if sisa > toleransi_rp else "Penuh"),
                          "umur": max((sd - d).days, 0)})
    return piutang, uang_muka


def ringkas_umur_piutang(piutang, dasar=DASAR_KWITANSI):
    """Satu baris per customer: saldo awal, dibuka, pembayaran, adm, total bayar, saldo akhir (total), sisa per bucket umur
    (dihitung dari tanggal kwitansi atau tanggal tanda terima), jumlah kwitansi belum lunas, umur terlama (hari sejak
    tanda terima) dan saldo yang lewat jatuh tempo. Customer yang semua kwitansinya lunas tetap tampil (saldo akhir 0)."""
    kunci_b = "bucket" if dasar == DASAR_KWITANSI else "bucket_ttk"
    per = {}
    for p in piutang:
        g = per.setdefault(p["customer"], {"customer": p["customer"], "kwitansi": 0, "awal": 0.0, "dibuka": 0.0, "pembayaran": 0.0,
                                           "adm": 0.0, "total_bayar": 0.0, "total": 0.0, "lewat_tempo": 0.0, "terlama": None,
                                           BELUM_TTK: 0.0, **{b: 0.0 for b in BUCKET}})
        for kol in ("awal", "dibuka", "pembayaran", "adm", "total_bayar"):
            g[kol] += p[kol]
        g["total"] += p["sisa"]
        if p["lunas"]:
            continue
        g["kwitansi"] += 1
        g[p[kunci_b]] += p["sisa"]
        if p["lewat"]:
            g["lewat_tempo"] += p["sisa"]
        if p["umur"] is not None and (g["terlama"] is None or p["umur"] > g["terlama"]):
            g["terlama"] = p["umur"]
    return sorted(per.values(), key=lambda g: g["total"], reverse=True)
