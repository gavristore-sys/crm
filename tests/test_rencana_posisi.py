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
import rencana as r

NILAI = [["", "RENCANA", "Saldo"], ["No", "Customer", "Saldo awal", "M1 (1-7)", "", "M2 (8-14)", ""],
         [1, "PT A", 0, 100, 90, 200, 0], [2, "PT Total X", 0, 0, 0, 50, 0], [3, "JTI HEAD", 0, 0, 0, 0, 0],
         ["", "TOTAL JTI CILACAP", 0, 100, 90, 250, 0], [4, "PT Setelah", 0, 9, 9, 9, 9]]


def test_posisi_sejalan_dengan_parse_tab():
    km, bar = r.posisi_tab(NILAI)
    assert km == {3: (1, 1, 7), 5: (2, 8, 14)}
    assert bar == [(3, "PT A"), (4, "PT Total X")]
    assert [x["customer"] for x in r.parse_tab(NILAI, "Vol")][::2] == [n for _, n in bar]


def test_huruf_kolom():
    assert [r.huruf_kolom(i) for i in (0, 25, 26, 27)] == ["A", "Z", "AA", "AB"]
