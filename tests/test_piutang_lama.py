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
import penagihan as P


def test_piutang_lama_jti_curah_masuk():
    kwt = P.tambah_piutang_lama([], "JTI", "CURAH")
    piu, _ = P.bangun_piutang(kwt, [], [], {}, {}, date(2026, 11, 24))
    assert len(piu) == 10 and round(sum(p["sisa"] for p in piu)) == 3426680499
    assert all(p["umur_kwt"] > 365 for p in piu)


def test_unit_lain_tidak_kena_dan_tidak_ganda():
    assert P.tambah_piutang_lama([], "JTC", "CURAH") == []
    ada = [{"no_kwt": "KKAC1209015"}]
    assert len(P.tambah_piutang_lama(ada, "JTI", "CURAH")) == 10   # 1 sudah ada + 9 baru


def test_piutang_lama_gbu_curah():
    kwt = P.tambah_piutang_lama([], "GBU", "CURAH")
    piu, _ = P.bangun_piutang(kwt, [], [], {}, {}, date(2026, 11, 24))
    assert len(piu) == 12 and round(sum(p["sisa"] for p in piu)) == 1411146903


def test_piutang_lama_jap():
    kwt = P.tambah_piutang_lama([], "JTI", "JAP")
    piu, _ = P.bangun_piutang(kwt, [], [], {}, {}, date(2026, 11, 24))
    assert len(piu) == 4 and round(sum(p["sisa"] for p in piu)) == 455471000


if __name__ == "__main__":
    test_piutang_lama_jti_curah_masuk(); test_unit_lain_tidak_kena_dan_tidak_ganda(); test_piutang_lama_gbu_curah(); test_piutang_lama_jap(); print("ok")
