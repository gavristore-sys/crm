"""Membaca dokumen TANPA AI berbayar: teks bawaan PDF bila ada, atau OCR Tesseract untuk foto/scan, lalu isian
(jenis, customer, nomor, tanggal, nilai, referensi, keterangan) dicari dengan aturan pola.
Gratis, tanpa batas pemakaian, dan isi dokumen tidak keluar dari server aplikasi.
Hasilnya hanya usulan: pengguna selalu memeriksa dan bisa mengedit sebelum menyimpan.
Tanpa Streamlit di sini, agar mudah diuji."""
import io
import re

from baca_dokumen import _BULAN, _satuan, cocokkan_customer, ke_iso, norm_cara_bayar, normalisasi_hasil
from baca_dokumen import parse_kuantitas, parse_rupiah
from crm_data import kunci_nama
from dokumen import JENIS

_TOKEN = r"([A-Za-z0-9][A-Za-z0-9/.\-_]*)"
_PT = re.compile(r"\b(?:PT|CV|UD|PD|KOPERASI|YAYASAN|FIRMA)\b\.?", re.I)
_ANGKA = re.compile(r"(?<![\w.,\-])(?:Rp\.?\s*)?(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d{4,})(?![\w\-])", re.I)
_NSFP = re.compile(r"\b(\d{3}[-.]\d{3}[-.]\d{2}[-.]\d{8})\b")
_BLN = "|".join(sorted(_BULAN, key=len, reverse=True))
_TGL = re.compile(r"\b(\d{1,2}\s+(?:" + _BLN + r")\.?\s+\d{4}|(?:" + _BLN + r")\.?\s+\d{1,2},?\s+\d{4}"
                  r"|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}|\d{4}-\d{2}-\d{2})\b", re.I)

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
    "Bukti Pembayaran": [(r"bukti\s+(?:transaksi|transfer|pembayaran|setor)", 3),
                         (r"transaksi\s+sukses|transaction\s+status|successfully\s+completed|your\s+task", 3),
                         (r"rekening\s+sumber|destination\s+account|source\s+of\s+funds", 3),
                         (r"formulir\s+kiriman\s+uang|remittance\s+application", 4),
                         (r"bi-?fast|\brtgs\b|kliring|in-?house\s+transfer", 2),
                         (r"nominal\s+transfer|total\s+debit\s+amount|biaya\s+admin", 2)],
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
    # cadangan: label 'No.' umum di bagian atas dokumen, tetapi bukan baris yang merujuk dokumen lain
    lewati = r"\bref(?:erensi)?\b|\brfq\b|invoice|faktur" + ("" if jenis == "Penawaran" else r"|penawaran|quotation")
    atas = "\n".join(b for b in teks.splitlines()[:30] if not re.search(lewati, b, re.I))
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
        if re.search(r"tanggal|tgl|date|created|dibuat|instruction", baris):
            skor += 3
        if re.search(r"printed|dicetak|cetak", baris):
            skor -= 4
        if re.search(r"[A-Za-z]{3,},\s*$", sebelum):
            skor += 2
        if re.search(r"jatuh\s*tempo|berlaku|valid|due|expired|masa\s", baris):
            skor -= 3
        if skor > skor_terbaik:
            terbaik, skor_terbaik = iso, skor
    return terbaik


def _angka_di(teks_baris):
    return [parse_rupiah(x) for x in _ANGKA.findall(teks_baris) if not re.fullmatch(r"(?:19|20|21)\d{2}", x)]


def _angka_baris(baris, i, lihat=3):
    """Angka pada baris i; bila tidak ada, angka pada baris berikutnya (sampai `lihat` baris, berhenti di baris yang
    sudah berupa label lain). Tabel di PDF sering memecah label dan angkanya ke baris yang berbeda."""
    ada = [a for a in _angka_di(baris[i]) if a]
    j = i + 1
    while not ada and j < len(baris) and j <= i + lihat:
        sisa = re.sub(r"\b(?:Rp|IDR)\b\.?|[,.\-:]", " ", baris[j], flags=re.I)
        if re.search(r"[A-Za-z]{3,}", sisa):
            break
        ada = [a for a in _angka_di(baris[j]) if a]
        j += 1
    return ada


def _baris_logis(teks):
    """Baris-baris teks dengan pecahan sel tabel (angka panjang, 'Rp', satuan) digabung ke baris sebelumnya, sehingga
    'Total' / '36.000' / 'KG' yang terpecah menjadi tiga baris kembali menjadi 'Total 36.000 KG'."""
    frag = re.compile(r"^(?:(?:Rp|IDR)\.?\s*)?[\d.,]{4,}(?:\s*,-)?$|^(?:Rp|IDR)\.?$|^" + _SATUAN_QTY + r"\.?$", re.I)
    hasil = []
    for b in _baris(teks):
        if hasil and frag.match(b):
            hasil[-1] += " " + b
        else:
            hasil.append(b)
    return hasil


def _jumlah_baris_barang(baris):
    """Jumlahkan total baris barang yang terbukti konsisten (kuantitas x harga satuan = jumlah). Dipakai bila dokumen
    tidak memuat baris 'Total'. Belum termasuk PPN. Tidak ada -> None."""
    total = 0
    for b in baris:
        m = _QTY.search(b)
        q = parse_kuantitas(m.group(1)) if m else None
        if not q:
            continue
        angka = [a for a in _angka_di(b[m.end():]) if a]
        for x, y in zip(angka, angka[1:]):
            if abs(q * x - y) <= max(1, 0.01 * y):
                total += y
                break
    return total or None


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
    baris = _baris_logis(teks)
    p0 = (r"grand\s*total|total\s*(?:bayar|tagihan|akhir|keseluruhan|pembayaran|invoice|harga|nilai|po|pembelian|order|pesanan)|"
          r"jumlah\s*(?:bayar|tagihan|total|harga|nilai)|nilai\s*(?:po|total|pesanan)|amount\s*due|net\s*total|nett?o\s*total")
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
    if jenis in ("PO", "Penawaran"):  # tanpa baris 'Total': jumlahkan baris barang yang terbukti konsisten
        jumlah = _jumlah_baris_barang(baris)
        if jumlah:
            sudah = re.search(r"(?:sudah|incl\w*|include)\s+(?:termasuk\s+)?ppn", teks, re.I)
            return jumlah, ("dihitung dari jumlah baris barang (harga sudah termasuk PPN)" if sudah
                            else "dihitung dari jumlah baris barang (belum termasuk PPN bila ada)")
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
    if not hasil and jenis == "PO":   # 'Dikirim ke AMP ...' pada badan PO (huruf pertama sering salah terbaca OCR)
        for b in baris:
            m = re.search(r"\b[dco]ikirim\s*ke\s*[:\-]?\s*(.+?)\s*(?:\||$)", b, re.I)
            if m and len(m.group(1)) >= 3:
                tujuan = re.sub(r"([A-Z]{2,})([A-Z][a-z])", r"\1 \2", m.group(1).strip())
                hasil.append("Dikirim ke " + tujuan)
                break
    return " · ".join(hasil)[:150]


# ---------- PO: kuantitas / tonase dan cara pembayaran ----------
_SATUAN_QTY = r"(?:ton|tons|kg|kgs|kilogram|m3|m³|liter|ltr|lt|batang|btg|sak|zak|unit|pcs|drum|karung|roll|lembar)"
_QTY = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)\s*[\]\[|!]*\s*(" + _SATUAN_QTY + r")\b", re.I)
_BARIS_TOTAL_QTY = re.compile(r"total\s*(?:qty|kuantitas|kuantiti|quantity|tonase|volume|berat)|jumlah\s*(?:qty|total)|"
                              r"tonase|tonnage|total\s*berat", re.I)


def cari_kuantitas(teks):
    """(kuantitas, satuan) total barang yang dipesan. Utamakan baris 'Total Qty / Tonase'; bila tidak ada, jumlahkan
    kuantitas tiap baris barang yang satuannya paling sering muncul. Tidak ada -> (None, '')."""
    total, per_baris = [], []
    for b in _baris_logis(teks):
        ada = [(parse_kuantitas(m.group(1)), _satuan(m.group(2))) for m in _QTY.finditer(b)]
        ada = [(q, u) for q, u in ada if q]
        if not ada:
            continue
        (total if _BARIS_TOTAL_QTY.search(b) else per_baris).append(ada[-1] if _BARIS_TOTAL_QTY.search(b) else ada[0])
    if total:
        return total[-1]
    if per_baris:
        utama = max({u for _, u in per_baris}, key=lambda u: sum(1 for _, x in per_baris if x == u))
        return sum(q for q, u in per_baris if u == utama), utama
    return None, ""


_PEN = {"40", "60", "80", "85", "120", "150", "200"}


def cari_harga_per_kg(teks):
    """(harga per kg, catatan). Dari penulisan langsung 'Rp 17.500 / kg' (per ton dibagi 1000), atau dari baris barang
    yang konsisten (kuantitas x harga = jumlah). Tidak ada -> (None, '')."""
    baris = _baris_logis(teks)
    for b in baris:  # penulisan langsung pada baris yang menyebut harga
        if not re.search(r"harga|price|rp", b, re.I):
            continue
        m = re.search(r"(?:Rp\.?\s*)?(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d+)?|\d+)\s*(?:/|per)\s*(kg|ton)\b", b, re.I)
        h = parse_kuantitas(m.group(1)) if m else None
        if h:
            return (h / 1000 if m.group(2).lower() == "ton" else h), ""
    harga = []
    for b in baris:  # baris barang: kuantitas x harga satuan = jumlah
        m = _QTY.search(b)
        q, unit = (parse_kuantitas(m.group(1)), _satuan(m.group(2))) if m else (None, "")
        if not q or unit not in ("kg", "ton"):
            continue
        angka = [a for a in _angka_di(b[m.end():]) if a]
        for x, y in zip(angka, angka[1:]):
            if abs(q * x - y) <= max(1, 0.01 * y):  # harga per satuan kuantitas
                harga.append(float(x) if unit == "kg" else x / 1000)
                break
            if unit == "ton" and abs(q * 1000 * x - y) <= max(1, 0.01 * y):  # kuantitas ton, harga per kg
                harga.append(float(x))
                break
    if not harga:
        return None, ""
    utama = max(set(harga), key=harga.count)
    return utama, ("" if len(set(harga)) == 1 else "Harga per kg berbeda antar baris barang; dipakai yang paling sering.")


def cari_jenis_aspal(teks):
    """Jenis aspal dari baris yang menyebut aspal: bentuk (curah, drum, emulsi, ...) dan grade penetrasi (Pen 60/70).
    Contoh: 'Aspal curah Pen 60/70'. Tidak ada -> ''."""
    for b in _baris(teks):
        if not re.search(r"\b(?:aspal|asphalt|bitumen)\b", b, re.I):
            continue
        bentuk = re.search(r"\b(curah|drum|emulsi|cutback|modifikasi|pmb|polimer|buton|retona)\b", b, re.I)
        grade = next((m for m in re.finditer(r"\b(\d{2,3})\s*/\s*(\d{2,3})\b", b) if m.group(1) in _PEN), None)
        pg = re.search(r"\bPG\s*-?\s*(\d{2,3})\b", b, re.I)
        bagian = (["Aspal"] + ([bentuk.group(1).lower()] if bentuk else [])
                  + ([f"Pen {grade.group(1)}/{grade.group(2)}"] if grade else ([f"PG {pg.group(1)}"] if pg else [])))
        if len(bagian) > 1:
            return " ".join(bagian)
    return ""


def cari_cara_bayar(teks):
    """'CBD' / 'Tunai' / 'Kredit' dari baris yang membahas pembayaran; CBD diutamakan, lalu Tunai, lalu Kredit."""
    ketemu = {norm_cara_bayar(b) for b in _baris(teks)
              if re.search(r"pembayaran|payment|bayar|terms|termin|\btop\b|\btempo\b|\bcbd\b|cash", b, re.I)}
    for c in ("CBD", "Tunai", "Kredit"):
        if c in ketemu:
            return c
    return ""


# ---------- Bukti Pembayaran (struk bank, resi, tangkapan layar transfer) ----------
def _nilai_label(baris, pola):
    """Teks setelah label pada baris yang sama; '-' dianggap kosong."""
    p = re.compile(pola, re.I)
    for b in baris:
        m = p.search(b)
        if m:
            v = _rapi(b[m.end():]).strip(" :;-")
            if v:
                return v
    return ""


def _angka_label(baris, pola, kecuali=None):
    for b in baris:
        low = b.lower()
        if re.search(pola, low) and not (kecuali and re.search(kecuali, low)):
            a = [x for x in _angka_di(b) if x]
            if a:
                return a[-1]
    return None


def _nominal_dan_biaya(baris):
    """Nominal yang dikirim (tanpa biaya) dan biaya admin. Bila 'Total' dan biaya terbaca, nominal dicocokkan:
    nominal = total - biaya (menolong saat angka nominal terpotong OCR)."""
    nominal = _angka_label(baris, r"nominal\s*transfer|jumlah\s*(?:dana|transfer|yang\s*dikirim)|amount\s*transfer", r"total")
    if nominal is None:
        nominal = _angka_label(baris, r"^\W*amount\b", r"total|debit|charge|biaya|fee")
    biaya = _angka_label(baris, r"biaya\s*admin|admin\s*fee|biaya\s*transfer|jumlah\s*biaya|amount\s*charge|\bbiaya\b",
                         r"total|komisi")
    total = _angka_label(baris, r"total\s*nominal|total\s*yang\s*dibayar|total\s*amount\b", r"debit")
    if nominal is None:
        sendiri = [a for b in baris if re.fullmatch(r"(?:IDR|Rp\.?)\s*[\d.,]+", b, re.I) for a in _angka_di(b) if a]
        if sendiri:
            nominal = max(sendiri)
    if total and biaya and (nominal is None or nominal + biaya != total):
        nominal = total - biaya
    if nominal is None:
        nominal = _angka_label(baris, r"total\s*debit\s*amount|total\s*nominal")
    return nominal, biaya


def _bank_tujuan(baris, teks):
    for b in baris:
        m = re.search(r"(?:bank\s*tujuan|beneficiary\s*bank(?:\s*information)?|bank\s*penerima)\s*[:\-]?\s*(.*)", b, re.I)
        if m:
            nm = re.search(r"(?:PT\.?\s*)?BANK\s+[A-Za-z]+(?:\s*\([A-Za-z ]+\))?(?:\s+TBK)?", m.group(1), re.I)
            if nm:
                return _rapi(nm.group(0))
    m = re.search(r"\b(Bank\s+[A-Za-z]+)\s*[•*·]\s*\d{8,}", teks)
    return m.group(1) if m else ""


def _no_rek_tujuan(baris, teks):
    for b in baris:
        m = re.search(r"(?:rekening\s*tujuan|destination\s*account|no\.?\s*rek\w*\.?\s*(?:tujuan|penerima))\s*[:\-]?\s*"
                      r"(\d[\d\s\-]{6,24}\d)", b, re.I)
        if m:
            return re.sub(r"\D", "", m.group(1))
    m = re.search(r"\bBank\s+[A-Za-z]+\s*[•*·]\s*(\d{8,})", teks)
    return m.group(1) if m else ""


def _jenis_transaksi(baris, teks):
    v = _nilai_label(baris, r"^\W*jenis\s*transaksi\s*[:\-]?")
    if not v:
        v = next((b for b in baris if re.search(r"^\W*single\s+transfer|in-?house\s+transfer|\btransfer\s+to\b", b, re.I)), "")
    if not v:
        m = re.search(r"(Transfer\s+BI-?Fast|BI-?Fast|\bRTGS\b|\bSKN\b|\bKliring\b)", teks, re.I)
        v = m.group(1) if m else ""
    if re.search(r"bi-?fas", v, re.I):
        v = "Transfer BI-Fast"  # OCR sering memotong huruf terakhir / salah huruf besar
    return _rapi(v)


def _bukti(teks, baris):
    nominal, biaya = _nominal_dan_biaya(baris)
    sumber = _rapi(re.sub(r"\bIDR\b", " ", _nilai_label(baris, r"(?:rekening\s*sumber|source\s*of\s*funds?|source\s*account)\s*[:\-]?")))
    nama = _rapi(re.sub(r"^[\d\s\-]+", "", sumber))
    jenis_trx = _jenis_transaksi(baris, teks)
    m = re.search(r"\bTUNAI\s+([A-Z][A-Z .&]+?)\s+IDR", teks)  # baris validasi cetak formulir kiriman uang bank
    if m and not nama:
        nama = _rapi(m.group(1))
    k = re.search(r"YADIB[- ]?(RTGS|KLIRING)", teks, re.I)
    if k and not jenis_trx:
        jenis_trx = f"Setoran tunai - {k.group(1).upper()}"
    id_trx = _nilai_label(baris, r"(?:id\s*transak\w*|transaction\s*id|document\s*number)\s*[:\-]?")
    m = re.match(r"[A-Za-z0-9]{8,}", id_trx)
    id_trx = m.group(0) if m else ""
    if not id_trx:
        m = re.search(r"details/(\d{8,})", teks)
        id_trx = m.group(1) if m else ""
    berita = _nilai_label(baris, r"^\W*(?:remark|catatan|berita|message)\b\s*[:\-]?")
    return {"nama_customer": nama, "no_dokumen": id_trx, "tanggal_dokumen": cari_tanggal(teks), "nilai": nominal,
            "no_referensi": "", "keterangan": berita if len(berita) >= 3 else "", "bank_tujuan": _bank_tujuan(baris, teks),
            "no_rekening_tujuan": _no_rek_tujuan(baris, teks), "biaya_admin": biaya, "rekening_sumber": sumber,
            "jenis_transaksi": jenis_trx}


def dari_teks(teks, jenis=None, daftar_customer=()):
    """Isian dari teks dokumen. jenis=None -> dideteksi. Hasil berbentuk sama dengan baca_dokumen.baca()."""
    jenis_final = jenis if jenis in JENIS else deteksi_jenis(teks)
    baris = _baris(teks)
    if jenis_final == "Bukti Pembayaran":
        dasar = _bukti(teks, baris)
        nama = dasar["nama_customer"]
        if daftar_customer and (not nama or cocokkan_customer(nama, daftar_customer)[1] < 0.8):
            nama = cari_di_daftar(teks, daftar_customer) or nama
        dasar["nama_customer"] = nama
        return normalisasi_hasil({"jenis": jenis_final, **dasar})
    no = cari_no_dokumen(teks, jenis_final) if jenis_final else cari_no_dokumen(teks, "")
    nilai, ringkas = cari_nilai(teks, jenis_final)
    nama = cari_customer_teks(baris, jenis_final) if jenis_final else ""
    if daftar_customer and (not nama or cocokkan_customer(nama, daftar_customer)[1] < 0.8):
        ditemukan = cari_di_daftar(teks, daftar_customer)
        nama = ditemukan or nama
    hasil = normalisasi_hasil({
        "jenis": jenis_final, "nama_customer": nama, "no_dokumen": no, "tanggal_dokumen": cari_tanggal(teks),
        "nilai": nilai, "no_referensi": cari_referensi(teks, jenis_final, no),
        "keterangan": cari_keterangan(teks, jenis_final, ringkas),
        **({"kuantitas": cari_kuantitas(teks)[0], "satuan": cari_kuantitas(teks)[1], "cara_bayar": cari_cara_bayar(teks),
            "jenis_aspal": cari_jenis_aspal(teks), "harga_per_kg": cari_harga_per_kg(teks)[0]}
           if jenis_final == "PO" else {})})
    if ringkas and jenis_final in ("PO", "Penawaran"):
        hasil["_catatan_baca"] = f"Nilai {ringkas}."
    return hasil


def baca(data, nama, jenis=None, daftar_customer=()):
    """Baca berkas (PDF/gambar) tanpa AI. Selain isian, hasil memuat '_teks' (teks mentah) dan '_metode'."""
    teks, metode = ambil_teks(data, nama)
    if len(re.sub(r"\s", "", teks)) < 10:
        raise ValueError("Tidak ada teks yang terbaca dari dokumen. Coba foto yang lebih tajam dan lurus.")
    hasil = dari_teks(teks, jenis, daftar_customer)
    hasil["_catatan"] = hasil.pop("_catatan_baca", "")
    hasil["_teks"] = teks[:6000]
    hasil["_metode"] = metode
    return hasil
