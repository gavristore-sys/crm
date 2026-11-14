"""Uji harga kompetitor (tanpa database). Jalankan: python -m unittest tests.test_hargakompetitor"""
import datetime
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
for nama in ("gspread", "streamlit"):   # modul berat tak dibutuhkan untuk uji logika murni
    sys.modules.setdefault(nama, types.ModuleType(nama))
import hargakompetitor as hk  # noqa: E402


class WsPalsu:
    def __init__(self):
        self.baris = [hk.KOLOM[:]]

    def row_values(self, n):
        return self.baris[n - 1]

    def col_values(self, n):
        return [r[n - 1] for r in self.baris]

    def append_row(self, r, value_input_option=None):
        self.baris.append(list(r))


def rec(**k):
    d = {"nama_customer": "PT A", "kompetitor": "Pesaing X", "harga": "10.500", "satuan": "Rp/kg", "tanggal": "2026-11-10"}
    d.update(k)
    return d


class Uji(unittest.TestCase):
    def setUp(self):
        hk.hari_ini = lambda: datetime.date(2026, 11, 14)
        hk.pastikan_kolom = lambda ws, k: None

    def test_angka_dan_satuan(self):
        self.assertEqual(hk.angka("10.500"), 10500)
        self.assertEqual(hk.per_kg("10.500.000", "Rp/ton"), 10500)
        self.assertEqual(hk.per_kg(10500, "Rp/kg"), 10500)

    def test_tambah(self):
        ws = WsPalsu()
        self.assertEqual(hk.tambah_harga(ws, rec()), 1)
        self.assertEqual(hk.tambah_harga(ws, rec(harga="10.200.000", satuan="Rp/ton")), 2)
        h = ws.baris[0]
        self.assertEqual(ws.baris[2][h.index("harga_rp_kg")], 10200)
        self.assertEqual(ws.baris[2][h.index("id")], 2)

    def test_validasi(self):
        ws = WsPalsu()
        for salah in (rec(nama_customer=""), rec(kompetitor=" "), rec(harga="0"), rec(satuan="Rp/liter"),
                      rec(harga="10", satuan="Rp/kg"), rec(harga="10.500", satuan="Rp/ton"), rec(tanggal="2026-12-01"), rec(tanggal="x")):
            with self.assertRaises(ValueError, msg=str(salah)):
                hk.tambah_harga(ws, salah)

    def test_ubah_dan_batal(self):
        panggilan = []
        hk.edit_kolom = lambda ws, ids, nilai: panggilan.append((ids, nilai))
        lama = {"nama_customer": "PT A", "kompetitor": "X", "harga": "10500", "satuan": "Rp/kg", "tanggal": "2026-11-10"}
        hk.ubah_harga(None, 5, lama, {"harga": "10.800.000", "satuan": "Rp/ton"}, "budi")
        ids, nilai = panggilan[-1]
        self.assertEqual((ids, nilai["harga_rp_kg"], nilai["diubah_oleh"]), (["5"], 10800, "budi"))
        with self.assertRaises(ValueError):
            hk.ubah_harga(None, 5, lama, {"harga": "5"}, "budi")
        with self.assertRaises(ValueError):
            hk.ubah_harga(None, 5, lama, {"batal": "Y"}, "budi")
        with self.assertRaises(ValueError):
            hk.ubah_harga(None, 5, lama, {"kompetitor": " "}, "budi")
        hk.batalkan(None, 5, "budi")
        self.assertEqual(panggilan[-1][1]["batal"], "Y")

    def test_ringkas(self):
        b = [{"kompetitor": "x", "tanggal": "2026-11-01", "harga_rp_kg": "10000", "batal": ""},
             {"kompetitor": "X", "tanggal": "2026-11-10", "harga_rp_kg": "11000", "batal": ""},
             {"kompetitor": "x", "tanggal": "2026-11-11", "harga_rp_kg": "5000", "batal": "Y"},
             {"kompetitor": "Y", "tanggal": "2026-01-01", "harga_rp_kg": "9000", "batal": ""}]
        r = hk.ringkas(b, hari=datetime.date(2026, 11, 14))
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["catatan"], r[0]["terendah"], r[0]["rata_rata"], r[0]["tertinggi"]), (2, 10000, 10500, 11000))


if __name__ == "__main__":
    unittest.main()
