"""Kinerja per marketing (n_mkt di permohonan kwitansi): volume kirim, penjualan, cash in, piutang.
Aturan sama dengan menu lain supaya angkanya cocok:
- Marketing kwitansi = n_mkt permohonan pertama (nourut terkecil) yang terisi; bila kosong, marketing di data customer.
- Marketing surat jalan = n_mkt permohonan pertama; bila tidak ada, n_mkt SPM (tb_do; PO bila kosong); bila tidak ada, marketing di data customer.
- Volume dan penjualan: penjualan.rekap (sama dengan menu Penjualan tunai & kredit), menurut bulan tanggal surat jalan.
- Cash in: pembayaran bulan itu (tanggal bayar; tgl_rk bila kosong), batal diabaikan, total_byr.
- Piutang: penagihan.bangun_piutang pada tanggal `sd` (sama dengan menu Piutang)."""
import marketing_map as mm
import penjualan as pjl
from crm_data import kunci_nama
from penagihan import _s, angka, bangun_piutang, bangun_siklus, marketing_surat_jalan

TANPA = "(tanpa marketing)"


def marketing_kwitansi(mhn, peta_mkt):
    """{no_kwt: nama marketing baku} dari n_mkt permohonan pertama yang terisi."""
    hasil = {}
    for m in sorted(mhn, key=lambda x: (_s(x.get("no_kwt")), _s(x.get("nourut")).zfill(8))):
        no, mk = _s(m.get("no_kwt")), mm.baku(m.get("n_mkt"), peta_mkt)
        if no and mk:
            hasil.setdefault(no, mk)
    return hasil


def _nama(mk, customer, peta_mkt, mk_cust):
    return mm.baku(mk, peta_mkt) or mm.baku(mk_cust.get(kunci_nama(customer), ""), peta_mkt) or TANPA


def alasan_kosong(s, spm, po):
    """Alasan surat jalan s tidak mendapat n_mkt dari SPM/PO (untuk diagnosa)."""
    idd, no = _s(s.get("id_do")), _s(s.get("no_do"))
    if idd:
        d = [x for x in spm if _s(x.get("id_do")) == idd]
        cara = f"id_do {idd}"
    else:
        d = [x for x in spm if _s(x.get("no_spb")) == no]
        cara = "no_spb = no_do (id_do SJ kosong)"
    if not d:
        return f"tidak ada di tb_do: {cara}"
    d = d[0]
    if _s(d.get("status_do")).upper() == "BATAL":
        return "SPM berstatus BATAL"
    if not _s(d.get("n_mkt")):
        ada_po = any(_s(x.get("id_po")) == _s(d.get("id_po")) for x in po)
        return "n_mkt di tb_do dan tb_po kosong" if ada_po else "n_mkt di tb_do kosong, PO (id_po) tidak ditemukan"
    return ""


def susun(sj_list, mhn, kwt, byr, ttk, nama_kcus, jt_kcus, thn, bln, sd, hari_ini, peta_mkt, mk_cust, boleh=None, spm=None, po=None, diag=None):
    """Mengembalikan (per_marketing, per_customer, tanpa_permohonan):
    per_marketing: {marketing: {kg, sj, penjualan, cash_in, piutang, lewat_tempo}}
    per_customer : {(marketing, customer): {kg, penjualan, cash_in, piutang}}
    tanpa_permohonan: jumlah kg surat jalan bulan itu yang marketing-nya diambil dari data customer (belum ada n_mkt).
    boleh: set kunci_nama customer yang boleh dihitung (None = semua)."""
    ok = (lambda c: True) if boleh is None else (lambda c: kunci_nama(c) in boleh)
    bulan = f"{thn:04d}-{bln:02d}"
    pm, pc = {}, {}

    def tambah(mk, cust, kolom, nilai):
        for d, kunci in ((pm, mk), (pc, (mk, cust))):
            d.setdefault(kunci, {"kg": 0.0, "sj": 0, "penjualan": 0.0, "cash_in": 0.0, "piutang": 0.0, "lewat_tempo": 0.0})[kolom] += nilai

    mhn = sorted(mhn, key=lambda x: (_s(x.get("no_spb")), _s(x.get("nourut")).zfill(8)))   # 'pertama' = nourut terkecil
    siklus = bangun_siklus(sj_list, mhn, kwt, byr, ttk, hari_ini, mkt_sj=marketing_surat_jalan(sj_list, spm or [], po or []))
    tanpa_kg = 0.0
    sj_per_no = {_s(s.get("no_do")): s for s in sj_list}
    for r in siklus:
        if str(r.get("tgl_do", ""))[:7] != bulan or not ok(r["n_cus"]):
            continue
        mk = _nama(r.get("n_mkt"), r["n_cus"], peta_mkt, mk_cust)
        if not mm.baku(r.get("n_mkt"), peta_mkt):
            tanpa_kg += r["kg"]
        if diag is not None:
            sj_r = sj_per_no.get(_s(r.get("no_do")), {})
            asal = r.get("n_mkt_asal") or ("Customer" if mk != TANPA else "-")
            diag.append({"marketing": mk, "customer": r["n_cus"], "no_do": r.get("no_do"), "kg": r["kg"], "asal": asal,
                         "n_mkt_mentah": _s(r.get("n_mkt")),
                         "alasan": "" if r.get("n_mkt") else alasan_kosong(sj_r, spm or [], po or [])})
        tambah(mk, r["n_cus"], "sj", 1)
    for r in pjl.rekap(siklus, sj_list, kwt, byr):
        if r["bulan"] != bulan or not ok(r["customer"]):
            continue
        mk = _nama(r.get("marketing"), r["customer"], peta_mkt, mk_cust)
        tambah(mk, r["customer"], "kg", r["kg"])
        if r["kategori"] in (pjl.TUNAI, pjl.KREDIT):
            tambah(mk, r["customer"], "penjualan", r["nilai"])
    mk_kw = marketing_kwitansi(mhn, peta_mkt)
    cus_kw = {_s(k.get("no_kwt")): nama_kcus.get(_s(k.get("k_cus"))) or _s(k.get("k_cus")) for k in kwt}
    for b in byr:
        t = (_s(b.get("tgl_bayar")) or _s(b.get("tgl_rk")))[:7]
        if t != bulan or _s(b.get("btl_byr")):
            continue
        no = _s(b.get("no_kwt"))
        cust = cus_kw.get(no) or nama_kcus.get(_s(b.get("k_cus"))) or _s(b.get("k_cus"))
        if not ok(cust):
            continue
        mk = mk_kw.get(no) or _nama("", cust, peta_mkt, mk_cust)
        tambah(mk, cust, "cash_in", angka(b.get("total_byr")))
    piutang, _ = bangun_piutang(kwt, byr, ttk, nama_kcus, jt_kcus, sd)
    for p in piutang:
        if p["lunas"] or not ok(p["customer"]):
            continue
        mk = mk_kw.get(_s(p["no_kwt"])) or _nama("", p["customer"], peta_mkt, mk_cust)
        tambah(mk, p["customer"], "piutang", p["sisa"])
        if p.get("lewat"):
            tambah(mk, p["customer"], "lewat_tempo", p["sisa"])
    per_marketing = {k: v for k, v in pm.items()}
    per_customer = {k: v for k, v in pc.items()}
    return per_marketing, per_customer, tanpa_kg
