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
