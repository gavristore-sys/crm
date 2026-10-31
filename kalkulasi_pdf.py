"""Lembar kalkulasi harga (untuk dicetak, ditandatangani, dan dikirim ke kantor pusat)."""
import io

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

F, FB, FI = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


def _rp(v):
    return f"{int(round(v)):,}".replace(",", ".")


def _pr(v):
    return f"{v * 100:.2f}".replace(".", ",") + "%"


def _dec(v, n=1):
    return f"{v:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def buat_pdf(d):
    """d: keterangan, bulan, kurs, usd, customer, lokasi, hs (hasil klk.hitung), harga_incl, bea_masuk, provisi (pecahan),
    bunga (pecahan), tanggal (date), dibuat {nama, jabatan, gambar}, mengetahui {nama, jabatan, gambar}"""
    buf = io.BytesIO()
    W, H = A4
    c = canvas.Canvas(buf, pagesize=A4)
    hs = d["hs"]
    baris = hs["baris"]
    hitung_nama = {}

    def ambil(nama, ke=1):
        n = 0
        for _, u, v, p in baris:
            if u == nama:
                n += 1
                if n == ke:
                    return v, p
        return 0.0, 0.0

    L = 33 * mm
    lebar = [14 * mm, 56 * mm, 22 * mm, 30 * mm, 22 * mm]
    X = [L]
    for w_ in lebar:
        X.append(X[-1] + w_)
    kanan = X[-1]
    y = H - 22 * mm
    t = 4.7 * mm

    c.setFont(FB, 11)
    c.drawCentredString(W / 2, H - 14 * mm, "KALKULASI HARGA JUAL ASPAL")

    # kotak keterangan
    x1, x2 = L, X[3] + 0 * mm
    lb = X[3] - L + 0
    for i_, (k_, v_, s_) in enumerate([("Keterangan", d.get("keterangan", "JTI-C"), ""), ("Pembayaran", _dec(d["bulan"], 1).rstrip("0").rstrip(",") if d["bulan"] % 1 else str(int(d["bulan"])), "bulan"),
                                       ("Kurs Dolar", _rp(d["kurs"]), ""), ("USD", _dec(d["usd"], 1), "")]):
        yy = y - i_ * t
        c.rect(L, yy - t, X[2] - L, t)
        c.rect(X[2], yy - t, kanan - X[2] - (22 * mm if s_ else 0), t)
        c.setFont(FB, 8.5)
        c.drawString(L + 1 * mm, yy - t + 1.4 * mm, k_)
        c.setFont(FB if i_ == 0 else F, 8.5)
        sisa = kanan - X[2] - (22 * mm if s_ else 0)
        c.drawCentredString(X[2] + sisa / 2, yy - t + 1.4 * mm, str(v_))
        if s_:
            c.rect(kanan - 22 * mm, yy - t, 22 * mm, t)
            c.setFont(F, 8.5)
            c.drawCentredString(kanan - 11 * mm, yy - t + 1.4 * mm, s_)
    y -= 4 * t + 5 * mm

    # kepala tabel
    top = y
    tinggi_kepala = 3 * t
    c.rect(L, y - tinggi_kepala, X[1] - L, tinggi_kepala)
    c.rect(X[1], y - tinggi_kepala, X[2] - X[1], tinggi_kepala)
    c.setFont(FB, 8.5)
    c.drawCentredString((L + X[1]) / 2, y - tinggi_kepala / 2 - 1 * mm, "NO.")
    c.drawCentredString((X[1] + X[2]) / 2, y - tinggi_kepala / 2 - 1 * mm, "URAIAN")
    c.rect(X[2], y - t, kanan - X[2], t)
    c.rect(X[2], y - 2 * t, kanan - X[2], t)
    cust = str(d.get("customer", ""))
    ukuran = 8
    while c.stringWidth(cust, FB, ukuran) > kanan - X[2] - 2 * mm and ukuran > 5:
        ukuran -= 0.5
    c.setFont(FB, ukuran)
    c.drawCentredString((X[2] + kanan) / 2, y - t + 1.4 * mm, cust)
    c.setFont(FB, 8)
    c.drawCentredString((X[2] + kanan) / 2, y - 2 * t + 1.4 * mm, str(d.get("lokasi", "")))
    yy = y - 3 * t
    for a_, b_, nm in ((X[2], X[3], "RATE"), (X[3], X[4], "Harga/Ton"), (X[4], kanan, "%")):
        c.rect(a_, yy, b_ - a_, t)
        c.setFont(FB, 8)
        c.drawCentredString((a_ + b_) / 2, yy + 1.4 * mm, nm)
    y -= tinggi_kepala

    # isi
    bea = d.get("bea_masuk", 0.0)
    pen, _ = ambil("Penjualan (tanpa PPN)")
    baris_t = [("", "", None, None, None, ""),
               ("1", "PENDAPATAN", None, None, None, "b"),
               ("", "- Penjualan", None, pen, 1.0, ""),
               ("", "TOTAL PENDAPATAN", None, pen, 1.0, "b"),
               ("", "Include PPN", None, d["harga_incl"], None, ""),
               ("2", "HPP, Angkutan & Inklaring", None, None, None, "b")]
    v, p = ambil("HPP aspal")
    baris_t.append(("", "- HPP Aspal", _dec(d["usd"], 0) if d["usd"] == int(d["usd"]) else _dec(d["usd"], 1), v, p, "r"))
    for lab, nm in (("- Sewa terminal", "Sewa terminal"), ("- Retribusi keamanan", "Retribusi keamanan"), ("- Kendaraan", "Kendaraan"), ("- Bongkar kapal", "Bongkar kapal")):
        v, p = ambil(nm)
        baris_t.append(("", lab, None, v, p, ""))
    v, p = ambil("Bea masuk")
    baris_t.append(("", "- Bea masuk", "0,0", v, p, "r"))
    for lab, nm, ke in (("- Angkutan Job Site", "Angkutan job site", 1), ("- Biaya Operasional", "Biaya operasional", 1), ("- R/C", "R/C", 1), ("- O/C", "O/C", 1)):
        v, p = ambil(nm, ke)
        baris_t.append(("", lab, None, v, p, ""))
    baris_t += [("", "SUB TOTAL", None, hs["sub_hpp"], hs["sub_hpp"] / pen if pen else 0, "b"),
                ("", "", None, None, None, ""),
                ("", "LABA KOTOR", None, hs["laba_kotor"], hs["laba_kotor"] / pen if pen else 0, "b"),
                ("", "", None, None, None, ""),
                ("3", "BIAYA LAIN-LAIN", None, None, None, "b")]
    v, p = ambil("Provisi bank")
    baris_t.append(("", "- Provisi Bank", _pr(d.get("provisi", 0.0)), v, p, ""))
    v, p = ambil("Bunga modal kerja")
    baris_t.append(("", "- Bunga Modal Kerja", _pr(d.get("bunga", 0.0075)), v, p, ""))
    sub_lain = ambil("Provisi bank")[0] + ambil("Bunga modal kerja")[0]
    baris_t += [("", "SUB TOTAL", None, sub_lain, sub_lain / pen if pen else 0, "b"),
                ("", "", None, None, None, ""),
                ("4", "BIAYA OVERHEAD", None, None, None, "b")]
    v, p = ambil("Biaya karyawan")
    baris_t.append(("", "- Biaya Karyawan", None, v, p, ""))
    v, p = ambil("Biaya operasional", 2)
    baris_t.append(("", "- Biaya Operasional", None, v, p, ""))
    oh = ambil("Biaya karyawan")[0] + ambil("Biaya operasional", 2)[0]
    baris_t += [("", "SUB TOTAL", None, oh, oh / pen if pen else 0, "b"),
                ("", "", None, None, None, ""),
                ("", "TOTAL BIAYA", None, hs["total_biaya"], hs["total_biaya"] / pen if pen else 0, "b"),
                ("", "", None, None, None, ""),
                ("5", "LABA OPERASI", None, hs["laba_operasi"], hs["persen_laba_operasi"], "b"),
                ("", "", None, None, None, "")]
    y_isi = y
    for no, uraian, rate, nilai, persen, gaya in baris_t:
        yy = y - t
        tebal = "b" in gaya
        c.setFont(FB if tebal else F, 8.5)
        if no:
            c.drawCentredString((L + X[1]) / 2, yy + 1.4 * mm, no)
        c.drawString(X[1] + (1.5 * mm if uraian.startswith("-") or not tebal else 1.5 * mm), yy + 1.4 * mm, uraian)
        if rate is not None:
            c.setFont(FB if "r" in gaya else F, 8.5)
            c.drawCentredString((X[2] + X[3]) / 2, yy + 1.4 * mm, rate)
        c.setFont(FB if tebal else F, 8.5)
        if nilai is not None:
            c.drawRightString(X[4] - 2 * mm, yy + 1.4 * mm, _rp(nilai))
        if persen is not None:
            c.drawRightString(kanan - 2 * mm, yy + 1.4 * mm, _pr(persen))
        y = yy
    for xx in X:
        c.line(xx, y_isi, xx, y)
    c.line(L, y, kanan, y)

    # tanda tangan
    y -= 9 * mm
    tt = 30 * mm
    tengah = (L + kanan) / 2
    c.rect(L, y - t, tengah - L, t)
    c.rect(tengah, y - t, kanan - tengah, t)
    c.setFont(FI, 8.5)
    c.drawCentredString((L + tengah) / 2, y - t + 1.4 * mm, "Mengetahui")
    c.drawCentredString((tengah + kanan) / 2, y - t + 1.4 * mm, "Dibuat Oleh")
    y -= t
    c.rect(L, y - tt, tengah - L, tt)
    c.rect(tengah, y - tt, kanan - tengah, tt)
    for kiri_, kanan_, o in ((L, tengah, d.get("mengetahui") or {}), (tengah, kanan, d.get("dibuat") or {})):
        if o.get("gambar"):
            try:
                ir = ImageReader(io.BytesIO(o["gambar"]))
                wi, hi = ir.getSize()
                sk = min(40 * mm / wi, 18 * mm / hi)
                c.drawImage(ir, (kiri_ + kanan_) / 2 - wi * sk / 2, y - tt + 9 * mm, width=wi * sk, height=hi * sk, mask="auto")
            except Exception:
                pass
        c.setFont(F, 8.5)
        c.drawCentredString((kiri_ + kanan_) / 2, y - tt + 5 * mm, o.get("nama", ""))
    y -= tt
    c.rect(L, y - t, tengah - L, t)
    c.rect(tengah, y - t, kanan - tengah, t)
    for kiri_, kanan_, o in ((L, tengah, d.get("mengetahui") or {}), (tengah, kanan, d.get("dibuat") or {})):
        c.setFont(F, 8.5)
        c.drawCentredString((kiri_ + kanan_) / 2, y - t + 1.4 * mm, o.get("jabatan", ""))
    tg = d.get("tanggal")
    if tg:
        c.setFont(F, 7.5)
        c.drawString(L, y - t - 5 * mm, f"Dicetak {tg.day} {BULAN[tg.month - 1]} {tg.year}")
    c.showPage()
    c.save()
    return buf.getvalue()
