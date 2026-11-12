"""Uji pembacaan pengumuman ICP (Kepmen ESDM) dari judul berita. Jalankan: python -m unittest tests.test_icp"""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pasar_eksternal import _icp_dari_judul, sumber_icp  # noqa: E402

T = datetime.date(2026, 11, 11)


class UjiIcp(unittest.TestCase):
    def test_judul(self):
        kasus = [("ICP Oktober 2026 Ditetapkan USD117,24 per Barel", (datetime.date(2026, 10, 31), 117.24)),
                 ("Tensi Geopolitik Memanas ICP September 2026 Melonjak ke Angka US 112 81 per Barel", (datetime.date(2026, 9, 30), 112.81)),
                 ("Kesepakatan OPEC+ Pengaruhi ICP Oktober 2025, Kementerian ESDM Tetapkan Sebesar US$63,62 per Barel", (datetime.date(2025, 10, 31), 63.62)),
                 ("Ketegangan Geopolitik Dorong ICP September Naik ke US$112,81 per Barel", (datetime.date(2026, 9, 30), 112.81)),
                 ("Oversupply Minyak Dunia Tekan ICP Desember ke Level USD61,10 per Barel", (datetime.date(2025, 12, 31), 61.10)),
                 ("Berita lain tanpa angka", None)]
        for judul, harap in kasus:
            self.assertEqual(_icp_dari_judul(judul, T), harap, judul)

    def test_rss_utamakan_esdm(self):
        rss = """<rss><channel>
<item><title>ICP Oktober 2026 Tembus USD117,00 per Barel</title><link>https://media.lain/x</link><source>Media Lain</source><pubDate>Wed, 11 Nov 2026 07:00:00 GMT</pubDate></item>
<item><title>ICP Oktober 2026 Ditetapkan USD117,24 per Barel</title><link>https://migas.esdm.go.id/post/x</link><source>migas.esdm.go.id</source><pubDate>Wed, 11 Nov 2026 08:00:00 GMT</pubDate></item>
</channel></rss>"""
        out = sumber_icp(rss)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][0], datetime.date(2026, 10, 31))
        self.assertEqual(out[0][2], 117.24)
        self.assertEqual(out[0][4], "esdm.go.id (Kepmen)")

    def test_rss_kosong(self):
        with self.assertRaises(ValueError):
            sumber_icp("<rss><channel></channel></rss>")


if __name__ == "__main__":
    unittest.main()
