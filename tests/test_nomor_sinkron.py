"""Sinkron riwayat surat ke register. python -m unittest tests.test_nomor_sinkron"""
import os
import sys
import types
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
for nama in ("gspread", "drive_io", "sheets_io"):
    m = types.ModuleType(nama)
    m.WorksheetNotFound = Exception
    m.pastikan_kolom = lambda *a, **k: None
    sys.modules.setdefault(nama, m)
import nomor_surat as nsr  # noqa: E402

try:
    import openpyxl
except Exception:  # noqa: BLE001
    openpyxl = None


@unittest.skipIf(openpyxl is None, "openpyxl tidak tersedia")
class Uji(unittest.TestCase):
    def sheet(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "2026"
        ws.cell(2, 2).value = "Nomor Surat"
        for i, n in enumerate(range(48, 56)):   # 48,49 terisi; 50..55 kosong (nomor sudah tercetak)
            r = 3 + i
            ws.cell(r, 2).value = n
            if n <= 49:
                ws.cell(r, 3).value = datetime(2026, 10, 10)
                ws.cell(r, 4).value = f"PT Lama {n}"
        return ws

    def test_isi_baris_kosong_dan_tidak_menimpa(self):
        ws = self.sheet()
        e = [{"n": 49, "tgl": date(2026, 10, 10), "customer": "PT Lama 49", "ket": "PNW", "pic": "J"},
             {"n": 50, "tgl": date(2026, 10, 30), "customer": "PT Sambas Wijaya", "ket": "PNW", "pic": "Junior"},
             {"n": 54, "tgl": date(2026, 11, 19), "customer": "PPK 1.1 Yogyakarta", "ket": "PNW", "pic": "Junior"},
             {"n": 99, "tgl": date(2026, 11, 20), "customer": "X", "ket": "PNW", "pic": "J"}]
        tulis, lewati = nsr.rencana_sinkron(ws, 2026, e)
        self.assertEqual([(b, x["n"]) for b, x in tulis], [(5, 50), (9, 54)])
        self.assertEqual(len(lewati), 2)
        self.assertIn("sudah ada", lewati[0][1])


if __name__ == "__main__":
    unittest.main()
