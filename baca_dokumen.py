"""Membaca isi dokumen (PDF atau foto) dengan Claude untuk mengisi isian otomatis, serta mencocokkan nama
customer yang terbaca dengan daftar customer di CRM. Hasilnya hanya usulan: pengguna selalu memeriksa dan
bisa mengedit sebelum disimpan. Tanpa Streamlit di sini, agar mudah diuji."""
import base64
import io
import json
import re
from datetime import date
from difflib import SequenceMatcher

from crm_data import kunci_nama
from dokumen import JENIS

MODEL_BAWAAN = "claude-sonnet-5-5"
BATAS_MB = 20          # PDF/foto yang lebih besar tidak dikirim ke Claude (isi manual)
SISI_MAKS_FOTO = 2000  # foto dikecilkan sebelum dikirim; file asli yang disimpan ke Drive tetap utuh

PETUNJUK = {
    "Penawaran": "Surat penawaran harga dari perusahaan kami kepada customer. nama_customer = pihak yang dituju "
                 "(Kepada Yth.). no_dokumen = nomor surat/penawaran. nilai = total penawaran (setelah PPN bila tertera). "
                 "no_referensi = nomor permintaan/RFQ bila ada. keterangan = nama proyek / lokasi / produk, singkat.",
    "PO": "Purchase Order / surat pesanan dari customer kepada kami. nama_customer = perusahaan yang menerbitkan PO "
          "(pemesan/pembeli), BUKAN pemasok/vendor. no_dokumen = nomor PO. nilai = total PO. no_referensi = nomor "
          "penawaran bila disebut. keterangan = proyek / lokasi pengiriman.",
    "Surat Jalan": "Surat jalan pengiriman barang dari kami ke customer. nama_customer = penerima barang. "
                   "no_dokumen = nomor surat jalan. nilai = null (umumnya tanpa harga). no_referensi = nomor PO bila ada. "
                   "keterangan = lokasi/proyek tujuan dan ringkasan barang (misalnya 'Beton K-300 6 m3').",
    "Kwitansi": "Kwitansi / tanda terima pembayaran. nama_customer = pihak yang membayar ('Telah terima dari'). "
                "no_dokumen = nomor kwitansi. nilai = jumlah uang yang diterima. no_referensi = nomor faktur/invoice "
                "yang dibayar bila ada. keterangan = untuk pembayaran apa.",
    "Faktur Pajak": "Faktur Pajak. nama_customer = Pembeli Barang Kena Pajak / Penerima Jasa (BUKAN Penjual / "
                    "Pengusaha Kena Pajak). no_dokumen = Kode dan Nomor Seri Faktur Pajak persis seperti tertulis. "
                    "nilai = total DPP + PPN bila terbaca, jika tidak DPP. no_referensi = nomor invoice/PO bila ada. "
                    "keterangan = ringkasan DPP dan PPN, serta NPWP pembeli bila ada.",
}
_BULAN = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7, "agustus": 8,
          "september": 9, "oktober": 10, "november": 11, "desember": 12, "jan": 1, "feb": 2, "mar": 3, "apr": 4,
          "jun": 6, "jul": 7, "agu": 8, "agt": 8, "ags": 8, "sep": 9, "okt": 10, "nov": 11, "des": 12}


def susun_prompt(jenis=None):
    if jenis in PETUNJUK:
        awal = f"Dokumen ini adalah: {jenis}. {PETUNJUK[jenis]}"
    else:
        awal = ("Tentukan dulu jenis dokumennya, lalu isi kolom sesuai jenisnya.\n"
                + "\n".join(f"- {j}: {t}" for j, t in PETUNJUK.items()))
    return (
        "Anda membaca dokumen bisnis berbahasa Indonesia (PDF atau foto).\n" + awal + "\n\n"
        "Balas HANYA dengan satu objek JSON (tanpa teks lain, tanpa tanda ```), dengan kunci:\n"
        f'- "jenis": salah satu dari {json.dumps(JENIS, ensure_ascii=False)}, atau "" bila tidak yakin\n'
        '- "nama_customer": nama perusahaan customer sesuai aturan di atas\n'
        '- "no_dokumen": nomor dokumen\n'
        '- "tanggal_dokumen": tanggal terbit dokumen, format YYYY-MM-DD, atau ""\n'
        '- "nilai": angka rupiah tanpa titik/koma/simbol (contoh 12500000) atau null\n'
        '- "no_referensi": nomor dokumen lain yang dirujuk, atau ""\n'
        '- "keterangan": ringkasan singkat (proyek/lokasi/barang), atau ""\n'
        "Salin nama dan nomor persis seperti tertulis, jangan memperbaiki ejaan. Bila sebuah isian tidak ada atau "
        'tidak terbaca, isi "" (null untuk nilai). Jangan mengarang.')


def parse_rupiah(x):
    """'Rp 1.234.567,00' / '1,234,567.00' / 1234567 -> 1234567; tidak terbaca -> None."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return int(round(x)) if x >= 0 else None
    t = re.sub(r"[^0-9.,]", "", str(x))
    if not re.search(r"\d", t):
        return None
    if "." in t and "," in t:
        desimal = "," if t.rfind(",") > t.rfind(".") else "."
        t = t.replace("." if desimal == "," else ",", "").replace(desimal, ".")
    elif "." in t:
        t = t.replace(".", "") if re.fullmatch(r"\d{1,3}(\.\d{3})+", t) else t
    elif "," in t:
        t = t.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", t) else t.replace(",", ".")
    try:
        return int(round(float(t)))
    except ValueError:
        return None


def ke_iso(x):
    """Tanggal dalam beberapa format -> 'YYYY-MM-DD'; tidak valid -> ''."""
    t = str(x or "").strip()
    try:
        return date.fromisoformat(t[:10]).isoformat()
    except ValueError:
        pass
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", t)
    if m:
        h, b, y = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\.?\s+(\d{4})", t)
        if not m or m.group(2).lower() not in _BULAN:
            return ""
        h, b, y = int(m.group(1)), _BULAN[m.group(2).lower()], int(m.group(3))
    try:
        return date(y, b, h).isoformat()
    except ValueError:
        return ""


def normalisasi_hasil(d):
    """Rapikan hasil JSON dari Claude menjadi nilai yang aman dipakai di formulir."""
    d = d if isinstance(d, dict) else {}
    teks = lambda k: " ".join(str(d.get(k) or "").split())
    jenis = teks("jenis")
    return {"jenis": jenis if jenis in JENIS else "", "nama_customer": teks("nama_customer"),
            "no_dokumen": teks("no_dokumen"), "tanggal_dokumen": ke_iso(d.get("tanggal_dokumen")),
            "nilai": parse_rupiah(d.get("nilai")), "no_referensi": teks("no_referensi"),
            "keterangan": teks("keterangan")}


def ambil_json(teks):
    """JSON pertama yang utuh dari balasan model (toleran terhadap pagar ```json)."""
    a, b = teks.find("{"), teks.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("Balasan model tidak berisi JSON.")
    return json.loads(teks[a:b + 1])


def siapkan_berkas(data, nama):
    """(blok isi untuk API, media_type). PDF dikirim apa adanya; foto diputar sesuai EXIF dan dikecilkan."""
    if len(data) > BATAS_MB * 1024 * 1024:
        raise ValueError(f"Berkas lebih dari {BATAS_MB} MB, terlalu besar untuk dibaca otomatis.")
    ekstensi = str(nama).rsplit(".", 1)[-1].lower()
    if ekstensi == "pdf":
        b64 = base64.standard_b64encode(data).decode()
        return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64}}
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    img = img.convert("RGB")
    img.thumbnail((SISI_MAKS_FOTO, SISI_MAKS_FOTO))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    b64 = base64.standard_b64encode(buf.getvalue()).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}


def baca(klien, data, nama, jenis=None, model=MODEL_BAWAAN):
    """Baca dokumen dengan Claude. klien = anthropic.Anthropic(...). Mengembalikan dict ternormalisasi."""
    blok = siapkan_berkas(data, nama)
    resp = klien.messages.create(
        model=model, max_tokens=1000,
        messages=[{"role": "user", "content": [blok, {"type": "text", "text": susun_prompt(jenis)}]}])
    teks = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
    return normalisasi_hasil(ambil_json(teks))


_KATA_UMUM = {"PT", "CV", "UD", "TBK", "PERSERO"}


def cocokkan_customer(nama, daftar):
    """Customer di daftar yang paling mirip dengan nama yang terbaca -> (nama_customer, skor 0..1)."""
    k = kunci_nama(nama)
    if not k:
        return "", 0.0
    inti = lambda s: set(s.split()) - _KATA_UMUM
    terbaik, skor_terbaik = "", 0.0
    for n in daftar:
        kn = kunci_nama(n)
        if not kn:
            continue
        if kn == k:
            return n, 1.0
        s = SequenceMatcher(None, k, kn).ratio()
        a, b = inti(k), inti(kn)
        if a and b:
            s = max(s, 0.5 * s + 0.5 * len(a & b) / len(a | b))
            if min(len(k), len(kn)) >= 8 and (k in kn or kn in k):
                s = max(s, 0.9)
        if s > skor_terbaik:
            terbaik, skor_terbaik = n, s
    return terbaik, round(skor_terbaik, 3)
