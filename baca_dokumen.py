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
          "penawaran bila disebut. keterangan = proyek / lokasi pengiriman. Cari juga total kuantitas / tonase barang "
          "yang dipesan, jenis aspalnya, harga per kg, total nilai PO, dan cara pembayarannya (tunai, CBD, atau kredit/tempo).",
    "Surat Jalan": "Surat jalan pengiriman barang dari kami ke customer. nama_customer = penerima barang. "
                   "no_dokumen = nomor surat jalan. nilai = null (umumnya tanpa harga). no_referensi = nomor PO bila ada. "
                   "keterangan = lokasi/proyek tujuan dan ringkasan barang (misalnya 'Beton K-300 6 m3').",
    "Kwitansi": "Kwitansi / tanda terima pembayaran. nama_customer = pihak yang membayar ('Telah terima dari'). "
                "no_dokumen = nomor kwitansi. nilai = jumlah uang yang diterima. no_referensi = nomor faktur/invoice "
                "yang dibayar bila ada. keterangan = untuk pembayaran apa.",
    "Bukti Pembayaran": "Bukti pembayaran / bukti transfer / slip setoran dari customer kepada kami (struk internet banking, "
                        "resi bank, tangkapan layar transfer, formulir kiriman uang bank). nama_customer = PEMBAYAR "
                        "(pengirim, pemilik rekening sumber, 'Source of Funds', remitter), BUKAN penerima (penerima adalah "
                        "perusahaan kami, pemilik rekening tujuan). no_dokumen = ID / nomor transaksi (Transaction Id, ID "
                        "Transaksi, nomor validasi). tanggal_dokumen = tanggal transaksi, bukan tanggal cetak. nilai = "
                        "NOMINAL yang ditransfer, TIDAK termasuk biaya admin (jangan pakai 'Total Nominal' yang sudah "
                        "ditambah biaya). no_referensi = \"\". keterangan = berita / catatan / remark / tujuan transaksi bila "
                        "ada. Pada formulir kiriman uang bank dengan tulisan tangan, baris validasi cetakan komputer di "
                        "bagian atas lebih dapat dipercaya daripada tulisan tangan (nama setelah 'TUNAI' adalah pembayar; "
                        "angka IDR terbesar kedua adalah nominal, angka IDR kecil adalah biaya).",
    "Faktur Pajak": "Faktur Pajak. nama_customer = Pembeli Barang Kena Pajak / Penerima Jasa (BUKAN Penjual / "
                    "Pengusaha Kena Pajak). no_dokumen = Kode dan Nomor Seri Faktur Pajak persis seperti tertulis. "
                    "nilai = total DPP + PPN bila terbaca, jika tidak DPP. no_referensi = nomor invoice/PO bila ada. "
                    "keterangan = ringkasan DPP dan PPN, serta NPWP pembeli bila ada.",
}
_BULAN = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7, "agustus": 8,
          "september": 9, "oktober": 10, "november": 11, "desember": 12, "jan": 1, "feb": 2, "mar": 3, "apr": 4,
          "jun": 6, "jul": 7, "agu": 8, "agt": 8, "ags": 8, "sep": 9, "okt": 10, "nov": 11, "des": 12,
          "january": 1, "february": 2, "march": 3, "may": 5, "june": 6, "july": 7, "august": 8, "october": 10,
          "december": 12, "oct": 10, "aug": 8, "dec": 12, "sept": 9}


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
        'Kunci berikut HANYA untuk PO (isi "" atau null untuk jenis lain):\n'
        '- "kuantitas": total kuantitas / tonase barang yang dipesan sebagai angka (contoh 36000 atau 12.5); jumlahkan '
        'semua baris barang bila satuannya sama; bila tidak ada kuantitas isi null\n'
        '- "satuan": satuan kuantitas tersebut (ton, kg, m3, liter, dst.)\n'
        '- "harga_per_kg": harga satuan dalam rupiah PER KILOGRAM sebagai angka (boleh desimal, misalnya 17500 atau 17250.5). '
        'Bila harga tertulis per ton, bagi 1000; bila tidak ada harga satuan isi null. Jangan isi dengan total harga\n'
        '- "nilai" untuk PO = TOTAL NILAI PO seluruhnya (grand total, setelah PPN bila tertera)\n'
        '- "jenis_aspal": jenis aspal yang dipesan seperti tertulis, termasuk bentuk dan grade bila ada '
        '(misalnya "Aspal curah Pen 60/70", "Aspal drum Pen 60/70", "Aspal emulsi"), atau "" bila bukan aspal / tidak disebut\n'
        '- "cara_bayar": salah satu "Tunai", "CBD" (Cash Before Delivery / bayar di muka / bayar sebelum barang '
        'dikirim), "Kredit" (termin / tempo / TOP / net sekian hari), atau "" bila tidak disebut\n'
        'Kunci berikut HANYA untuk Bukti Pembayaran (isi "" atau null untuk jenis lain):\n'
        '- "bank_tujuan": nama bank penerima\n'
        '- "no_rekening_tujuan": nomor rekening penerima (angka)\n'
        '- "biaya_admin": biaya admin / biaya transfer dalam rupiah (angka) atau null\n'
        '- "rekening_sumber": nomor rekening dan nama pemilik rekening pengirim persis seperti tertulis; bila setoran tunai tulis "Tunai"\n'
        '- "jenis_transaksi": jenis / metode transaksi seperti tertulis (misalnya "Transfer BI-Fast", '
        '"In-House Transfer to Third Party", "RTGS", "Kliring", "Setoran tunai - RTGS")\n'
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


def parse_kuantitas(x):
    """'36.000' -> 36000.0, '12,5' -> 12.5, '1.250,75' -> 1250.75. Titik/koma tunggal diikuti tepat tiga angka
    dianggap pemisah ribuan. Tidak terbaca atau negatif -> None."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x) if x >= 0 else None
    t = re.sub(r"[^0-9.,]", "", str(x))
    if not re.search(r"\d", t):
        return None
    if "." in t and "," in t:
        desimal = "," if t.rfind(",") > t.rfind(".") else "."
        t = t.replace("." if desimal == "," else ",", "").replace(desimal, ".")
    elif "." in t:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
            t = t.replace(".", "")
    elif "," in t:
        t = t.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", t) else t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


_SATUAN = {"tons": "ton", "tonne": "ton", "kilogram": "kg", "kgs": "kg", "m³": "m3", "ltr": "liter", "lt": "liter",
           "liters": "liter", "btg": "batang", "zak": "sak"}


def _satuan(x):
    t = " ".join(str(x or "").split()).strip(" .")
    return _SATUAN.get(t.lower(), t.lower() if len(t) <= 12 else t)


def norm_cara_bayar(x):
    """Teks bebas -> 'CBD' / 'Tunai' / 'Kredit' / '' (tidak jelas)."""
    t = " ".join(str(x or "").lower().split())
    if re.search(r"\bcbd\b|cash\s*before\s*delivery|sebelum\s*(?:kirim|pengiriman|barang)|di\s*muka|dimuka|"
                 r"advance|prepaid|pre-?payment|bayar\s*dulu", t):
        return "CBD"
    if re.search(r"\btunai\b|\bcash\b|\bcod\b", t):
        return "Tunai"
    if re.search(r"kredit|credit|tempo|termin|\btop\b|\bnet\s*\d+|\d+\s*hari|angsuran", t):
        return "Kredit"
    return ""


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
        if m and m.group(2).lower() in _BULAN:
            h, b, y = int(m.group(1)), _BULAN[m.group(2).lower()], int(m.group(3))
        else:  # gaya Amerika pada struk bank: "Oct 16, 2026"
            m = re.fullmatch(r"([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})", t)
            if not m or m.group(1).lower() not in _BULAN:
                return ""
            h, b, y = int(m.group(2)), _BULAN[m.group(1).lower()], int(m.group(3))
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
            "keterangan": teks("keterangan"), "bank_tujuan": teks("bank_tujuan"),
            "no_rekening_tujuan": teks("no_rekening_tujuan"), "biaya_admin": parse_rupiah(d.get("biaya_admin")),
            "rekening_sumber": teks("rekening_sumber"), "jenis_transaksi": teks("jenis_transaksi"),
            "kuantitas": parse_kuantitas(d.get("kuantitas")), "satuan": _satuan(d.get("satuan")),
            "cara_bayar": norm_cara_bayar(d.get("cara_bayar")), "jenis_aspal": teks("jenis_aspal"),
            "harga_per_kg": parse_kuantitas(d.get("harga_per_kg"))}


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


# ---------- menggabungkan beberapa file Bukti Pembayaran ----------
def _rp(n):
    return "Rp" + f"{int(n):,}".replace(",", ".")


def _unik(daftar, longgar=False):
    """Nilai teks unik; urutan kemunculan dipertahankan. Dua nilai dianggap sama bila setelah huruf besar/kecil, spasi,
    dan tanda baca diabaikan yang satu termuat di yang lain (mis. nama terpotong OCR: 'TRIE MUKTY' dan
    'TRIE MUKTY PERTAMA P'); versi yang lebih lengkap dipakai. longgar=True (nama orang/bank) juga menyamakan
    ejaan yang sangat mirip. Nomor rekening/ID tidak pernah disamakan secara longgar."""
    hasil, kunci = [], []
    for v in daftar:
        v = " ".join(str(v or "").split())
        k = re.sub(r"[^a-z0-9]", "", v.lower())
        if not k:
            continue
        for i, e in enumerate(kunci):
            sama = k == e or (min(len(k), len(e)) >= 6 and (k in e or e in k))
            if not sama and longgar:
                sama = SequenceMatcher(None, k, e).ratio() >= 0.8
            if sama:
                if len(k) > len(e):
                    hasil[i], kunci[i] = v, k
                break
        else:
            hasil.append(v)
            kunci.append(k)
    return hasil


def bukti_kosong(h):
    """True bila hasil baca satu file bukti tidak berisi data yang bisa dikenali (mis. tulisan tangan tak terbaca)."""
    return not (h.get("nilai") or h.get("no_rekening_tujuan") or h.get("rekening_sumber") or h.get("no_dokumen"))


def gabung_bukti(daftar):
    """Satukan hasil baca beberapa file Bukti Pembayaran menjadi satu isian:
    - tanggal_dokumen = tanggal TERLAMA; nilai dan biaya_admin = DIJUMLAHKAN
    - nama_customer (pembayar) dan no_dokumen (ID transaksi) = dari transaksi terlama
    - bank_tujuan / no_rekening_tujuan / rekening_sumber / jenis_transaksi: bila semua file sama, diisikan langsung;
      bila berbeda-beda, kolomnya berisi 'Beberapa (lihat keterangan)' dan semua nilainya dirinci di keterangan
    - keterangan: rincian tiap transaksi (tanggal, nominal, biaya, jenis, ID, berita) + data yang lebih dari satu."""
    urut = sorted(range(len(daftar)), key=lambda i: (daftar[i].get("tanggal_dokumen") or "9999-99-99", i))
    d = [daftar[i] for i in urut]
    n = len(d)
    nilai = [x["nilai"] for x in d if x.get("nilai")]
    biaya = [x["biaya_admin"] for x in d if x.get("biaya_admin")]
    tanggal = [x["tanggal_dokumen"] for x in d if x.get("tanggal_dokumen")]
    ids = _unik(x.get("no_dokumen") for x in d)
    pembayar = _unik((x.get("nama_customer") for x in d), longgar=True)
    hasil = {"jenis": "Bukti Pembayaran", "nama_customer": pembayar[0] if pembayar else "",
             "no_dokumen": (ids[0] + (f" (+{len(ids) - 1})" if len(ids) > 1 else "")) if ids else "",
             "tanggal_dokumen": min(tanggal) if tanggal else "", "nilai": sum(nilai) if nilai else None,
             "no_referensi": "", "biaya_admin": sum(biaya) if biaya else None, "_jumlah_file": n}
    catatan = []
    for kunci, label in (("bank_tujuan", "Bank tujuan"), ("no_rekening_tujuan", "No. rekening tujuan"),
                         ("rekening_sumber", "Rekening sumber"), ("jenis_transaksi", "Jenis transaksi")):
        u = _unik((x.get(kunci) for x in d), longgar=kunci == "bank_tujuan")
        hasil[kunci] = u[0] if len(u) == 1 else ("Beberapa (lihat keterangan)" if u else "")
        if len(u) > 1:
            catatan.append(f"{label}: " + "; ".join(u))
    if len(pembayar) > 1:
        catatan.append("Pembayar berbeda: " + "; ".join(pembayar))
    if len(biaya) > 1:
        catatan.append("Biaya admin: " + " + ".join(_rp(b) for b in biaya) + f" = {_rp(sum(biaya))}")
    if n == 1:
        hasil["keterangan"] = " ".join(str(d[0].get("keterangan") or "").split())
        return hasil
    baris = [f"Gabungan {n} bukti pembayaran:"]
    for i, x in enumerate(d, 1):
        bagian = [x.get("tanggal_dokumen") or "tanggal ?", _rp(x["nilai"]) if x.get("nilai") else "nominal ?"]
        if x.get("biaya_admin"):
            bagian.append(f"biaya admin {_rp(x['biaya_admin'])}")
        for k in ("jenis_transaksi", "no_dokumen", "keterangan"):
            if x.get(k):
                bagian.append(("ID " if k == "no_dokumen" else "") + " ".join(str(x[k]).split()))
        baris.append(f"{i}) " + " · ".join(bagian))
    hasil["keterangan"] = "\n".join(baris + catatan)
    return hasil
