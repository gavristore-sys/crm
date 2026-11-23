"""Selisih tonase bongkar terhadap tonase muat, dan rekam jejak susut per supir. Tanpa pandas."""
from suratjalan import batal, kg_bongkar, kg_kirim, real

TOLERANSI_PERSEN = 0.5   # susut sampai 0,5% dari tonase muat masih wajar


def baris_susut(sj_list, toleransi=TOLERANSI_PERSEN):
    """Satu baris per surat jalan yang sudah direalisasi (flag_real=Y), tidak batal, muat > 0 dan bongkar > 0.
    selisih = muat - bongkar (positif = susut); persen = selisih / muat * 100."""
    hasil = []
    for s in sj_list:
        k, b = kg_kirim(s), kg_bongkar(s)
        if batal(s) or not real(s) or k <= 0 or b <= 0:
            continue
        sel = k - b
        pct = sel / k * 100
        hasil.append({"no_do": s.get("no_do", ""), "tgl": str(s.get("tgl_do", "")), "customer": s.get("n_cus", ""),
                      "supir": str(s.get("n_sales", "")).strip() or "(tanpa nama)", "kenek": s.get("n_kenek", ""),
                      "no_mobil": s.get("no_mobil", ""), "muat": k, "bongkar": b, "selisih": sel, "persen": pct,
                      "lewat": pct > toleransi})
    return hasil


def rekap_supir(baris):
    """Per supir: rit, total muat/bongkar/susut, persen tertimbang (total susut / total muat), jumlah dan porsi rit
    yang susutnya melewati toleransi. Urut dari persen susut tertinggi."""
    p = {}
    for r in baris:
        d = p.setdefault(r["supir"], {"supir": r["supir"], "rit": 0, "muat": 0.0, "bongkar": 0.0, "selisih": 0.0, "rit_lewat": 0, "kg_lewat": 0.0, "terburuk": 0.0})
        d["rit"] += 1
        d["muat"] += r["muat"]
        d["bongkar"] += r["bongkar"]
        d["selisih"] += r["selisih"]
        if r["lewat"]:
            d["rit_lewat"] += 1
            d["kg_lewat"] += r["selisih"]
        d["terburuk"] = max(d["terburuk"], r["persen"])
    hasil = []
    for d in p.values():
        d["persen"] = d["selisih"] / d["muat"] * 100 if d["muat"] else 0.0
        d["persen_rit_lewat"] = d["rit_lewat"] / d["rit"] * 100
        hasil.append(d)
    return sorted(hasil, key=lambda d: (-d["persen"], -d["rit"]))
