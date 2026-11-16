"""Kelebihan bayar satu kwitansi dikompensasikan ke kwitansi bernomor berurutan. python -m unittest tests.test_rekap_kelebihan"""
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


class Uji(unittest.TestCase):
    def test_lebih_036_masuk_037(self):
        kwt = [{"no_kwt": "KKJC2512036/I", "k_cus": "T", "nil_kwt": "160289039", "tgl_kwt": "2025-12-21"},
               {"no_kwt": "KKJC2512037/I", "k_cus": "T", "nil_kwt": "160200039", "tgl_kwt": "2025-12-20"}]
        byr = [{"no_kwt": "KKJC2512036/I", "total_byr": "200000000"}, {"no_kwt": "KKJC2512037/I", "total_byr": "120489078"}]
        siklus = [{"no_do": "A1", "tgl_do": "2025-12-19", "kg": 17900, "kwt_rinci": [("KKJC2512037/I", 160200039.0, "")]},
                  {"no_do": "A2", "tgl_do": "2025-12-20", "kg": 17900, "kwt_rinci": [("KKJC2512036/I", 160289039.0, "")]}]
        mhn = [{"no_spb": "A1", "no_kwt": "KKJC2512037/I", "qty_keu": "17900"}, {"no_spb": "A2", "no_kwt": "KKJC2512036/I", "qty_keu": "17900"}]
        hasil = rh.bangun_rekap(siklus, mhn, kwt, byr, {}, 60, 70, date(2026, 11, 16))
        self.assertEqual(sum(r["piutang"] for r in hasil), 0)
        self.assertTrue(all(r["status"] == "Lunas" for r in hasil))


if __name__ == "__main__":
    unittest.main()
