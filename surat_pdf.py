"""Membuat PDF surat penawaran harga (A4) mengikuti contoh surat PT Jaya Trade Indonesia. Logo opsional: taruh berkas
logo_jti.png di folder aplikasi (bila tidak ada, kop berupa teks)."""
import io
import os
from datetime import date

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas

BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
_DIR = os.path.dirname(os.path.abspath(__file__))
LOGO = next((os.path.join(_DIR, n) for n in ("LOGO JTI.png", "logo jti.png", "LOGO_JTI.png", "logo_jti.png")
             if os.path.isfile(os.path.join(_DIR, n))), os.path.join(_DIR, "LOGO JTI.png"))
KOP = next((os.path.join(_DIR, n) for n in ("KOP_SURAT.png", "KOP SURAT.png", "kop_surat.png", "kop surat.png")
            if os.path.isfile(os.path.join(_DIR, n))), None)
ALAMAT = ["JL. Kramat Raya No. 144, Jakarta 10430 Indonesia", "Phone : 021 - 315 9999", "Fax    : 021 - 314 5888"]

KETENTUAN_BAWAAN = (
    "Harga yang tercantum sudah termasuk biaya angkutan sampai ke AMP ...\n"
    "Harga yang tercantum sudah termasuk PPN 11%\n"
    "Syarat pembayaran Cash Before Delivery (deposit) di transfer ke :\n"
    "> PT JAYA TRADE INDONESIA A/C : 1030003015779 Bank Mandiri\n"
    "> Cab. Gedung Jaya Jakarta\n"
    "Pengiriman barang : Setelah konfirmasi order, PO.\n"
    "Harga tidak mengikat, sewaktu-waktu dapat berubah."
)
_SATUAN = ["", "satu", "dua", "tiga", "empat", "lima", "enam", "tujuh", "delapan", "sembilan", "sepuluh", "sebelas"]


def terbilang(n):
    """Angka bulat -> kata bahasa Indonesia ('45' -> 'empat puluh lima')."""
    n = int(n)
    if n < 0:
        return "minus " + terbilang(-n)
    if n < 12:
        return _SATUAN[n] if n else "nol"
    if n < 20:
        return _SATUAN[n - 10] + " belas"
    if n < 100:
        return (_SATUAN[n // 10] + " puluh " + _SATUAN[n % 10]).strip()
    if n < 200:
        return ("seratus " + terbilang(n % 100)).strip() if n % 100 else "seratus"
    if n < 1000:
        return (_SATUAN[n // 100] + " ratus " + (terbilang(n % 100) if n % 100 else "")).strip()
    return str(n)


def ketentuan_bawaan(syarat="Cash before delivery", hari=0, amp="", jaminan_cek=True):
    """Teks Ketentuan sesuai syarat pembayaran: 'Cash before delivery' atau 'Kredit' (hari = tempo)."""
    lokasi = f"AMP {amp.strip()}" if str(amp).strip() else "AMP ..."
    if syarat == "Kredit":
        hari = int(hari or 0)
        tempo = f"{hari} ({terbilang(hari).capitalize()})" if hari > 0 else "... (...)"
        akhir = "jaminan Cek untuk di kliring ke :" if jaminan_cek else "di transfer ke :"
        bayar = f"Syarat pembayaran Kredit {tempo} Hari, {akhir}"
    else:
        bayar = "Syarat pembayaran Cash Before Delivery (deposit) di transfer ke :"
    return (f"Harga yang tercantum sudah termasuk biaya angkutan sampai ke {lokasi}\n"
            "Harga yang tercantum sudah termasuk PPN 11%\n"
            f"{bayar}\n"
            "> PT JAYA TRADE INDONESIA A/C : 1030003015779 Bank Mandiri\n"
            "> Cab. Gedung Jaya Jakarta\n"
            "Pengiriman barang : Setelah konfirmasi order, PO.\n"
            "Harga tidak mengikat, sewaktu-waktu dapat berubah.")


PEMBUKA_BAWAAN = "Dengan hormat,\nBersama ini kami sampaikan penawaran harga aspal per hari ini adalah sebagai berikut :"
PENUTUP_BAWAAN = "Demikian hal ini kami sampaikan, atas perhatian dan kerjasamanya kami ucapkan terima kasih."


def tanggal_indonesia(d):
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


def rupiah(n):
    return f"{int(round(float(n))):,}".replace(",", ".")


def satuan_produk(nama, satuan=None):
    """'drum' (harga per drum 200 kg) atau 'ton'. Satuan eksplisit didahulukan; bila kosong, produk bernama emulsi = drum."""
    x = str(satuan or "").strip().lower()
    if x.startswith("drum"):
        return "drum"
    if x.startswith("ton"):
        return "ton"
    return "drum" if "emulsi" in str(nama).lower() else "ton"


def produk_dari_editor(records):
    """Baris tabel Produk di form -> [(nama, harga, 'ton'|'drum')]; baris tanpa nama dibuang."""
    hasil = []
    for r in records:
        n = str(r.get("Jenis produk", "")).strip()
        if not n or n.lower() == "nan":
            continue
        h = r.get("Harga (Rp)")
        hasil.append((n, float(h) if h == h and h is not None else 0.0, satuan_produk(n, r.get("Satuan"))))
    return hasil


def buat_pdf(d):
    """d: {tanggal(date), kota, nomor, lampiran, perihal, kepada, di, pembuka, produk[(nama, harga)], ketentuan(teks),
    penutup, ttd_nama, ttd_jabatan, cp_nama, cp_hp}. Mengembalikan bytes PDF."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Penawaran Harga {d['nomor']}")
    W, H = A4
    kiri, kanan = 25 * mm, W - 22 * mm
    lebar = kanan - kiri
    TR, TRB = "Times-Roman", "Times-Bold"
    ukuran = 11
    y = H - 18 * mm

    def teks(x, yy, s, f=TR, u=ukuran):
        c.setFont(f, u)
        c.drawString(x, yy, s)

    def paragraf(x, yy, s, lebar_p, f=TR, u=ukuran, sela=5.2 * mm):
        for baris in str(s).split("\n"):
            for b in (simpleSplit(baris, f, u, lebar_p) or [""]):
                teks(x, yy, b, f, u)
                yy -= sela
        return yy

    # kop: bila ada gambar kop satu halaman penuh (logo + alamat + garis merah), dipakai sebagai latar
    if KOP:
        c.drawImage(ImageReader(KOP), 0, 0, width=W, height=H, mask="auto")
    elif os.path.isfile(LOGO):
        ir = ImageReader(LOGO)
        w0, h0 = ir.getSize()
        tinggi = 17 * mm
        c.drawImage(ir, kiri, y - tinggi, width=tinggi * w0 / h0, height=tinggi, mask="auto")
    else:
        teks(kiri, y - 10 * mm, "PT JAYA TRADE INDONESIA", TRB, 16)
    y -= 30 * mm
    teks(kiri, y, f"{d.get('kota') or 'Cilacap'}, {tanggal_indonesia(d['tanggal'])}")
    y -= 10 * mm
    for label, nilai in (("No.", d["nomor"]), ("Lampiran", d.get("lampiran") or "-"), ("Perihal", d.get("perihal") or "Penawaran Harga")):
        teks(kiri, y, label)
        teks(kiri + 28 * mm, y, ":")
        teks(kiri + 38 * mm, y, nilai)
        y -= 5.5 * mm
    y -= 3 * mm
    teks(kiri, y, "Kepada Yth")
    y -= 5.5 * mm
    y = paragraf(kiri, y, d["kepada"], lebar, TRB)
    teks(kiri, y, d.get("di") or "Di Tempat")
    y -= 9 * mm
    if str(d.get("up") or "").strip():       # Up. (u.p.) : nama yang dituju di perusahaan
        y += 0.5 * mm
        teks(kiri, y, "Up")
        teks(kiri + 28 * mm, y, ":")
        teks(kiri + 38 * mm, y, str(d["up"]).strip())
        y -= 9 * mm
    y = paragraf(kiri, y, d.get("pembuka") or PEMBUKA_BAWAAN, lebar)
    y -= 1 * mm

    # tabel produk. Bila ada produk berharga per drum (aspal emulsi), tabel memakai dua kolom harga: Harga/Ton dan Harga/Drum @200Kg.
    produk = [(p_[0], p_[1], satuan_produk(p_[0], p_[2] if len(p_) > 2 else None)) for p_ in d.get("produk", []) if str(p_[0]).strip()]
    dua = any(sat == "drum" for _, _, sat in produk)
    tinggi_h, tinggi_b = 13 * mm, 6.2 * mm
    if dua:
        x2, x3 = kiri + lebar * 0.50, kiri + lebar * 0.75
    else:
        x2, x3 = kiri + lebar * 0.60, None
    c.setLineWidth(1.2)
    c.rect(kiri, y - tinggi_h, lebar, tinggi_h)
    c.line(x2, y, x2, y - tinggi_h)
    if dua:
        c.line(x3, y, x3, y - tinggi_h)
    c.setFont(TRB, ukuran)
    c.drawCentredString((kiri + x2) / 2, y - 8 * mm, "Jenis Produk")
    kol_h = [(x2, x3 if dua else kanan, "Harga/Ton")] + ([(x3, kanan, "Harga/Drum @200Kg")] if dua else [])
    for xa, xb, judul in kol_h:
        c.setFont(TRB, ukuran)
        c.drawCentredString((xa + xb) / 2, y - 5.2 * mm, judul)
        c.drawCentredString((xa + xb) / 2, y - 10 * mm, "(Rupiah)")
    y -= tinggi_h
    c.setLineWidth(0.8)
    for n, h, sat in produk:
        c.rect(kiri, y - tinggi_b, lebar, tinggi_b)
        c.line(x2, y, x2, y - tinggi_b)
        if dua:
            c.line(x3, y, x3, y - tinggi_b)
        teks(kiri + 1.5 * mm, y - 4.4 * mm, str(n))
        c.setFont(TRB, ukuran)
        if dua:
            c.drawRightString(x3 - 3 * mm, y - 4.4 * mm, rupiah(h) if sat == "ton" else "-")
            c.drawRightString(kanan - 3 * mm, y - 4.4 * mm, rupiah(h) if sat == "drum" else "-")
        else:
            c.drawRightString(kanan - 3 * mm, y - 4.4 * mm, rupiah(h))
        y -= tinggi_b
    y -= 8 * mm

    # ketentuan
    teks(kiri, y, "Ketentuan :", TRB)
    y -= 5.5 * mm
    for baris in str(d.get("ketentuan") or "").split("\n"):
        if not baris.strip():
            continue
        if baris.lstrip().startswith(">"):
            y = paragraf(kiri + 8 * mm, y, baris.lstrip()[1:].strip(), lebar - 8 * mm, TRB)
        else:
            y = paragraf(kiri, y, "- " + baris.strip(), lebar)
    y -= 6 * mm
    y = paragraf(kiri, y, d.get("penutup") or PENUTUP_BAWAAN, lebar)
    y -= 8 * mm

    # tanda tangan
    teks(kiri, y, "Hormat Kami,")
    teks(kiri, y - 5.5 * mm, "PT JAYA TRADE INDONESIA", TRB)
    y_nama = y - 35 * mm
    if d.get("ttd_gambar"):      # tanda tangan digital (bytes PNG), di atas nama penandatangan
        try:
            ir_t = ImageReader(io.BytesIO(d["ttd_gambar"]))
            wt, ht = ir_t.getSize()
            skala = min(55 * mm / wt, 24 * mm / ht)
            c.drawImage(ir_t, kiri, y_nama + 3 * mm, width=wt * skala, height=ht * skala, mask="auto")
        except Exception:
            pass
    teks(kiri, y_nama, d["ttd_nama"], TRB)
    c.line(kiri, y_nama - 1 * mm, kiri + c.stringWidth(d["ttd_nama"], TRB, ukuran), y_nama - 1 * mm)
    teks(kiri, y_nama - 5.2 * mm, d["ttd_jabatan"])
    if d.get("cp_nama"):
        teks(kiri + 80 * mm, y_nama, f"Contact Person: {d['cp_nama']}", TRB)
        if d.get("cp_hp"):
            teks(kiri + 80 * mm, y_nama - 5.2 * mm, d["cp_hp"], TRB)

    # kaki surat (hanya bila tidak memakai gambar kop penuh)
    if not KOP:
        _kaki(c, teks, kiri, W)
    c.showPage()
    c.save()
    return buf.getvalue()


def _kaki(c, teks, kiri, W):
    teks(kiri, 24 * mm, "PT JAYA TRADE INDONESIA", "Helvetica-Bold", 10)
    for i, a in enumerate(ALAMAT):
        teks(kiri, 24 * mm - (i + 1) * 3.6 * mm, a, "Helvetica", 7.5)
    c.setFillColorRGB(0.89, 0.07, 0.07)
    c.rect(0, 0, W, 9 * mm, stroke=0, fill=1)
