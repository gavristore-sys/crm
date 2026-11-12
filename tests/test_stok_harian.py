"""Uji hitungan laporan stok harian (tanpa database). Jalankan: python -m unittest -v tests.test_stok_harian"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import stok_harian as sh  # noqa: E402

KEND = [{"no_pol": "B 9313 PFA", "unit": "PT JAYA TRADE INDONESIA - CILACAP"},
        {"no_pol": "E 8749 AT", "unit": "PT JAYA TRADE INDONESIA - CILACAP"}]


def sj(tgl, mobil, kg, batal=""):
    return {"tgl_do": tgl, "no_mobil": mobil, "qbersih_m": kg, "tglbatal": batal}


class UjiStok(unittest.TestCase):
    def test_angka_dan_tanggal(self):
        self.assertEqual(sh.angka_id("18.210"), 18210)
        self.assertEqual(sh.angka_id("1.234,5"), 1234.5)
        self.assertEqual(sh.angka_id(18210), 18210)
        self.assertEqual(sh.tanggal_iso("10-11-2026"), "2026-11-10")
        self.assertEqual(sh.tanggal_iso("x"), "")

    def test_plat(self):
        self.assertTrue(sh.plat_aa("AA 1234 BC"))
        self.assertFalse(sh.plat_aa("B 9313 PFA"))
        cil = sh.plat_cilacap(KEND)
        self.assertFalse(sh.dari_cirebon("B 9313 PFA", cil))
        self.assertFalse(sh.dari_cirebon("AA 1234 BC", cil))
        self.assertTrue(sh.dari_cirebon("B 9372 PFA", cil))

    def test_parse_kilang(self):
        nilai = [["mulai Isi kilang"], ["No", "No mobil", "Vol SO", "supir", "volume", "unit", "Sisa", "isi tgl", "Stok Masuk ke"],
                 ["", "", "250.000"], ["1", "B 9372 PFA", "", "T", "18.210", "Cirebon", "", "10-11-2026", "Cirebon"],
                 ["2", "B 9346 PFA", "", "W", "18.000", "Cilacap", "", "11-11-2026", "Cilacap"], ["12"]]
        r = sh.parse_tab_kilang(nilai)
        self.assertEqual([(x["tujuan"], x["kg"]) for x in r], [("Cirebon", 18210), ("Cilacap", 18000)])
        self.assertEqual(sh.parse_tab_kilang([["No", "No mobil", "volume", "unit"], ["1", "B 1", "18.000", "Cilacap"]]), [])

    def test_laporan_november(self):
        sjs = [sj("2026-11-02", "B 9313 PFA", 100000), sj("2026-11-05", "E 8749 AT", 40000),
               sj("2026-11-06", "AA 1234 BC", 22380), sj("2026-11-07", "B 9313 PFA", 999999, batal="2026-11-07")]
        kilang = [{"tanggal": "2026-11-03", "tujuan": "Cilacap", "kg": 18000, "mobil": ""},
                  {"tanggal": "2026-11-03", "tujuan": "Cirebon", "kg": 50000, "mobil": ""}]
        manual = [{"tanggal": "2026-11-01", "jenis": sh.SALDO_AWAL, "qty": "482646"}]
        lap = sh.susun_bulan(sjs, KEND, kilang, manual, 2026, 11)
        self.assertEqual(lap["saldo_awal"], 482646)
        self.assertEqual(lap["terima"]["JTI Cirebon"], {})
        self.assertEqual(lap["keluar"]["Penjualan (Kontraktor)"], {2: 100000, 5: 40000, 6: 22380})
        self.assertEqual(lap["saldo"][30], 482646 + 18000 - 162380)   # 338.266
        self.assertEqual(lap["saldo"][30], 338266)

    def test_jti_cirebon_netto_nol(self):
        lap = sh.susun_bulan([sj("2026-11-05", "B 9372 PFA", 40000)], KEND, [], [{"tanggal": "2026-11-01", "jenis": sh.SALDO_AWAL, "qty": "1000"}], 2026, 11)
        self.assertEqual(lap["terima"]["JTI Cirebon"], {5: 40000})
        self.assertEqual(lap["keluar"]["Penjualan (Kontraktor)"], {5: 40000})
        self.assertEqual(lap["saldo"][30], 1000)

    def test_saldo_berantai_antar_bulan(self):
        sjs = [sj("2026-11-02", "B 9313 PFA", 1000)]
        manual = [{"tanggal": "2026-11-01", "jenis": sh.SALDO_AWAL, "qty": "5000"},
                  {"tanggal": "2026-11-10", "jenis": "By Kapal", "qty": "300"},
                  {"tanggal": "2026-12-03", "jenis": "Keluar GBU Cirebon", "qty": "50"}]
        des = sh.susun_bulan(sjs, KEND, [], manual, 2026, 12)
        self.assertEqual(des["saldo_awal"], 5000 - 1000 + 300)
        self.assertEqual(des["saldo"][31], 4300 - 50)
        okt = sh.susun_bulan(sjs, KEND, [], manual, 2026, 10)
        self.assertEqual(okt["saldo_awal"], 0)
        self.assertIsNone(okt["seed"])

    def test_excel(self):
        lap = sh.susun_bulan([], KEND, [], [{"tanggal": "2026-11-01", "jenis": sh.SALDO_AWAL, "qty": "10"}], 2026, 11)
        self.assertGreater(len(sh.ke_excel(lap, "November 2026")), 1000)


if __name__ == "__main__":
    unittest.main()
