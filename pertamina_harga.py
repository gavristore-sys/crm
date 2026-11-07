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


# ---------- baca otomatis surat PDF Pertamina ----------
_BULAN = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7, "agustus": 8,
          "september": 9, "oktober": 10, "november": 11, "desember": 12}


def teks_pdf(data):
    """Teks dari PDF berisi teks (pypdf). '' bila PDF berupa gambar hasil scan."""
    import io
    from pypdf import PdfReader
    try:
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    except Exception:
        return ""


def _produk_dari(seg):
    s = " ".join(seg.split()).lower()
    if "fob" in s:
        return "Kapal FOB Gresik" if "gresik" in s else "Kapal FOB Cilacap"
    if "jos amu" in s:
        return "JOS AMU Cilacap"
    if "jos aks" in s:
        return "JOS AKS Cilacap"
    if "tank truck" in s:
        return "Tank Truck Cilacap"
    if "truck" in s:
        return "Truck Cilacap"
    if "drum" in s:
        return "Drum Gresik"
    return None


def parse_surat(teks):
    """Dari teks surat -> {'jenis','berlaku','harga': {produk: angka}, 'catatan': [..]}; nilai yang tak terbaca = None."""
    import re
    t = " ".join(teks.split())
    jenis = None
    if re.search(r"bagi\s+Distributor|Distributor\s+Aspal\s+Pertamina", t, re.I):
        jenis = "Distributor"
    elif re.search(r"Satuan\s+Kerja|Satker|Dinas\s+Pekerjaan\s+Umum", t, re.I):
        jenis = "Satker"
    berlaku = None
    m = re.search(r"TMT\s+(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", t, re.I)
    if m and m.group(2).lower() in _BULAN:
        berlaku = f"{int(m.group(3)):04d}-{_BULAN[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    harga, catatan = {}, []
    awal = re.search(r"Produk\s+Harga", t)
    isi = t[awal.end():] if awal else t
    isi = re.split(r"Keterangan\s*:", isi)[0]
    for m in re.finditer(r"(.*?)(?:(\d{1,3}(?:\.\d{3}){2})\s*IDR\s*/\s*MT|(Menunggu\s+Informasi\s+Lebih\s+Lanjut))", isi, re.S):
        p = _produk_dari(m.group(1))
        if not p:
            continue
        if m.group(2):
            harga[p] = float(m.group(2).replace(".", ""))
        else:
            harga[p] = None
            catatan.append(f"{p}: harga belum diumumkan Pertamina, dilewati.")
    return {"jenis": jenis, "berlaku": berlaku, "harga": harga, "catatan": catatan}


_PROMPT = """Ini surat informasi harga jual Aspal Pertamina. Balas HANYA JSON:
{"jenis": "Distributor" atau "Satker" (Distributor jika surat untuk Distributor Aspal Pertamina; Satker jika untuk Satuan Kerja/Dinas),
 "berlaku": "TTTT-BB-HH" (tanggal TMT/mulai berlaku),
 "harga": [{"produk": "...", "harga": angka rupiah per MT tanpa titik}]}
Nama produk harus salah satu dari: Kapal FOB Cilacap, Kapal FOB Gresik, JOS AMU Cilacap, JOS AKS Cilacap, Truck Cilacap, Tank Truck Cilacap, Drum Gresik.
(Bitumen Curah Kapal FOB Eks Refinery Unit IV Cilacap = Kapal FOB Cilacap; Kapal FOB Eks Bitumen Plant Gresik = Kapal FOB Gresik;
Curah JOS AMU = JOS AMU Cilacap; Curah JOS AKS = JOS AKS Cilacap; Curah Truck = Truck Cilacap; Curah Tank Truck = Tank Truck Cilacap; Bitumen Drum = Drum Gresik.)
Produk yang harganya belum diumumkan (misal 'Menunggu Informasi Lebih Lanjut') jangan dimasukkan. Jangan menebak angka."""


def baca_surat_ai(klien, data, nama, model="claude-sonnet-5-5"):
    """Baca surat hasil scan dengan Claude (cadangan bila PDF tak berisi teks)."""
    from baca_dokumen import ambil_json, siapkan_berkas
    resp = klien.messages.create(model=model, max_tokens=800, messages=[
        {"role": "user", "content": [siapkan_berkas(data, nama), {"type": "text", "text": _PROMPT}]}])
    teks = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
    d = ambil_json(teks)
    harga = {}
    for r in d.get("harga") or []:
        p, h = str(r.get("produk", "")).strip(), _angka(r.get("harga"))
        if p and h:
            harga[p] = h
    j = d.get("jenis")
    return {"jenis": j if j in JENIS else None, "berlaku": str(d.get("berlaku") or "")[:10] or None, "harga": harga, "catatan": []}


def baca_surat(data, nama, klien=None):
    """Baca satu surat: pypdf dulu (akurat untuk PDF teks); bila tak ada teks/harga, pakai Claude jika klien ada.
    Kembalikan (hasil, metode, galat). Hasil selalu perlu dicek manusia."""
    hasil, metode = None, ""
    if str(nama).lower().endswith(".pdf"):
        teks = teks_pdf(data)
        if teks.strip():
            hasil, metode = parse_surat(teks), "teks PDF"
            if not hasil["harga"] or not hasil["jenis"] or not hasil["berlaku"]:
                hasil = None
    if hasil is None:
        if klien is None:
            return None, "", "PDF ini berupa gambar (hasil scan) atau formatnya tak dikenali, dan kunci Claude (anthropic_api_key) belum diisi. Isi manual."
        try:
            hasil, metode = baca_surat_ai(klien, data, nama), "dibaca Claude"
        except Exception as e:
            return None, "", f"Gagal dibaca: {e}"
    if not (hasil["jenis"] and hasil["berlaku"] and hasil["harga"]):
        return None, metode, "Jenis surat, tanggal berlaku, atau harga tidak terbaca. Isi manual."
    return hasil, metode, ""


def gabung(lama, baru):
    """Gabungkan baris baru ke yang lama; kunci (berlaku, jenis, produk) yang sama ditimpa. Kembalikan (hasil, n_baru, n_ubah)."""
    peta = {(r["berlaku"], r["jenis"], r["produk"]): r for r in lama}
    n_baru = n_ubah = 0
    for r in baru:
        k = (r["berlaku"], r["jenis"], r["produk"])
        if k in peta:
            if peta[k]["harga"] != r["harga"]:
                n_ubah += 1
        else:
            n_baru += 1
        peta[k] = r
    return sorted(peta.values(), key=lambda x: (x["berlaku"], x["jenis"], x["produk"])), n_baru, n_ubah
