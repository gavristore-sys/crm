"""Uji adaptor PgSheet + migrasi, memakai modul CRM yang SUDAH ADA (tugas, suratjalan, penagihan, sheets_io).

Jalankan (butuh Postgres kosong untuk uji; JANGAN arahkan ke database produksi, uji menghapus schema `crm_uji`):
    DATABASE_URL_UJI="postgresql://postgres:sandi@localhost:5432/postgres" CRM_DIR=../crm python -m unittest -v test_pgsheet
"""
import os
import sys
import unittest

AKAR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AKAR, ".."))
sys.path.insert(0, os.environ.get("CRM_DIR", os.path.join(AKAR, "..")))

import pgsheet  # noqa: E402
import migrasi_sheet_ke_pg as mig  # noqa: E402

DSN = os.environ["DATABASE_URL_UJI"]
SKEMA = "crm_uji"


class WsPalsu:
    """Meniru gspread worksheet untuk SUMBER migrasi: get_all_values dengan angka sungguhan (UNFORMATTED)."""
    def __init__(self, title, values): self.title, self.values = title, values
    def get_all_values(self, value_render_option=None, date_time_render_option=None): return self.values


class SheetPalsu:
    def __init__(self, tabs): self.tabs = [WsPalsu(t, v) for t, v in tabs.items()]
    def worksheets(self): return self.tabs


def bersih():
    import psycopg2
    c = psycopg2.connect(DSN); cur = c.cursor()
    cur.execute(f'DROP SCHEMA IF EXISTS {SKEMA} CASCADE'); c.commit(); c.close()


class Dasar(unittest.TestCase):
    def setUp(self):
        bersih()
        self.pg = pgsheet.PgSheet(DSN, schema=SKEMA)

    def tearDown(self):
        bersih()


class TestMigrasi(Dasar):
    def sumber(self):
        return SheetPalsu({
            "Kontak": [["id", "nama_pic", "no_hp", "aktif"],
                       ["1", "Pak Deddy", "6285293525000", "ya"],
                       ["2", "Bu Lili", "", "ya"], [], ["", "", "", ""]],
            "SuratJalan": [["no_do", "k_cus", "kas_jalan", "qbersih_b", "tgl_do", "catatan"],
                           ["20260002", "0223110210", 2114959, 17980.5, "2026-01-13", "ok"],
                           ["20260003", "0223110210", "", 18000, "2026-01-14", ""],
                           ["20260004", "0000000001", 100, 18001, "2026-01-15", "tanda ' kutip \"ganda\" & unicode é"]],
            "Campur": [["a", "b"], ["1", 5], [2, "x"]],     # kolom campur angka/teks -> text, nilai tetap utuh
            "Kosong": [],
        })

    def test_migrasi_dan_validasi(self):
        lap, gagal = mig.migrasi(self.sumber(), self.pg, cetak=lambda *_: None)
        self.assertEqual(gagal, 0)
        self.assertEqual({t: n for t, n, _ in lap}, {"Kontak": 2, "SuratJalan": 3, "Campur": 2})
        self.assertEqual(self.pg.worksheet("Campur").get_all_values(), [["a", "b"], ["1", "5"], ["2", "x"]])
        ws = self.pg.worksheet("SuratJalan")
        # kolom angka bertipe numeric -> angka sungguhan bila UNFORMATTED; teks tetap teks (nol di depan aman)
        r = ws.get_all_records(numericise_ignore=["all"], value_render_option="UNFORMATTED_VALUE")
        self.assertEqual(r[0]["k_cus"], "0223110210")
        self.assertEqual(r[0]["kas_jalan"], 2114959)
        self.assertIsInstance(r[0]["kas_jalan"], int)
        self.assertEqual(r[0]["qbersih_b"], 17980.5)
        self.assertEqual(r[1]["kas_jalan"], "")
        self.assertEqual(r[2]["qbersih_b"], 18001)
        self.assertIn("é", r[2]["catatan"])
        # format biasa -> teks
        r2 = ws.get_all_records(numericise_ignore=["all"])
        self.assertEqual(r2[0]["kas_jalan"], "2114959")

    def test_migrasi_dua_kali(self):
        mig.migrasi(self.sumber(), self.pg, cetak=lambda *_: None)
        msgs = []
        mig.migrasi(self.sumber(), self.pg, cetak=msgs.append)
        self.assertTrue(any("dilewati" in m for m in msgs))
        lap, gagal = mig.migrasi(self.sumber(), self.pg, ulang=True, cetak=lambda *_: None)
        self.assertEqual(gagal, 0)
        lap, gagal = mig.migrasi(self.sumber(), self.pg, cek_saja=True, cetak=lambda *_: None)
        self.assertEqual(gagal, 0)

    def test_cek_mendeteksi_selisih(self):
        mig.migrasi(self.sumber(), self.pg, cetak=lambda *_: None)
        self.pg.worksheet("Kontak").update_cell(2, 2, "Diubah")
        lap, gagal = mig.migrasi(self.sumber(), self.pg, cek_saja=True, cetak=lambda *_: None)
        self.assertEqual(gagal, 1)


class TestApi(Dasar):
    def test_tab_baru_dan_header(self):
        from gspread.exceptions import WorksheetNotFound
        with self.assertRaises(WorksheetNotFound):
            self.pg.worksheet("Tidak Ada")
        ws = self.pg.add_worksheet("Tab Baru", rows=10, cols=3)
        ws.update(range_name="A1", values=[["id", "Nama Lengkap", "x"]], value_input_option="RAW")
        self.assertEqual(ws.row_values(1), ["id", "Nama Lengkap", "x"])
        ws.append_row([1, "Budi", ""], value_input_option="RAW")
        ws.append_rows([[2, "Ani", "z"], [3, "Cici"]], value_input_option="RAW")
        self.assertEqual(ws.get_all_records(numericise_ignore=["all"])[2], {"id": "3", "Nama Lengkap": "Cici", "x": ""})
        self.assertEqual(ws.col_values(1), ["id", "1", "2", "3"])
        self.assertEqual(ws.find("Ani").row, 3)
        self.assertEqual(ws.find("ani", case_sensitive=False).col, 2)
        self.assertIsNone(ws.find("tidak ada"))
        ws.update_cell(3, 3, "baru")
        ws.batch_update([{"range": "B2", "values": [["Budi2"]]}, {"range": "C4", "values": [["k"]]}], value_input_option="RAW")
        self.assertEqual(ws.get_all_values()[1:], [["1", "Budi2", ""], ["2", "Ani", "baru"], ["3", "Cici", "k"]])
        ws.update("D1", [["kolom_baru"]])            # tambah header di kanan (gaya auth._pastikan_kolom)
        ws.update(range_name="C2:D2", values=[["p", "q"]])
        self.assertEqual(ws.row_values(1), ["id", "Nama Lengkap", "x", "kolom_baru"])
        self.assertEqual(ws.row_values(2), ["1", "Budi2", "p", "q"])
        ws.delete_rows(3)
        self.assertEqual([r[0] for r in ws.get_all_values()[1:]], ["1", "3"])
        ws.clear()
        self.assertEqual(ws.get_all_values(), [])
        ws.update(range_name="A1", values=[["a", "b"]])
        ws.append_row([1, 2])
        self.assertEqual(ws.get_all_values(), [["a", "b"], ["1", "2"]])

    def test_numerik_ke_teks_otomatis(self):
        ws = self.pg.impor_tab("T", ["id", "nilai"], ["text", "numeric"], [["1", 10], ["2", 20.5]])
        self.assertEqual(ws.get_all_records(numericise_ignore=["all"], value_render_option="UNFORMATTED_VALUE")[1]["nilai"], 20.5)
        ws.append_row(["3", "bukan angka"])         # kolom numerik menerima teks -> jadi text, data lama utuh
        self.assertEqual([r[1] for r in ws.get_all_values()[1:]], ["10", "20.5", "bukan angka"])

    def test_nama_kolom_aneh(self):
        ws = self.pg.add_worksheet("Aneh")
        ws.update(range_name="A1", values=[["No. DO", "Tgl Kirim", "No. DO", "1abc", ""]])
        self.assertEqual(ws.row_values(1), ["No. DO", "Tgl Kirim", "No. DO", "1abc"])
        ws.append_row(["a", "b", "c", "d", "e"])
        self.assertEqual(ws.row_values(2), ["a", "b", "c", "d", "e"])


class TestModulCrm(Dasar):
    """Modul CRM asli dijalankan di atas PgSheet tanpa diubah."""

    def test_tugas(self):
        import tugas
        ws = tugas.ws_tugas(self.pg)
        n1 = tugas.tambah_tugas(ws, {"id_pelanggan": "1", "nama_customer": "PT A", "judul": "Telepon", "jatuh_tempo": "2026-11-09",
                                      "ditugaskan_ke": "juniorsiahaan", "dibuat_oleh": "juniorsiahaan"})
        n2 = tugas.tambah_tugas(ws, {"judul": "Kedua", "jatuh_tempo": "2026-11-10", "ditugaskan_ke": "x", "dibuat_oleh": "x"})
        self.assertEqual((n1, n2), (1, 2))
        tugas.selesaikan(ws, 1)
        tugas.ubah_tugas(ws, 2, {"judul": "Kedua (ubah)", "status": "selesai"}, "admin")
        d = {r["id"]: r for r in tugas.baca(ws)}
        self.assertEqual(d["1"]["status"], "selesai")
        self.assertTrue(d["1"]["selesai_pada"])
        self.assertEqual(d["2"]["judul"], "Kedua (ubah)")
        self.assertEqual(d["2"]["diubah_oleh"], "admin")
        ws2 = tugas.ws_tugas(self.pg)         # buka ulang tab yang sudah ada
        self.assertEqual(len(tugas.baca(ws2)), 2)

    def test_suratjalan_impor_dan_tautan(self):
        import suratjalan as sj
        ws = sj.ws_suratjalan(self.pg)
        def rec(no, **kw):
            r = {k: "" for k in sj.KOLOM_DBF}
            r.update(no_do=no, tgl_do="2026-11-02", k_cus="0223110210", n_cus="PT X", kas_jalan="2114959", qbersih_b="17980", **kw)
            return r
        self.assertEqual(sj.impor(ws, [rec("20260301"), rec("20260302")]), (2, 0, 0))
        self.assertEqual(sj.impor(ws, [rec("20260301"), rec("20260302")]), (0, 0, 2))
        self.assertEqual(sj.impor(ws, [rec("20260301", no_mobil="B 1 X"), rec("20260303")]), (1, 1, 0))
        sj.atur_tautan(ws, {"20260302": "PO-9"}, "admin")
        d = {r["no_do"]: r for r in sj.baca(ws)}
        self.assertEqual(d["20260301"]["no_mobil"], "B 1 X")
        self.assertEqual(d["20260302"]["id_po_dok"], "PO-9")
        self.assertEqual(d["20260302"]["ditautkan_oleh"], "admin")
        self.assertEqual(d["20260301"]["k_cus"], "0223110210")
        self.assertEqual(len(d), 3)

    def test_penagihan_tabel(self):
        import penagihan
        for jenis in penagihan.TABEL:
            ws = penagihan.ws_tabel(self.pg, jenis)
            self.assertEqual(ws.row_values(1), penagihan.TABEL[jenis]["kolom"])
            self.assertEqual(penagihan.baca(ws), [])

    def test_modul_lain_membuka_tab(self):
        import interaksi, kontak, keluhan, deal, dokumen, stafwa, ketrencana, hakakses, auth, nomor_surat
        for f, nama in [(interaksi.ws_interaksi, "Interaksi"), (kontak.ws_kontak, "Kontak"), (keluhan.ws_keluhan, "Keluhan"),
                        (deal.ws_deal, "Deal"), (dokumen.ws_dokumen, "Dokumen"), (stafwa.ws_staf, "StafWA"),
                        (ketrencana.ws_ket, "KetRencana"), (hakakses.ws_hak, "HakAkses"),
                        (auth.ws_pengguna, "Pengguna"), (nomor_surat.ws_surat, "SuratKeluar"), (nomor_surat.ws_ttd, "TandaTangan")]:
            ws = f(self.pg)
            self.assertEqual(ws.title, nama)
            self.assertTrue(ws.row_values(1), nama)
            f(self.pg)  # kedua kali: tab sudah ada


if __name__ == "__main__":
    unittest.main()
