"""Membaca dokumen TANPA AI berbayar: teks bawaan PDF bila ada, atau OCR Tesseract untuk foto/scan, lalu isian
(jenis, customer, nomor, tanggal, nilai, referensi, keterangan) dicari dengan aturan pola.
Gratis, tanpa batas pemakaian, dan isi dokumen tidak keluar dari server aplikasi.
Hasilnya hanya usulan: pengguna selalu memeriksa dan bisa mengedit sebelum menyimpan.
Tanpa Streamlit di sini, agar mudah diuji."""
import io
import re

from baca_dokumen import _BULAN, cocokkan_customer, ke_iso, normalisasi_hasil, parse_rupiah
from crm_data import kunci_nama
from dokumen import JENIS

_TOKEN = r"([A-Za-z0-9][A-Za-z0-9/.\-_]*)"
_PT = re.compile(r"\b(?:PT|CV|UD|PD|KOPERASI|YAYASAN|FIRMA)\b\.?", re.I)
_ANGKA = re.compile(r"(?<![\w.,\-])(?:Rp\.?\s*)?(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d{4,})(?![\w\-])", re.I)
_NSFP = re.compile(r"\b(\d{3}[-.]\d{3}[-.]\d{2}[-.]\d{8})\b")
_TGL = re.compile(r"\b(\d{1,2}\s+(?:" + "|".join(sorted(_BULAN, key=len, reverse=True)) +
                  r")\.?\s+\d{4}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}|\d{4}-\d{2}-\d{2})\b", re.I)

# kata kunci penentu jenis dokumen (bobot)
_CIRI_JENIS = {
    "Faktur Pajak": [(r"faktur\s+pajak", 3), (r"kode\s+dan\s+nomor\s+seri", 3), (r"pengusaha\s+kena\s+pajak", 2),
                     (r"dasar\s+pengenaan\s+pajak", 2), (r"pembeli\s+barang\s+kena\s+pajak", 2)],
    "Surat Jalan": [(r"surat\s+jalan", 4), (r"delivery\s+order", 3), (r"tanda\s+terima\s+barang", 2),
                    (r"no\.?\s*(?:kendaraan|polisi)|nopol", 2), (r"nama\s+(?:supir|sopir|driver)", 2)],
    "Kwitansi": [(r"kwitansi|kuitansi", 4), (r"telah\s+terima\s+dari|sudah\s+terima\s+dari", 3), (r"terbilang", 2),
                 (r"untuk\s+pembayaran", 2)],
    "PO": [(r"purchase\s+order", 4), (r"surat\s+pesanan", 4), (r"\bp\.?o\.?\s*(?:no|number|nomor)", 3),
           (r"order\s+pembelian|pesanan\s+pembelian", 3)],
    "Penawaran": [(r"surat\s+penawaran|penawaran\s+harga", 4), (r"quotation", 3), (r"\bpenawaran\b", 2),
                  (r"masa\s+berlaku\s+penawaran|penawaran\s+berlaku", 2)],
}


def deteksi_jenis(teks):
    """Jenis dokumen dari kata kunci; '' bila tidak ada petunjuk yang jelas."""
    low = teks.lower()
    skor = {j: sum(b for p, b in ciri if re.search(p, low)) for j, ciri in _CIRI_JENIS.items()}
    terbaik = max(skor, key=skor.get)
    urut = sorted(skor.values(), reverse=True)
    if urut[0] < 3 or (len(urut) > 1 and urut[0] == urut[1]):
        return ""
    return terbaik


# ---------- membaca teks / OCR ----------
def _bahasa_ocr():
    import pytesseract
    ada = set(pytesseract.get_languages(config=""))
    pilih = [b for b in ("ind", "eng") if b in ada]
    return "+".join(pilih) or "eng"


def ocr_gambar(img):
    """OCR satu gambar PIL: diputar sesuai EXIF, jadi abu-abu, diperbesar bila kecil, dikontraskan."""
    import pytesseract
    from PIL import ImageOps
    img = ImageOps.exif_transpose(img).convert("L")
    if img.width < 1600:
        k = 1600 / img.width
        img = img.resize((1600, int(img.height * k)))
    img.thumbnail((3000, 3000))
    img = ImageOps.autocontrast(img)
    try:
        return pytesseract.image_to_string(img, lang=_bahasa_ocr(), config="--psm 4", timeout=60)
    except pytesseract.TesseractNotFoundError:
        raise ValueError("OCR (Tesseract) belum terpasang di server. Tambahkan file packages.txt berisi "
                         "'tesseract-ocr' dan 'tesseract-ocr-ind', lalu Reboot aplikasi.")
    except RuntimeError:
        raise ValueError("OCR terlalu lama memproses dokumen ini.")


def ambil_teks(data, nama):
    """(teks, metode). PDF yang punya lapisan teks dibaca langsung; PDF hasil scan dan foto di-OCR."""
    from PIL import Image
    ext = str(nama).rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(data))
        if r.is_encrypted:
            r.decrypt("")
        teks = "\n".join((p.extract_text() or "") for p in r.pages)
        if len(re.sub(r"\s", "", teks)) >= 40 * len(r.pages) or len(re.sub(r"\s", "", teks)) >= 200:
            return teks, "teks PDF"
        import pypdfium2 as pdfium  # PDF hasil scan: render tiap halaman lalu OCR
        pdf = pdfium.PdfDocument(data)
        hasil = [ocr_gambar(pdf[i].render(scale=2.5).to_pil()) for i in range(len(pdf))]
        return "\n".join(hasil), "OCR"
    return ocr_gambar(Image.open(io.BytesIO(data))), "OCR"


# ---------- aturan pengisian ----------
def _rapi(x):
    return " ".join(str(x).split())


def _baris(teks):
    return [_rapi(b) for b in teks.splitlines() if _rapi(b)]


def _bersih_nama(x):
    x = _rapi(re.sub(r"^(?:yth\.?|kepada|bapak/ibu|bapak|ibu|up\.?|attn\.?)[\s:.\-]+", "", _rapi(x), flags=re.I))
    x = re.split(r"\s{2,}|\s+(?:up|attn|u/p|alamat|telp|tel|npwp|hp)\b\.?[\s:]", x, flags=re.I)[0]
    x = x.strip(" :;,-.")
    return x if 3 <= len(x) <= 80 and sum(c.isdigit() for c in x) <= len(x) // 3 else ""


def _kandidat_nama(baris, label, cari_pt=False, maks_lanjut=4):
    """Nama di baris berlabel (setelah titik dua) atau baris-baris sesudahnya."""
    pola = re.compile(label, re.I)
    for i, b in enumerate(baris):
        m = pola.search(b)
        if not m:
            continue
        sisa = _bersih_nama(b[m.end():])
        if sisa and (not cari_pt or _PT.search(sisa) or len(sisa) > 5):
            return sisa
        for lanjut in baris[i + 1:i + 1 + maks_lanjut]:
            c = _bersih_nama(lanjut)
            if c and (_PT.search(c) if cari_pt else True):
                return c
    return ""


def cari_customer_teks(baris, jenis):
    if jenis == "Penawaran":
        return _kandidat_nama(baris, r"^(?:kepada\s*yth\.?|kepada|yth\.?|to)\b", cari_pt=True)
    if jenis == "Surat Jalan":
        return _kandidat_nama(baris, r"\b(?:nama\s+customer|nama\s+pelanggan|dikirim\s+kepada|penerima|kepada|"
                                     r"customer|pelanggan|consignee|ship\s+to)\b\s*[:.\-]?")
    if jenis == "Kwitansi":
        return _kandidat_nama(baris, r"\b(?:telah|sudah)?\s*(?:diterima|terima)\s+dari\b\s*[:.\-]?")
    if jenis == "Faktur Pajak":
        for i, b in enumerate(baris):
            if re.search(r"pembeli", b, re.I):
                for lanjut in baris[i:i + 6]:
                    m = re.search(r"\bnama\s*:\s*(.+)", lanjut, re.I)
                    if m and _bersih_nama(m.group(1)):
                        return _bersih_nama(m.group(1))
        return ""
    if jenis == "PO":
        c = _kandidat_nama(baris, r"\b(?:pemesan|buyer|bill\s+to|dipesan\s+oleh|ordered\s+by)\b\s*[:.\-]?")
        if c:
            return c
        for b in baris[:15]:  # kop surat: perusahaan penerbit PO
            if re.match(r"^\W*(?:PT|CV|UD|PD)\b", b, re.I) and _bersih_nama(b):
                return _bersih_nama(b)
    return ""


def cari_di_daftar(teks, daftar):
    """Customer di CRM yang namanya tertulis di dokumen (paling panjang dulu). '' bila tidak ada."""
    norm = " " + kunci_nama(teks) + " "
    ada = [(len(kunci_nama(n)), -norm.find(" " + kunci_nama(n) + " "), n) for n in daftar
           if len(kunci_nama(n)) >= 6 and (" " + kunci_nama(n) + " ") in norm]
    return max(ada)[2] if ada else ""


_POLA_NO = {
    "PO": r"(?:no(?:mor)?\.?\s*(?:po|p\.o\.?|purchase\s*order|pesanan)|\bpo\s*(?:no|number|nomor)\.?|"
          r"purchase\s*order\s*(?:no|number|nomor)?\.?)",
    "Surat Jalan": r"(?:no(?:mor)?\.?\s*(?:surat\s*jalan|sj|do|delivery\s*order)|surat\s*jalan\s*(?:no|nomor)\.?|\bsj\s*no\.?)",
    "Kwitansi": r"(?:no(?:mor)?\.?\s*(?:kwitansi|kuitansi|bukti)|(?:kwitansi|kuitansi)\s*(?:no|nomor)\.?)",
    "Penawaran": r"(?:no(?:mor)?\.?\s*(?:penawaran|surat|quotation)|quotation\s*(?:no|number)\.?)",
}


def _token_valid(t):
    t = t.strip(".,:;)(#-_")
    return t if len(t) >= 3 and any(c.isdigit() for c in t) else ""


# kata penghubung yang boleh ada di antara label dan nomornya ("Ref. Penawaran No. 045/...")
_PISAH = r"[\s.:;,|=#\-]"  # titik dua sering terbaca OCR sebagai ; , | atau =
_ISI = r"(?:" + _PISAH + r"*(?:no|nomor|number|penawaran|quotation|invoice|faktur|po|sj)(?![\w\-/])\.?)*" + _PISAH + "*"


def _token_setelah(teks, pola):
    """Semua nomor valid yang mengikuti label (pola); label yang saling tumpang tindih tetap dicoba satu per satu."""
    p, t, pos = re.compile(pola, re.I), re.compile(_ISI + _TOKEN, re.I), 0
    while True:
        m = p.search(teks, pos)
        if not m:
            return
        mt = t.match(teks, m.end())
        v = _token_valid(mt.group(1)) if mt else ""
        if v:
            yield v
        pos = m.start() + 1


def _cari_token(teks, pola):
    return next(_token_setelah(teks, pola), "")


def cari_no_dokumen(teks, jenis):
    if jenis == "Faktur Pajak":
        m = _NSFP.search(teks)
        if m:
            return m.group(1)
        m = re.search(r"\b(\d{16})\b", teks)
        return m.group(1) if m else ""
    if jenis in _POLA_NO:
        t = _cari_token(teks, _POLA_NO[jenis])
        if t:
            return t
    if jenis == "PO":  # label tak terbaca, tetapi bentuk nomornya khas: PO/...  atau PO-...
        m = re.search(r"\bP\.?O\.?[/\-][A-Z0-9][A-Z0-9/.\-_]*\d", teks)
        if m:
            return m.group(0)
    atas = "\n".join(teks.splitlines()[:30])
    return _cari_token(atas, r"\b(?:no|nomor)\b\.?")


def cari_tanggal(teks):
    """Tanggal terbit: utamakan yang berlabel 'tanggal/tgl' atau diawali nama kota; abaikan jatuh tempo/berlaku."""
    terbaik, skor_terbaik = "", -99
    for m in _TGL.finditer(teks):
        iso = ke_iso(m.group(1))
        if not iso or not (2000 <= int(iso[:4]) <= 2100):
            continue
        awal_baris = teks.rfind("\n", 0, m.start()) + 1
        akhir_baris = teks.find("\n", m.end())
        baris = teks[awal_baris: akhir_baris if akhir_baris >= 0 else len(teks)].lower()
        sebelum = teks[awal_baris:m.start()]
        skor = 0
        if re.search(r"tanggal|tgl|date", baris):
            skor += 3
        if re.search(r"[A-Za-z]{3,},\s*$", sebelum):
            skor += 2
        if re.search(r"jatuh\s*tempo|berlaku|valid|due|expired|masa\s", baris):
            skor -= 3
        if skor > skor_terbaik:
            terbaik, skor_terbaik = iso, skor
    return terbaik


def _angka_di(teks_baris):
    return [parse_rupiah(x) for x in _ANGKA.findall(teks_baris) if not re.fullmatch(r"(?:19|20|21)\d{2}", x)]


def _angka_baris(baris, i):
    ada = [a for a in _angka_di(baris[i]) if a]
    if not ada and i + 1 < len(baris):
        ada = [a for a in _angka_di(baris[i + 1]) if a]
    return ada


def cari_nilai(teks, jenis):
    """(nilai, ringkasan_pajak). Surat Jalan umumnya tanpa harga."""
    if jenis == "Surat Jalan":
        return None, ""
    baris = _baris(teks)
    if jenis == "Faktur Pajak":
        dpp = ppn = harga = None
        for i, b in enumerate(baris):
            low = b.lower()
            if re.search(r"dasar\s+pengenaan\s+pajak|\bdpp\b", low) and dpp is None:
                a = _angka_baris(baris, i)
                dpp = a[-1] if a else None
            elif re.search(r"jumlah\s+ppn|pajak\s+pertambahan\s+nilai", low) and ppn is None and "ppnbm" not in low:
                a = _angka_baris(baris, i)
                ppn = a[-1] if a else None
            elif re.search(r"harga\s+jual\s*/?\s*penggantian", low) and harga is None:
                a = _angka_baris(baris, i)
                harga = a[-1] if a else None
        total = (dpp + ppn) if dpp and ppn else (harga or dpp)
        ringkas = ", ".join(x for x in (f"DPP {dpp:,}".replace(",", ".") if dpp else "",
                                        f"PPN {ppn:,}".replace(",", ".") if ppn else "") if x)
        return total, ringkas
    p0 = r"grand\s*total|total\s*(?:bayar|tagihan|akhir|keseluruhan|pembayaran|invoice)|jumlah\s*(?:bayar|tagihan|total)|amount\s*due|net\s*total"
    p1 = r"\btotal\b|\bjumlah\b|uang\s*sejumlah|sebesar|senilai"
    kecuali = r"sub\s*-?\s*total|ppn|pajak|diskon|discount|\bdpp\b|pph|ongkir|ongkos|uang\s*muka|\bdp\b|terbilang"
    c0, c1 = [], []
    for i, b in enumerate(baris):
        low = b.lower()
        if re.search(p0, low):
            c0 += _angka_baris(baris, i)
        elif re.search(p1, low) and not re.search(kecuali, low):
            c1 += _angka_baris(baris, i)
    if c0:
        return c0[-1], ""
    if c1:
        return max(c1), ""
    if jenis == "Kwitansi":  # kwitansi sering hanya memuat "Rp. 12.500.000,-"
        c2 = [a for b in baris for m in re.finditer(r"\bRp\.?\s*" + _ANGKA.pattern, b, re.I)
              for a in [parse_rupiah(m.group(1))] if a]
        if c2:
            return max(c2), ""
    return None, ""


def cari_referensi(teks, jenis, no_dokumen):
    pola = {
        "PO": r"(?:ref(?:erensi)?\.?|penawaran\s*(?:no|nomor)\.?|no(?:mor)?\.?\s*penawaran|quotation\s*no\.?)",
        "Surat Jalan": r"(?:no(?:mor)?\.?\s*po|\bpo\s*(?:no|nomor|number)\.?|purchase\s*order)",
        "Kwitansi": r"(?:faktur|invoice|inv)\s*(?:no|nomor)?\.?",
        "Penawaran": r"(?:\bref(?:erensi)?\.?|\brfq\b|permintaan\s*(?:no|nomor)?\.?)",
        "Faktur Pajak": r"(?:invoice|inv|\bpo\b|\bref\b)\.?\s*(?:no|nomor)?\.?",
    }.get(jenis)
    if not pola:
        return ""
    for t in _token_setelah(teks, pola):
        if t.lower() != str(no_dokumen).lower():
            return t
    return ""


def cari_keterangan(teks, jenis, ringkas_pajak=""):
    baris = _baris(teks)
    if jenis == "Faktur Pajak":
        bagian = [ringkas_pajak] if ringkas_pajak else []
        m = re.search(r"npwp\s*:?\s*([\d.\-]{15,25})", teks[teks.lower().find("pembeli"):] if "pembeli" in teks.lower() else "", re.I)
        if m:
            bagian.append(f"NPWP pembeli {m.group(1)}")
        return "; ".join(bagian)
    if jenis == "Kwitansi":
        for b in baris:
            m = re.search(r"\b(?:untuk\s+pembayaran|guna\s+membayar)\b\s*[:.\-]?\s*(.+)", b, re.I)
            if m and len(m.group(1)) >= 3:
                return m.group(1)[:150]
        return ""
    hasil = []
    for b in baris:
        m = re.match(r"^\W*(nama\s+proyek|proyek|project|perihal|lokasi(?:\s+proyek)?|tujuan|hal)\s*[:\-]\s*(.{3,})$", b, re.I)
        if m and len(hasil) < 2:
            hasil.append(m.group(2).strip())
    return " · ".join(hasil)[:150]


def dari_teks(teks, jenis=None, daftar_customer=()):
    """Isian dari teks dokumen. jenis=None -> dideteksi. Hasil berbentuk sama dengan baca_dokumen.baca()."""
    jenis_final = jenis if jenis in JENIS else deteksi_jenis(teks)
    baris = _baris(teks)
    no = cari_no_dokumen(teks, jenis_final) if jenis_final else cari_no_dokumen(teks, "")
    nilai, ringkas = cari_nilai(teks, jenis_final)
    nama = cari_customer_teks(baris, jenis_final) if jenis_final else ""
    if daftar_customer and (not nama or cocokkan_customer(nama, daftar_customer)[1] < 0.8):
        ditemukan = cari_di_daftar(teks, daftar_customer)
        nama = ditemukan or nama
    hasil = normalisasi_hasil({
        "jenis": jenis_final, "nama_customer": nama, "no_dokumen": no, "tanggal_dokumen": cari_tanggal(teks),
        "nilai": nilai, "no_referensi": cari_referensi(teks, jenis_final, no),
        "keterangan": cari_keterangan(teks, jenis_final, ringkas)})
    return hasil


def baca(data, nama, jenis=None, daftar_customer=()):
    """Baca berkas (PDF/gambar) tanpa AI. Selain isian, hasil memuat '_teks' (teks mentah) dan '_metode'."""
    teks, metode = ambil_teks(data, nama)
    if len(re.sub(r"\s", "", teks)) < 10:
        raise ValueError("Tidak ada teks yang terbaca dari dokumen. Coba foto yang lebih tajam dan lurus.")
    hasil = dari_teks(teks, jenis, daftar_customer)
    hasil["_teks"] = teks[:6000]
    hasil["_metode"] = metode
    return hasil
