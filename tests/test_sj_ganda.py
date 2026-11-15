"""Uji penanganan nomor surat jalan ganda. Jalankan: python -m unittest tests.test_sj_ganda"""
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
for nama in ("gspread", "streamlit"):
    sys.modules.setdefault(nama, types.ModuleType(nama))
try:
    import suratjalan as sj
except Exception as e:   # noqa: BLE001  (dependensi lingkungan uji tidak lengkap)
    sj = None
    ERR = e


class WsPalsu:
    def __init__(self, rows):
        self.rows = [dict(r) for r in rows]
        self.header = list(sj.KOLOM)
        self.ditambah, self.dihapus = [], []

    def row_values(self, n):
        return self.header

    def get_all_records(self, **_):
        return self.rows

    def append_rows(self, baris, **_):
        self.ditambah += baris

    def batch_update(self, *a, **k):
        pass

    def delete_rows(self, i):
        self.dihapus.append(i)


@unittest.skipIf(sj is None, "modul suratjalan tidak bisa diimpor di lingkungan ini")
class Uji(unittest.TestCase):
    def test_baris_ganda_pilih_yang_ditautkan(self):
        rows = [{"no_do": "1", "n_cus": "A", "id_po_dok": ""}, {"no_do": "2", "n_cus": "B"},
                {"no_do": "1", "n_cus": "A", "id_po_dok": "7"}, {"no_do": "1", "n_cus": "A", "id_po_dok": ""}]
        g = sj.baris_ganda(rows)
        self.assertEqual(g, [("1", 4, [2, 5])])   # baris 4 (id_po_dok=7) dipertahankan

    def test_baris_ganda_pilih_terlengkap_lalu_teratas(self):
        rows = [{"no_do": "1", "n_cus": ""}, {"no_do": "1", "n_cus": "A", "tgl_do": "2026-11-14"}, {"no_do": "1", "n_cus": "A", "tgl_do": "2026-11-14"}]
        self.assertEqual(sj.baris_ganda(rows), [("1", 3, [2, 4])])

    def test_rapikan_hapus_dari_bawah(self):
        ws = WsPalsu([{"no_do": "1"}, {"no_do": "1"}, {"no_do": "1"}, {"no_do": "2"}])
        self.assertEqual(sj.rapikan_ganda(ws), 2)
        self.assertEqual(ws.dihapus, sorted(ws.dihapus, reverse=True))

    def test_impor_tak_menambah_ganda_dalam_satu_kiriman(self):
        ws = WsPalsu([])
        rec = {k: "" for k in sj.KOLOM_DBF}
        a, b = dict(rec, no_do="9", n_cus="A"), dict(rec, no_do="9", n_cus="A")
        baru, _, _ = sj.impor(ws, [a, b])
        self.assertEqual(baru, 1)
        self.assertEqual(len(ws.ditambah), 1)


if __name__ == "__main__":
    unittest.main()
