import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import marketing_map as mm


def test_bawaan_tidak_menggabungkan_nama_mirip():
    peta = {}
    assert mm.baku("YESSI", peta) == "YESSI" and mm.baku("YOSIE", peta) == "YOSIE"   # orang berbeda, tidak otomatis digabung
    assert mm.baku("  perdian   nusantar ", peta) == "PERDIAN NUSANTAR"
    assert mm.baku(None, peta) == "" and mm.baku("NULL", peta) == "" and mm.baku("", peta) == ""


def test_pemetaan_admin_dan_edit():
    peta = mm.baca_peta([{"alias": "Perdian Nusantar", "nama": "PERDIAN NUSANTARA"}, {"alias": "", "nama": "X"}, {"alias": "Y", "nama": ""}])
    assert peta == {"PERDIAN NUSANTAR": "PERDIAN NUSANTARA"}
    assert mm.baku("PERDIAN NUSANTAR", peta) == "PERDIAN NUSANTARA"
    baru = mm.gabung_edit(peta, {"PERDIAN NUSANTAR": "", "TEDY": "TEDY KELANA", "AKMAL": "AKMAL"})
    assert baru == {"TEDY": "TEDY KELANA"}                      # kosong / sama dengan alias = tidak digabung; alias lain dibiarkan
    assert mm.gabung_edit({"A": "B", "C": "D"}, {"A": "E"}) == {"A": "E", "C": "D"}


def test_petunjuk_hanya_petunjuk():
    pas = mm.petunjuk_mirip(["TEDY", "TEDDY", "AKMAL", "RIO"])
    assert [(a, b) for a, b, _ in pas] == [("TEDDY", "TEDY")]
