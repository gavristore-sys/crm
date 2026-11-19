"""Kompensasi manual hanya untuk pasangan 036/I -> 037/I. python -m unittest tests.test_rekap_kelebihan"""
import os
import sys
import types
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
for nama in ("gspread", "sheets_io"):
    m = types.ModuleType(nama)
    m.WorksheetNotFound = Exception
    m.pastikan_kolom = lambda *a, **k: None
    sys.modules.setdefault(nama, m)
import rekap_hutang as rh  # noqa: E402


def susun(no_a, no_b):
    kwt = [{"no_kwt": no_a, "k_cus": "T", "nil_kwt": "160289039", "tgl_kwt": "2025-12-21"},
           {"no_kwt": no_b, "k_cus": "T", "nil_kwt": "160200039", "tgl_kwt": "2025-12-20"}]
    byr = [{"no_kwt": no_a, "total_byr": "200000000"}, {"no_kwt": no_b, "total_byr": "120489078"}]
    siklus = [{"no_do": "A1", "tgl_do": "2025-12-19", "kg": 17900, "kwt_rinci": [(no_b, 160200039.0, "")]},
              {"no_do": "A2", "tgl_do": "2025-12-20", "kg": 17900, "kwt_rinci": [(no_a, 160289039.0, "")]}]
    mhn = [{"no_spb": "A1", "no_kwt": no_b, "qty_keu": "17900"}, {"no_spb": "A2", "no_kwt": no_a, "qty_keu": "17900"}]
    return rh.bangun_rekap(siklus, mhn, kwt, byr, {}, 60, 70, date(2026, 11, 16))


class Uji(unittest.TestCase):
    def test_pasangan_manual_lunas(self):
        self.assertEqual(sum(r["piutang"] for r in susun("KKJC2512036/I", "KKJC2512037/I")), 0)

    def test_pasangan_lain_tidak_berubah(self):
        hasil = susun("KKJC2512050/I", "KKJC2512051/I")
        self.assertAlmostEqual(sum(r["piutang"] for r in hasil), 39710961, places=0)


if __name__ == "__main__":
    unittest.main()


class UjiUmur(unittest.TestCase):
    def test_umur_per_tahun_tertimbang(self):
        h = date(2026, 11, 19)
        baris = [  # lunas: 100 juta dibayar 30 hari setelah kwitansi; sisa piutang 300 juta umur 90 hari
            {"tgl_kwt": date(2025, 10, 1), "tgl_bayar": date(2025, 10, 31), "bayar": 100.0, "piutang": 0.0},
            {"tgl_kwt": date(2025, 8, 21), "tgl_bayar": None, "bayar": 0.0, "piutang": 300.0}]
        baris[1]["tgl_kwt"] = date(2026, 11, 19) - __import__("datetime").timedelta(days=90)
        hasil = rh.umur_per_tahun(baris, h)
        self.assertAlmostEqual(hasil[2025]["penagihan"], 30.0)
        self.assertIsNone(hasil[2025]["sisa"])
        self.assertAlmostEqual(hasil[2026]["sisa"], 90.0)
        self.assertAlmostEqual(hasil[2026]["penagihan"], 90.0)
