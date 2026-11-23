import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import types
if "psycopg2" not in sys.modules:
    try:
        import psycopg2  # noqa
    except ImportError:
        class M(types.ModuleType):
            def __getattr__(self, k):
                return lambda *a, **kw: None
        for n in ("psycopg2", "psycopg2.extras", "psycopg2.pool", "psycopg2.sql"):
            sys.modules[n] = M(n)
from selisih_tonase import baris_susut, rekap_supir


def sj(no, supir, m, b, real="Y", batal=""):
    return {"no_do": no, "tgl_do": "2026-11-01", "n_cus": "X", "n_sales": supir, "n_kenek": "k", "no_mobil": "B1",
            "qbersih_m": str(m), "qbersih_b": str(b), "flag_real": real, "tglbatal": batal}


def test_baris_dan_rekap():
    data = [sj("1", "ADI", 10000, 9900), sj("2", "ADI", 10000, 9990), sj("3", "BUDI", 10000, 10000),
            sj("4", "BUDI", 10000, 0), sj("5", "BUDI", 10000, 9000, real="N"), sj("6", "BUDI", 10000, 9000, batal="2026-11-02")]
    b = baris_susut(data)
    assert [r["no_do"] for r in b] == ["1", "2", "3"]
    assert b[0]["persen"] == 1.0 and b[0]["lewat"] and not b[1]["lewat"]
    r = rekap_supir(b)
    assert r[0]["supir"] == "ADI" and abs(r[0]["persen"] - 0.55) < 1e-9 and r[0]["rit_lewat"] == 1
    assert r[1]["persen"] == 0 and r[1]["rit"] == 1


if __name__ == "__main__":
    test_baris_dan_rekap(); print("ok")
