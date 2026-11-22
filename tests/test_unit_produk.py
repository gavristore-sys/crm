import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sumber import kenali_arsip
from unit import nama_tab, produk_dari


def test_nama_tab_unit_produk_tetap_kompatibel():
    assert nama_tab("SuratJalan", "JTC", "CURAH") == "SuratJalan"          # data Cilacap yang berjalan: tab lama
    assert nama_tab("SuratJalan", "JTC") == "SuratJalan" and nama_tab("Kwitansi", "") == "Kwitansi"
    assert nama_tab("SuratJalan", "jti") == "SuratJalan_JTI"               # unit lain, produk bawaan: format lama
    assert nama_tab("Kwitansi", "JTE", "emul solution") == "Kwitansi_JTE_EMUL_SOLUTION"
    assert nama_tab("Pembayaran", "GBU", "curah") == "Pembayaran_GBU"
    assert produk_dari(None) == "CURAH"


def test_kenali_arsip():
    assert kenali_arsip("JTI Cirebon (BAG).zip") == ("JTI", "BAG", "keuangan")
    assert kenali_arsip("SJ JTI Emulsi (Drum Emulsi).7z") == ("JTE", "DRUM_EMUL", "surat_jalan")
    assert kenali_arsip("GBU Cirebon (Curah).zip") == ("GBU", "CURAH", "keuangan")
    assert kenali_arsip("JTI Emulsi (Cold Mix).zip") == ("JTE", "COLDMIX", "keuangan")
    assert kenali_arsip("SJ JTI Emulsi (Latex).7z") == ("JTI", "LATEX", "surat_jalan")   # Latex = JTI Cirebon
    for salah in ("data lain.zip", "JTI Bogor (BAG).zip", "JTI Cirebon (Kayu).zip"):
        try:
            kenali_arsip(salah)
            assert False, salah
        except ValueError:
            pass


def test_kenali_tab_lama_untuk_migrasi():
    from gabungkan_tabel import kenali_tab
    assert kenali_tab("Kwitansi_JTE_CURAH_EMUL", "Kwitansi") == ("JTE", "CURAH_EMUL")
    assert kenali_tab("SuratJalan_JTI", "SuratJalan") == ("JTI", "CURAH")
    assert kenali_tab("Kwitansi", "Kwitansi") is None
    assert kenali_tab("Kwitansi_XYZ", "Kwitansi") is None
