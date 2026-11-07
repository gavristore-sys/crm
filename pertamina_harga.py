"""Riwayat harga publish Aspal Pertamina (surat bulanan PT Pertamina Trading & Services, wilayah JBBT), per periode dan produk.
Harga dalam IDR/MT, belum termasuk PPN 11%. Hanya acuan; harga beli sebenarnya ke agen bisa berbeda."""
from __future__ import annotations

import re

KOLOM = ["berlaku", "jenis", "produk", "harga"]
PRODUK_DIST = ["Kapal FOB Cilacap", "Kapal FOB Gresik", "JOS AMU Cilacap", "JOS AKS Cilacap", "Truck Cilacap", "Drum Gresik"]
PRODUK_SATKER = ["Tank Truck Cilacap", "Drum Gresik"]
JENIS = {"Distributor": PRODUK_DIST, "Satker": PRODUK_SATKER}

_DIST = {
    "2026-04-16": [12505970, 12290000, 13105970, 13105970, 13465970, 15500000],
    "2026-07-01": [14231275, 13290000, 14831275, 14831275, 15191275, 16500000],
    "2026-08-01": [14636633, 14410810, 15236633, 15236633, 15596633, 17620810],
    "2026-09-01": [15033841, 14808018, 15633841, 15633841, 15993841, 18018018],
    "2026-11-01": [20091927, 21126104, 20691927, 20691927, 21051927, None],
}
_SATKER = {
    "2026-09-01": [15993841, 18018018],
    "2026-10-01": [17993841, 20018018],
    "2026-11-01": [21051927, None],
}


def data_awal():
    """Isi awal dari PDF Pertamina yang ada (Distributor: Apr II, Jul, Agu, Sep, Nov; Satker: Sep, Okt, Nov)."""
    hasil = []
    for jenis, d in (("Distributor", _DIST), ("Satker", _SATKER)):
        for tgl, harga in d.items():
            for p, h in zip(JENIS[jenis], harga):
                if h:
                    hasil.append({"berlaku": tgl, "jenis": jenis, "produk": p, "harga": h})
    return hasil


def _angka(v):
    try:
        x = float(str(v).replace(".", "").replace(",", ".")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        return None
    return x if x > 0 else None


def rapikan(baris):
    """Bersihkan baris mentah (dict): tanggal TTTT-BB-HH, jenis & produk dikenal, harga angka > 0; urut tanggal. Kembalikan (baris, nomor_salah)."""
    ok, salah = [], []
    for i, r in enumerate(baris, start=1):
        tgl = str(r.get("berlaku") or "").strip()[:10]
        if re.fullmatch(r"\d{4}-\d{2}$", tgl):
            tgl += "-01"
        j, p, h = str(r.get("jenis") or "").strip(), str(r.get("produk") or "").strip(), _angka(r.get("harga"))
        if not any((tgl, j, p, r.get("harga"))):
            continue
        if not (re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])", tgl) and j in JENIS and p and h):
            salah.append(i)
            continue
        ok.append({"berlaku": tgl, "jenis": j, "produk": p, "harga": h})
    ok.sort(key=lambda x: (x["berlaku"], x["jenis"], x["produk"]))
    return ok, salah


def tabel(baris, jenis):
    """Pivot satu jenis: (produk, periode_naik, harga[periode][produk]). Periode terlama dulu."""
    ada = [r for r in baris if r["jenis"] == jenis]
    produk = [p for p in JENIS[jenis] if any(r["produk"] == p for r in ada)] + \
             sorted({r["produk"] for r in ada} - set(JENIS[jenis]))
    periode = sorted({r["berlaku"] for r in ada})
    h = {t: {} for t in periode}
    for r in ada:
        h[r["berlaku"]][r["produk"]] = r["harga"]
    return produk, periode, h


def selisih(produk, periode, h):
    """Daftar baris: periode, periode_sebelumnya, dan per produk (naik/turun Rp, persen) terhadap periode sebelumnya yang ADA harganya."""
    hasil = []
    for k, t in enumerate(periode):
        baris = {"periode": t, "pembanding": None, "produk": {}}
        for p in produk:
            if p not in h[t]:
                continue
            for s in reversed(periode[:k]):
                if p in h[s]:
                    d = h[t][p] - h[s][p]
                    baris["produk"][p] = (d, d / h[s][p] * 100, s)
                    baris["pembanding"] = baris["pembanding"] or s
                    break
        hasil.append(baris)
    return hasil


def ws_pertamina(sh):
    from kalkulasi import _ws
    return _ws(sh, "HargaPertamina", KOLOM, 300)


def _baca(sh):
    from kalkulasi import baca
    return rapikan(baca(ws_pertamina(sh)))[0]


def baca_pertamina(sh):
    """Baris harga publish dari database (tembolok singkat bersama kalkulasi_db; simpan_tabel menghapusnya)."""
    import kalkulasi_db as db
    return db._tembolok(_baca)(sh)


_BLN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def label(tgl):
    t = str(tgl)
    return f"{int(t[8:10]):02d} {_BLN[int(t[5:7]) - 1]} {t[:4]}"


def rp(v):
    return f"{v:,.0f}".replace(",", ".")


def teks_selisih(d, persen):
    if d > 0:
        return f"▲ +{rp(d)} (+{persen:.1f}%)"
    if d < 0:
        return f"▼ −{rp(-d)} (−{-persen:.1f}%)"
    return "● 0 (0,0%)"
