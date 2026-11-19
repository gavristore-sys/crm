import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import isi_kilang as ik

NOV = [["mulai Isi kilang cilacap 10-11-2026 , no nota 302/XI/TRUK/2026 (250,000 Kg)"],
       ["No", "No mobil", "Vol SO", "supir", "volume", "unit", "Sisa", "isi tgl", "Stok Masuk ke"],
       ["", "", "250.000"],
       ["1", "B 9372 PFA", "", "TAUFIK", "18.210", "Cirebon", "231.790", "10-11-2026", "Cirebon"],
       ["2", "B 9346 PFA", "", "Waryanto", "18.380", "Cilacap", "213.410", "11-11-2026", "Cirebon"],
       ["", "", "200.000", "tambahan no nota 316/XI/TRUK/2026 tgl 17-11-2026"],
       ["3", "B 9370 PFA", "", "Dwi Hari", "18.030", "Cirebon", "", "18-11-2026", "Cirebon"],
       ["20"]]


def test_tab_modern():
    a, b = ik.parse_tab("November 2026", NOV)
    assert a["total_so"] == 250000 and len(a["baris"]) == 2 and a["total_isi"] == 36590
    assert a["baris"][-1]["sisa"] == 250000 - 36590 and not a["tambahan"]
    assert b["total_so"] == 200000 and "316/XI" in b["judul"] and b["tambahan"]
    assert len(b["baris"]) == 1 and b["baris"][0]["sisa"] == 200000 - 18030
    assert a["mulai"] == "2026-11-10" and b["selesai"] == "2026-11-18"


def test_baris_total_dan_qty_so_bukan_rit():
    tab = [["No", "No mobil", "Vol SO", "supir", "volume", "unit", "Sisa", "isi tgl"],
           ["", "", "100.000"],
           ["1", "B 9370 PFA", "", "Dwi", "18.420", "Cirebon", "81.580", "4-9-2026"],
           ["", "Qty SO", "", "Total Ambil Nota", "399.500", "Selisih nota", "500"],
           ["", "", "500.000", "", "502.210", "", "-2.210"]]
    (p,) = ik.parse_tab("x", tab)
    assert len(p["baris"]) == 1 and p["total_so"] == 100000


def test_tab_lama_tanpa_tanggal_dan_so():
    tab = [["No", "No mobil", "supir", "volume", "unit"],
           ["1", "B 9427 PFA", "Yoyo", "19.240", "Cirebon"],
           ["2", "B 9429 PFA", "Sunata", "18.270", "Cirebon"],
           ["Total", "", "180000", "37.510", ""]]
    (p,) = ik.parse_tab("9 des 2024", tab)
    assert p["baris"][0]["tanggal"] == "2024-12-09" and p["total_so"] == 180000
    assert p["baris"][-1]["sisa"] == 180000 - 37510


def test_tab_rekap_dilewati_dan_per_bulan():
    assert ik.parse_tab("REKAP", [["no", "tgl", "Vol SO"], ["1", "09-12-2024", "180.000"]]) == []
    assert ik.per_bulan(ik.parse_tab("November 2026", NOV)) == {"2026-11": {"kg": 54620.0, "rit": 3}}
