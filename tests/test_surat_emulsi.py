"""Surat penawaran: produk emulsi per drum memakai tabel dua kolom harga. python -m unittest tests.test_surat_emulsi"""
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
try:
    import surat_pdf as sp
except Exception as e:  # noqa: BLE001
    sp = None


@unittest.skipIf(sp is None, "reportlab tidak tersedia")
class Uji(unittest.TestCase):
    D = {"tanggal": date(2026, 1, 19), "nomor": "004/X/I/26", "kepada": "PPK", "ketentuan": "x", "ttd_nama": "A", "ttd_jabatan": "B"}

    def test_satuan(self):
        self.assertEqual(sp.satuan_produk("Aspal Emulsi CSS-1"), "drum")
        self.assertEqual(sp.satuan_produk("Aspal Pen 60/70"), "ton")
        self.assertEqual(sp.satuan_produk("Aspal Emulsi CSS-1", "Ton"), "ton")
        self.assertEqual(sp.satuan_produk("Aspal Pen 60/70", "Drum 200 kg"), "drum")

    def test_dari_editor_buang_baris_kosong(self):
        h = sp.produk_dari_editor([{"Jenis produk": "Aspal Emulsi", "Harga (Rp)": 2400000, "Satuan": None},
                                   {"Jenis produk": "", "Harga (Rp)": 0, "Satuan": "Ton"}])
        self.assertEqual(h, [("Aspal Emulsi", 2400000.0, "drum")])

    def test_pdf_semua_bentuk_produk(self):
        for produk in ([("Pen 60/70", 10500000)], [("Pen 60/70", 10500000, "ton"), ("Emulsi", 2400000, "drum")], [("Emulsi", 2400000)]):
            self.assertTrue(sp.buat_pdf({**self.D, "produk": produk}).startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
