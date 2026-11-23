"""Membaca nota Pertamina (Asphalt curah truk) dari PDF: nomor nota, tanggal, volume. Tanpa Streamlit, mudah diuji."""
import io
import re
from datetime import date

_BULAN = {"JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MEI": 5, "MAY": 5, "JUN": 6, "JUL": 7, "AGU": 8, "AGT": 8, "AUG": 8,
          "SEP": 9, "OKT": 10, "OCT": 10, "NOV": 11, "DES": 12, "DEC": 12}
NAMA_BULAN = "Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split()


def teks_pdf(data):
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data))
    if r.is_encrypted and not r.decrypt(""):
        raise ValueError("PDF dikunci dengan kata sandi.")
    return "\n".join((p.extract_text() or "") for p in r.pages)


def _angka(s):
    s = str(s).strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s):      # 1.250,5 (format Indonesia)
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s):    # 1,250.5
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    return float(s)


def baca_nota(teks):
    """Dari teks nota -> {no_nota, tanggal (date), volume_kg (int), produk, so, po}; kunci yang tidak ketemu bernilai None."""
    t = re.sub(r"[ \t]+", " ", str(teks).upper())
    h = {"no_nota": None, "tanggal": None, "volume_kg": None, "produk": None, "so": None, "po": None}
    m = re.search(r"NO\.?\s*NOTA\s*:?\s*([0-9A-Z]+(?:\s*/\s*[0-9A-Z]+){2,})", t)
    if m:
        h["no_nota"] = re.sub(r"\s*/\s*", "/", m.group(1).strip())
    m = re.search(r"JAKARTA\s*,?\s*(\d{1,2})\s*([A-Z]{3})[A-Z]*\.?\s*(\d{4})", t)
    if m and m.group(2) in _BULAN:
        try:
            h["tanggal"] = date(int(m.group(3)), _BULAN[m.group(2)], int(m.group(1)))
        except ValueError:
            pass
    m = re.search(r"JUMLAH\s*:?\s*([\d.,]+)\s*(MT|KG|TON)", t)
    if m:
        try:
            n = _angka(m.group(1))
            h["volume_kg"] = int(round(n * (1 if m.group(2) == "KG" else 1000)))
        except ValueError:
            pass
    m = re.search(r"PRODUK\s*:\s*([^\n]+)", t)
    if m:
        h["produk"] = m.group(1).strip()
    for kunci, pola in (("so", r"NO\.?\s*SO\s*PTS\s*:?\s*(\d+)"), ("po", r"NO\.?\s*PO\s*PTS\s*:?\s*(\d+)")):
        m = re.search(pola, t)
        if m:
            h[kunci] = m.group(1)
    return h


def nama_tab_bulan(tgl):
    """Date -> 'November 2026' (nama tab di Sheet pengisian kilang)."""
    return f"{NAMA_BULAN[tgl.month - 1]} {tgl.year}"


def nota_sudah_ada(nilai, no_nota):
    """True bila nomor nota sudah tertulis di sel mana pun pada tab (nilai = list baris)."""
    kunci = re.sub(r"[^A-Z0-9]", "", str(no_nota).upper())
    if not kunci:
        return False
    return any(kunci in re.sub(r"[^A-Z0-9]", "", str(c).upper()) for baris in nilai for c in baris)
