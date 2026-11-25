import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    import psycopg2  # noqa
except ImportError:
    class M(types.ModuleType):
        def __getattr__(self, k):
            return lambda *a, **kw: None
    for n in ("psycopg2", "psycopg2.extras", "psycopg2.pool", "psycopg2.sql"):
        sys.modules[n] = M(n)
from datetime import date
import kinerja as K


def _data():
    sj = [{"no_do": "D1", "n_cus": "PT A", "tgl_do": "2026-11-03", "qbersih_m": "10000", "qbersih_b": "", "k_cus": "A"},
          {"no_do": "D2", "n_cus": "PT A", "tgl_do": "2026-11-05", "qbersih_m": "5000", "qbersih_b": "", "k_cus": "A"},
          {"no_do": "D3", "n_cus": "PT B", "tgl_do": "2026-11-06", "qbersih_m": "8000", "qbersih_b": "", "k_cus": "B"}]
    mhn = [{"nourut": "2", "no_spb": "D1", "n_mkt": "BUDI", "no_kwt": "K1"},
           {"nourut": "1", "no_spb": "D1", "n_mkt": "SARI", "no_kwt": "K1"},
           {"nourut": "1", "no_spb": "D2", "n_mkt": "SARI", "no_kwt": "K1"}]
    kwt = [{"no_kwt": "K1", "tgl_kwt": "2026-11-10", "k_cus": "A", "nil_kwt": "150000000", "type_kwt": "P", "nokwt_um": "K1"}]
    byr = [{"no_kwt": "K1", "k_cus": "A", "tgl_bayar": "2026-11-20", "nil_bayar": "50000000", "adm_bank": "0", "total_byr": "50000000"}]
    return sj, mhn, kwt, byr


def test_marketing_kwitansi_ikut_permohonan_pertama():
    _, mhn, _, _ = _data()
    assert K.marketing_kwitansi(mhn, {}) == {"K1": "SARI"}


def test_susun_per_marketing():
    sj, mhn, kwt, byr = _data()
    pm, pc, tanpa = K.susun(sj, mhn, kwt, byr, [], {"A": "PT A", "B": "PT B"}, {}, 2026, 11, date(2026, 11, 24), date(2026, 11, 24),
                            {}, {K.kunci_nama("PT B"): "ANI"})
    assert pm["SARI"]["cash_in"] == 50000000 and pm["SARI"]["piutang"] == 100000000
    assert pm["SARI"]["kg"] == 15000 and pm["SARI"]["sj"] == 2
    assert pm["ANI"]["kg"] == 8000                 # tanpa permohonan: marketing dari data customer
    assert tanpa == 8000
    assert ("SARI", "PT A") in pc
    pm2, *_ = K.susun(sj, mhn, kwt, byr, [], {"A": "PT A", "B": "PT B"}, {}, 2026, 11, date(2026, 11, 24), date(2026, 11, 24), {}, {}, boleh={K.kunci_nama("PT B")})
    assert "SARI" not in pm2 and pm2["(tanpa marketing)"]["kg"] == 8000


def test_marketing_surat_jalan_dari_spm_dan_po():
    import penagihan as P
    po = [{"id_po": "P1", "n_mkt": "AKMAL"}, {"id_po": "P2", "n_mkt": "PUTRI"}]
    spm = [{"id_do": "D1", "id_po": "P1", "no_do": "001/DO", "n_mkt": "", "no_spb": "", "status_do": "CLOSE"},      # n_mkt SPM kosong -> dari PO
           {"id_do": "D2", "id_po": "P2", "no_do": "002/DO", "n_mkt": "DINAR", "no_spb": "S2", "status_do": "CLOSE"},  # SPM online tak ada id_do di SJ -> lewat no_spb
           {"id_do": "D3", "id_po": "P1", "no_do": "003/DO", "n_mkt": "RIDWAN", "no_spb": "", "status_do": "BATAL"}]
    sj = [{"no_do": "S1", "id_do": "D1", "nomor_do": ""}, {"no_do": "S2", "id_do": "", "nomor_do": ""},
          {"no_do": "S3", "id_do": "D3", "nomor_do": ""}, {"no_do": "S4", "id_do": "", "nomor_do": "001/DO"}]
    assert P.marketing_surat_jalan(sj, spm, po) == {"S1": "AKMAL", "S2": "DINAR"}
    # permohonan didahulukan: SPM hanya dipakai bila permohonan tidak punya n_mkt
    sj2 = [{"no_do": "S1", "id_do": "D1", "n_cus": "A", "tgl_do": "2026-11-03", "qbersih_m": "1000"},
           {"no_do": "S2", "id_do": "", "n_cus": "B", "tgl_do": "2026-11-04", "qbersih_m": "1000"}]
    mhn = [{"nourut": "1", "no_spb": "S1", "n_mkt": "SARI", "no_kwt": ""}]
    sik = P.bangun_siklus(sj2, mhn, [], [], [], date(2026, 11, 24), mkt_sj=P.marketing_surat_jalan(sj2, spm, po))
    assert {r["no_do"]: r["n_mkt"] for r in sik} == {"S1": "SARI", "S2": "DINAR"}


def test_jenis_berkas_po_dan_spm():
    import penagihan as P
    kol_po = ["ID_PO", "ID_KONTRAK", "JNS_PO", "NO_PO", "TGL_PO", "N_MKT"]
    kol_do = ["ID_DO", "URUT_DO", "ID_PO", "NO_DO", "JNS_DO", "TGL_DO", "N_MKT", "NO_SPB"]
    assert P.jenis_berkas(kol_po) == "PO" and P.jenis_berkas(kol_do) == "SPM"
    assert P.jenis_berkas(["NO_DO", "NO_MOBIL", "ID_DO"]) == "SuratJalan"
